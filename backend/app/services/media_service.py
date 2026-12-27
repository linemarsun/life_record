"""媒体导入管线（M2：照片+视频+HEIC+实况配对）与视频转码后台队列。

原则不变：原始文件只进不改；缩略图/转码副本可重建；数据库只存元数据。
"""
import hashlib
import json
import re
import shutil
import subprocess
import threading
import uuid
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from .. import config

register_heif_opener()  # 让 Pillow 能直接解码 HEIC/HEIF

PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".heic", ".heif"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv", ".3gp"}
# 直播照片对：照片扩展 + 视频扩展（iPhone 实况 = HEIC + MOV 同名）
LIVE_PHOTO_EXTS = {".heic", ".heif", ".jpg", ".jpeg"}

THUMB_LONG_EDGE = 480     # 网格缩略图（WebP）
MEDIUM_LONG_EDGE = 1600   # 查看大图（JPEG）；视频封面同规格
VIDEO_MAX_LONG_EDGE = 1920  # 兼容转码的最大边
_1MB = 1024 * 1024

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()  # 随项目分发的 ffmpeg（install.bat 自动装好）
except Exception:  # 兜底：系统 PATH 里装了 ffmpeg 也行
    FFMPEG = "ffmpeg"


class MediaError(Exception):
    """带用户可读 message 的媒体处理错误。"""


class DuplicateError(MediaError):
    def __init__(self, existing: "Media"):  # noqa: F821
        self.existing = existing
        super().__init__(f"重复文件，已于 {existing.taken_at:%Y-%m-%d} 上传过")


# ---------- 基础工具 ----------

def save_stream_to_tmp(upload_file, suffix: str) -> tuple[Path, str, int]:
    """上传流写到临时文件，同时计算 sha256。返回 (路径, sha256, 字节数)。"""
    config.TMP_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = config.TMP_DIR / f"upload_{uuid.uuid4().hex}{suffix}"
    sha = hashlib.sha256()
    size = 0
    with tmp_path.open("wb") as out:
        while True:
            chunk = upload_file.file.read(_1MB)
            if not chunk:
                break
            sha.update(chunk)
            out.write(chunk)
            size += len(chunk)
    return tmp_path, sha.hexdigest(), size


def tmp_path_sha_and_size(path: Path) -> tuple[str, int]:
    """对落盘文件补算哈希（批量导入等非流式来源用）。"""
    sha = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        while True:
            chunk = f.read(_1MB)
            if not chunk:
                break
            sha.update(chunk)
            size += len(chunk)
    return sha.hexdigest(), size


def media_file_path(rel_path: str | None) -> Path | None:
    """数据库相对路径 → 绝对路径，带越界校验。"""
    if not rel_path:
        return None
    full = (config.DATA_ROOT / rel_path).resolve()
    try:
        full.relative_to(config.DATA_ROOT.resolve())
    except ValueError:
        return None
    return full if full.exists() else None


# ---------- 拍摄时间 / EXIF ----------

def _pillow_exif(path: Path):
    try:
        with Image.open(path) as img:
            return img.getexif()
    except Exception:
        return None


def read_taken_at(path: Path) -> datetime | None:
    """读 EXIF 拍摄时间。JPEG 用 exifread，HEIC/兜底用 Pillow。"""
    try:
        import exifread
        with path.open("rb") as f:
            tags = exifread.process_file(f, details=False)
        raw = tags.get("EXIF DateTimeOriginal") or tags.get("Image DateTime")
        if raw:
            return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass

    exif = _pillow_exif(path)
    if exif is None:
        return None
    try:
        exif_ifd = exif.get_ifd(0x8769)
        raw = exif_ifd.get(0x9003) or exif_ifd.get(0x9004) or exif.get(0x0132)
        if raw:
            return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    return None


def read_exif_summary(path: Path) -> dict:
    """提取少量有用信息存档（相机型号等）。"""
    summary: dict = {}
    try:
        import exifread
        with path.open("rb") as f:
            tags = exifread.process_file(f, details=False)
        for tag, key in (("Image Make", "make"), ("Image Model", "model")):
            value = tags.get(tag)
            if value is not None:
                summary[key] = str(value)
    except Exception:
        pass
    if not summary:
        exif = _pillow_exif(path)
        if exif is not None:
            for tag, key in ((0x010F, "make"), (0x0110, "model")):
                value = exif.get(tag)
                if value:
                    summary[key] = str(value)
    return summary


# ---------- 归档 / 缩略图 ----------

def archive_original(source: Path, taken_at: datetime, sha256_hex: str, move: bool = True) -> Path:
    """把文件收入 originals/年/月/（上传/收件箱用 move，批量导入用 copy）。"""
    target_dir = config.ORIGINALS_DIR / f"{taken_at.year:04d}" / f"{taken_at.month:02d}"
    target_dir.mkdir(parents=True, exist_ok=True)

    stem = taken_at.strftime("%Y%m%d_%H%M%S")
    name = f"{stem}_{sha256_hex[:8]}{source.suffix.lower()}"
    target = target_dir / name
    if target.exists():
        target = target_dir / f"{stem}_{sha256_hex[:12]}{source.suffix.lower()}"
    if target.exists():
        raise MediaError("文件名冲突，请稍后重试")

    if move:
        shutil.move(str(source), str(target))
    else:
        shutil.copy2(str(source), str(target))
    return target


def _write_image_versions(img: Image.Image, stem: str) -> tuple[Path | None, Path | None]:
    """由已矫正方向的图片写出缩略图与中图。"""
    config.THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    thumb_path = medium_path = None
    if max(img.size) > THUMB_LONG_EDGE:
        thumb = img.copy()
        thumb.thumbnail((THUMB_LONG_EDGE, THUMB_LONG_EDGE))
        thumb_path = config.THUMBS_DIR / f"{stem}_small.webp"
        thumb.save(thumb_path, "WEBP", quality=80)
    if max(img.size) > MEDIUM_LONG_EDGE:
        medium = img.copy()
        medium.thumbnail((MEDIUM_LONG_EDGE, MEDIUM_LONG_EDGE))
        medium_path = config.THUMBS_DIR / f"{stem}_medium.jpg"
        medium.save(medium_path, "JPEG", quality=85)
    return thumb_path, medium_path


def make_photo_versions(source: Path) -> tuple[Path | None, Path | None, int, int]:
    """照片缩略图 + 中图（HEIC 已注册解码）。

    HEIC/HEIF 浏览器不能直接显示，无论尺寸多大都必须生成 WebP/JPG 版本。
    """
    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img)
        width, height = img.size
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        if source.suffix.lower() in {".heic", ".heif"}:
            thumb = img.copy()
            thumb.thumbnail((THUMB_LONG_EDGE, THUMB_LONG_EDGE))
            thumb_path = config.THUMBS_DIR / f"{source.stem}_small.webp"
            thumb.save(thumb_path, "WEBP", quality=80)
            medium = img.copy()
            medium.thumbnail((MEDIUM_LONG_EDGE, MEDIUM_LONG_EDGE))
            medium_path = config.THUMBS_DIR / f"{source.stem}_medium.jpg"
            medium.save(medium_path, "JPEG", quality=85)
            return thumb_path, medium_path, width, height
        thumb, medium = _write_image_versions(img, source.stem)
    return thumb, medium, width, height


# ---------- 视频 ----------

def probe_video(path: Path) -> dict:
    """用 ffmpeg -i 的 stderr 解析视频信息（imageio-ffmpeg 不带 ffprobe）。"""
    proc = subprocess.run(
        [FFMPEG, "-hide_banner", "-i", str(path)],
        capture_output=True, text=True, timeout=120,
    )
    info = proc.stderr
    out = {"codec": None, "width": None, "height": None, "duration": None, "has_audio": False}
    video_line = next((l for l in info.splitlines() if "Video:" in l), "")
    m = re.search(r"Video: (\w+)", video_line)
    if m:
        out["codec"] = m.group(1).lower()
    m = re.search(r"(\d{2,5})x(\d{2,5})", video_line)
    if m:
        out["width"], out["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", info)
    if m:
        out["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    out["has_audio"] = "Audio:" in info
    return out


def make_video_cover(path: Path, stem: str) -> tuple[Path | None, Path | None]:
    """抽帧生成视频封面缩略图/中图（同照片规格，可直接进缩略图网格）。"""
    config.TMP_DIR.mkdir(parents=True, exist_ok=True)
    frame = config.TMP_DIR / f"cover_{uuid.uuid4().hex}.jpg"
    try:
        # 先试 0.5 秒处；太短的片段退回第 0 帧
        for seek in ("0.5", "0"):
            proc = subprocess.run(
                [FFMPEG, "-y", "-hide_banner", "-ss", seek, "-i", str(path),
                 "-frames:v", "1", str(frame)],
                capture_output=True, timeout=120,
            )
            if proc.returncode == 0 and frame.exists():
                break
        else:
            return None, None
        with Image.open(frame) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            return _write_image_versions(img, stem)
    except Exception as exc:
        print(f"[video] 封面提取失败 {path.name}: {exc!r}")
        return None, None
    finally:
        frame.unlink(missing_ok=True)


def transcode_video(source: Path) -> Path:
    """转码为 H.264/AAC MP4 兼容版（手机浏览器可直接播放）。"""
    config.PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    target = config.PREVIEWS_DIR / f"{source.stem}_compat.mp4"
    cmd = [
        FFMPEG, "-y", "-hide_banner", "-i", str(source),
        "-vf", f"scale=min({VIDEO_MAX_LONG_EDGE}\\,iw):-2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(target),
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=3600)
    if proc.returncode != 0 or not target.exists():
        raise MediaError(f"视频转码失败: {proc.stderr[-400:].decode(errors='ignore') if isinstance(proc.stderr, bytes) else proc.stderr[-400:]}")
    return target


# ---------- 导入管线 ----------

def process_media(db, tmp_path: Path, original_filename: str,
                  sha256_hex: str | None = None, size: int | None = None,
                  move: bool = True) -> "Media":  # noqa: F821
    """统一导入入口：照片(含HEIC)/视频 → 去重 → 归档 → 版本 → 入库。

    视频若需转码，入库后调用方 commit 并 enqueue_transcode(media.id)。
    """
    from ..models import Media  # 延迟导入避免循环依赖

    suffix = tmp_path.suffix.lower()
    if sha256_hex is None or size is None:
        sha256_hex, size = tmp_path_sha_and_size(tmp_path)

    existing = db.query(Media).filter(Media.sha256 == sha256_hex, Media.deleted_at.is_(None)).first()
    if existing is not None:
        raise DuplicateError(existing)

    taken_at = read_taken_at(tmp_path) or datetime.now()
    archived = archive_original(tmp_path, taken_at, sha256_hex, move=move)
    rel = lambda p: str(p.relative_to(config.DATA_ROOT)).replace("\\", "/")  # noqa: E731

    is_video = suffix in VIDEO_EXTS
    media = Media(
        type="video" if is_video else "photo",
        original_path=rel(archived),
        original_filename=original_filename or archived.name,
        file_size=size,
        sha256=sha256_hex,
        taken_at=taken_at,
        exif_json=json.dumps({} if is_video else read_exif_summary(archived), ensure_ascii=False),
    )

    if is_video:
        try:
            probe = probe_video(archived)
            media.duration_sec = int(probe["duration"] or 0) if probe["duration"] else None
            media.width, media.height = probe["width"], probe["height"]
            needs_transcode = probe["codec"] != "h264" or suffix == ".avi" or suffix == ".mkv" or suffix == ".webm"
        except Exception as exc:
            print(f"[video] 探测失败 {archived.name}: {exc!r}")
            needs_transcode = True
        try:
            thumb, medium = make_video_cover(archived, archived.stem)
            media.thumb_path = rel(thumb) if thumb else None
            media.medium_path = rel(medium) if medium else None
        except Exception as exc:
            print(f"[video] 封面失败 {archived.name}: {exc!r}")
        if needs_transcode:
            media.process_status = "pending"
        else:
            # H.264 的 mp4/mov/m4v 浏览器可直接播放，不转码
            media.preview_path = media.original_path
            media.process_status = "ready"
    else:
        try:
            thumb, medium, width, height = make_photo_versions(archived)
            media.thumb_path = rel(thumb) if thumb else None
            media.medium_path = rel(medium) if medium else None
            media.width, media.height = width, height
        except Exception as exc:
            print(f"[media] 缩略图失败 {archived.name}: {exc!r}")
        media.process_status = "ready"

    db.add(media)
    db.commit()
    db.refresh(media)

    if media.type == "video" and media.process_status == "pending":
        enqueue_transcode(media.id)
    return media


def link_live_pairs(medias: list["Media"]) -> int:  # noqa: F821
    """同一批导入里：照片与视频原始文件名同名 → 配对为实况照片。返回配对数。"""
    if not medias:
        return 0
    photos = {}
    for m in medias:
        if m.type == "photo":
            photos[Path(m.original_filename or "").stem.lower()] = m
    count = 0
    for m in medias:
        if m.type != "video" or m.pair_key:
            continue
        stem = Path(m.original_filename or "").stem.lower()
        photo = photos.get(stem)
        if photo is not None and not photo.pair_key:
            key = uuid.uuid4().hex
            photo.pair_key = key
            m.pair_key = key
            count += 1
    return count


# ---------- 视频转码后台队列 ----------

_transcode_queue: "queue.Queue[int] | None" = None
_worker_lock = threading.Lock()


def enqueue_transcode(media_id: int) -> None:
    global _transcode_queue
    with _worker_lock:
        if _transcode_queue is None:
            import queue
            _transcode_queue = queue.Queue()
            threading.Thread(target=_transcode_loop, daemon=True).start()
    _transcode_queue.put(media_id)


def _transcode_loop() -> None:
    while True:
        media_id = _transcode_queue.get()
        try:
            _do_transcode(media_id)
        except Exception as exc:
            print(f"[transcode] media {media_id} 异常: {exc!r}")
        finally:
            _transcode_queue.task_done()


def _do_transcode(media_id: int) -> None:
    from ..database import SessionLocal
    from ..models import Media

    db = SessionLocal()
    try:
        media = db.get(Media, media_id)
        if media is None:
            return
        src = media_file_path(media.original_path)
        if src is None:
            raise RuntimeError("原始文件缺失")
        print(f"[transcode] 开始 {src.name}")
        target = transcode_video(src)
        media.preview_path = str(target.relative_to(config.DATA_ROOT)).replace("\\", "/")
        if not media.duration_sec:
            probe = probe_video(src)
            media.duration_sec = int(probe["duration"] or 0) if probe["duration"] else None
        media.process_status = "ready"
        media.process_error = None
        db.commit()
        print(f"[transcode] 完成 {src.name}")
    except Exception as exc:
        db.rollback()
        media = db.get(Media, media_id)
        if media is not None:
            media.process_status = "failed"
            media.process_error = str(exc)[:500]
            db.commit()
        print(f"[transcode] media {media_id} 失败: {exc!r}")
    finally:
        db.close()
