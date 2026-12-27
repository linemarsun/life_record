"""媒体接口（M2）：上传(照片/视频/分片)、时间线、查看、编辑、回收站、批量导入。"""
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from .. import config
from ..ageutil import age_text, weekday_text
from ..database import get_db
from ..models import Media
from ..schemas import ImportIn, MediaPatchIn, UploadInitIn
from ..security import get_current_user
from ..services import media_service

router = APIRouter(prefix="/api/media", tags=["media"])

LOW_DISK_RATIO = 0.10  # 剩余空间低于 10% 时拒绝上传
CHUNK_SIZE = 5 * 1024 * 1024  # 分片上传单片 5MB
_UPLOAD_ID_RE = re.compile(r"^[0-9a-f]{32}$")

# Windows 的 mimetypes 注册表可能缺 .webp 等，显式映射
_CONTENT_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp",
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/x-m4v",
}


def _file_response(path: Path, download_name: str | None = None) -> FileResponse:
    media_type = _CONTENT_TYPES.get(path.suffix.lower())
    if download_name:
        return FileResponse(path, filename=download_name, media_type=media_type)
    return FileResponse(path, media_type=media_type)


def _check_disk_space() -> None:
    try:
        usage = shutil.disk_usage(config.DATA_ROOT)
        if usage.total and usage.free / usage.total < LOW_DISK_RATIO:
            raise HTTPException(status_code=507, detail="磁盘剩余空间不足10%，请先清理或备份后再上传")
    except HTTPException:
        raise
    except Exception:
        pass


def media_brief(m: Media) -> dict:
    return {
        "id": m.id,
        "type": m.type,
        "taken_at": m.taken_at.isoformat(timespec="seconds"),
        "thumb_url": f"/api/media/{m.id}/thumb",
        "medium_url": f"/api/media/{m.id}/medium",
        "original_url": f"/api/media/{m.id}/original",
        "preview_url": (f"/api/media/{m.id}/preview" if m.type == "video" else None),
        "process_status": m.process_status,
        "is_live": bool(m.pair_key and m.type == "photo"),
        "is_favorite": m.is_favorite,
    }


def _visible_filter():
    """时间线可见：照片 + 未配对视频（实况照片的配对视频不单独展示）。"""
    return or_(Media.type == "photo", Media.pair_key.is_(None))


def _get_owned_media(media_id: int, db: Session) -> Media:
    media = db.get(Media, media_id)
    if media is None or media.deleted_at is not None:
        raise HTTPException(status_code=404, detail="文件不存在")
    return media


# ---------- 上传（小文件直传） ----------

@router.post("/upload")
def upload(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    """批量上传照片/视频。逐个返回：added / duplicate / error。"""
    _check_disk_space()
    results = []
    added_medias = []
    for uf in files:
        filename = uf.filename or "未命名"
        suffix = Path(filename).suffix.lower()
        tmp_path = None
        try:
            tmp_path, sha256_hex, size = media_service.save_stream_to_tmp(uf, suffix or ".jpg")
            media = media_service.process_media(db, tmp_path, original_filename=filename,
                                                sha256_hex=sha256_hex, size=size, move=True)
            added_medias.append(media)
            results.append({"file": filename, "status": "added", "media": media_brief(media)})
        except media_service.DuplicateError as exc:
            results.append({"file": filename, "status": "duplicate", "reason": str(exc)})
        except media_service.MediaError as exc:
            results.append({"file": filename, "status": "error", "reason": str(exc)})
        except Exception as exc:
            print(f"[upload] {filename} 处理失败: {exc!r}")
            results.append({"file": filename, "status": "error", "reason": "处理失败，文件格式可能不受支持"})
        finally:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            uf.file.close()
    if added_medias:
        if media_service.link_live_pairs(added_medias):
            db.commit()
    return {"results": results}


# ---------- 分片上传（大文件 + 断点续传） ----------

def _chunk_dir(upload_id: str) -> Path:
    if not _UPLOAD_ID_RE.match(upload_id):
        raise HTTPException(status_code=400, detail="uploadId 不合法")
    return config.TMP_DIR / "chunks" / upload_id


@router.post("/upload/init")
def upload_init(data: UploadInitIn, _user=Depends(get_current_user)):
    _check_disk_space()
    upload_id = uuid.uuid4().hex
    _chunk_dir(upload_id).mkdir(parents=True, exist_ok=True)
    return {"uploadId": upload_id, "chunkSize": CHUNK_SIZE}


@router.post("/upload/chunk/{upload_id}/{index}")
async def upload_chunk(upload_id: str, index: int, request: Request, _user=Depends(get_current_user)):
    if index < 0 or index > 100000:
        raise HTTPException(status_code=400, detail="分片序号不合法")
    chunk_dir = _chunk_dir(upload_id)
    chunk_dir.mkdir(parents=True, exist_ok=True)
    body = await request.body()
    if not body:
        raise HTTPException(status_code=400, detail="分片内容为空")
    (chunk_dir / f"chunk_{index:06d}").write_bytes(body)
    return {"ok": True}


@router.get("/upload/status/{upload_id}")
def upload_status(upload_id: str, _user=Depends(get_current_user)):
    chunk_dir = _chunk_dir(upload_id)
    received = sorted(
        int(m.group(1)) for p in chunk_dir.glob("chunk_*")
        if (m := re.match(r"chunk_(\d+)", p.name))
    )
    return {"received": received, "chunkSize": CHUNK_SIZE}


@router.post("/upload/complete/{upload_id}")
def upload_complete(upload_id: str, data: UploadInitIn, db: Session = Depends(get_db),
                    _user=Depends(get_current_user)):
    chunk_dir = _chunk_dir(upload_id)
    if not chunk_dir.exists():
        raise HTTPException(status_code=404, detail="分片不存在或已被清理")
    chunks = sorted(chunk_dir.glob("chunk_*"), key=lambda p: int(p.name.split("_")[1]))

    config.TMP_DIR.mkdir(parents=True, exist_ok=True)
    suffix = Path(data.filename or "").suffix.lower() or ".bin"
    tmp_path = config.TMP_DIR / f"chunked_{uuid.uuid4().hex}{suffix}"
    try:
        with tmp_path.open("wb") as out:
            for c in chunks:
                out.write(c.read_bytes())
        media = media_service.process_media(db, tmp_path, original_filename=data.filename or "",
                                            move=True)
        result = {"file": data.filename, "status": "added", "media": media_brief(media)}
        return {"results": [result]}
    except media_service.DuplicateError as exc:
        return {"results": [{"file": data.filename, "status": "duplicate", "reason": str(exc)}]}
    except media_service.MediaError as exc:
        return {"results": [{"file": data.filename, "status": "error", "reason": str(exc)}]}
    finally:
        tmp_path.unlink(missing_ok=True)
        shutil.rmtree(chunk_dir, ignore_errors=True)


@router.post("/upload/abort/{upload_id}")
def upload_abort(upload_id: str, _user=Depends(get_current_user)):
    shutil.rmtree(_chunk_dir(upload_id), ignore_errors=True)
    return {"ok": True}


# ---------- 时间线 / 月份 ----------

@router.get("/months")
def months(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    from ..models import Baby

    baby = db.query(Baby).order_by(Baby.id).first()
    birth = baby.birth_date if baby else None
    rows = (
        db.query(func.strftime("%Y-%m", Media.taken_at).label("month"), func.count(Media.id))
        .filter(Media.deleted_at.is_(None), _visible_filter())
        .group_by("month")
        .order_by(desc("month"))
        .all()
    )
    items = []
    for month, count in rows:
        first_day = datetime.strptime(month, "%Y-%m")
        items.append({"month": month, "count": count,
                      "age_label": age_text(birth, first_day) or None})
    return {"months": items}


@router.get("/timeline")
def timeline(
    month: str | None = None,
    page: int = 1,
    page_size: int = 60,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    page_size = min(max(page_size, 10), 200)
    query = db.query(Media).filter(Media.deleted_at.is_(None), _visible_filter())
    if month:
        query = query.filter(func.strftime("%Y-%m", Media.taken_at) == month)
    total = query.count()
    rows = (
        query.order_by(desc(Media.taken_at), desc(Media.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    from ..models import Baby
    baby = db.query(Baby).order_by(Baby.id).first()
    birth = baby.birth_date if baby else None

    groups: dict[str, dict] = {}
    for m in rows:
        day = m.taken_at.date()
        key = day.isoformat()
        if key not in groups:
            groups[key] = {
                "date": key,
                "date_text": f"{day.year}年{day.month}月{day.day}日",
                "weekday": weekday_text(day),
                "age_text": age_text(birth, m.taken_at),
                "items": [],
            }
        groups[key]["items"].append(media_brief(m))

    return {"total": total, "page": page,
            "has_more": page * page_size < total, "groups": list(groups.values())}


# ---------- 文件访问 ----------

@router.get("/{media_id}/thumb")
def get_thumb(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    media = _get_owned_media(media_id, db)
    path = (media_service.media_file_path(media.thumb_path)
            or media_service.media_file_path(media.original_path))
    if path is None:
        raise HTTPException(status_code=404, detail="文件缺失")
    return _file_response(path)


@router.get("/{media_id}/medium")
def get_medium(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    media = _get_owned_media(media_id, db)
    path = (media_service.media_file_path(media.medium_path)
            or media_service.media_file_path(media.original_path))
    if path is None:
        raise HTTPException(status_code=404, detail="文件缺失")
    return _file_response(path)


@router.get("/{media_id}/preview")
def get_preview(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """视频播放地址：转码完成的兼容版；未完成则回退原文件。"""
    media = _get_owned_media(media_id, db)
    path = (media_service.media_file_path(media.preview_path)
            or media_service.media_file_path(media.original_path))
    if path is None:
        raise HTTPException(status_code=404, detail="文件缺失")
    return _file_response(path)


@router.get("/{media_id}/original")
def get_original(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    media = _get_owned_media(media_id, db)
    path = media_service.media_file_path(media.original_path)
    if path is None:
        raise HTTPException(status_code=404, detail="文件缺失")
    filename = Path(media.original_path).name
    return _file_response(path, download_name=quote(filename))


# ---------- 详情 / 编辑（拍摄时间、拍摄者） ----------

@router.get("/{media_id}/detail")
def get_detail(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    media = _get_owned_media(media_id, db)
    pair_id = None
    if media.pair_key:
        pair = db.query(Media).filter(Media.pair_key == media.pair_key, Media.id != media.id).first()
        pair_id = pair.id if pair else None
    return {
        "id": media.id,
        "type": media.type,
        "taken_at": media.taken_at.isoformat(timespec="seconds"),
        "shooter": media.shooter,
        "original_filename": media.original_filename,
        "duration_sec": media.duration_sec,
        "width": media.width,
        "height": media.height,
        "process_status": media.process_status,
        "process_error": media.process_error,
        "pair_id": pair_id,
        "is_live": bool(media.pair_key and media.type == "photo"),
        "file_size": media.file_size,
    }


@router.patch("/{media_id}")
def patch_media(media_id: int, data: MediaPatchIn,
                db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """手动修正拍摄时间/拍摄者（微信传图丢 EXIF 的补救措施）。"""
    media = _get_owned_media(media_id, db)
    changed = False
    if data.taken_at is not None:
        media.taken_at = data.taken_at
        changed = True
    if data.shooter is not None:
        media.shooter = data.shooter.strip() or None
        changed = True
    if changed:
        db.commit()
    return {"ok": True, "taken_at": media.taken_at.isoformat(timespec="seconds"),
            "shooter": media.shooter}


# ---------- 回收站 ----------

@router.get("/trash")
def trash_list(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    rows = (db.query(Media).filter(Media.deleted_at.is_not(None))
            .order_by(desc(Media.deleted_at)).limit(500).all())
    return {"items": [media_brief(m) for m in rows], "total": len(rows)}


@router.delete("/{media_id}")
def trash_media(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """移入回收站（软删除，原始文件保留）。"""
    media = _get_owned_media(media_id, db)
    media.deleted_at = datetime.now()
    db.commit()
    return {"ok": True}


@router.post("/{media_id}/restore")
def restore_media(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    media = db.get(Media, media_id)
    if media is None:
        raise HTTPException(status_code=404, detail="文件不存在")
    media.deleted_at = None
    db.commit()
    return {"ok": True}


@router.delete("/{media_id}/purge")
def purge_media(media_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """彻底删除：物理删除原始文件与派生文件，不可恢复。实况照片对一起删。"""
    media = db.get(Media, media_id)
    if media is None:
        raise HTTPException(status_code=404, detail="文件不存在")
    if media.pair_key:
        for pair in db.query(Media).filter(Media.pair_key == media.pair_key).all():
            _delete_files(pair)
            db.delete(pair)
    else:
        _delete_files(media)
        db.delete(media)
    db.commit()
    return {"ok": True}


def _delete_files(media: Media) -> None:
    for field in ("original_path", "thumb_path", "medium_path", "preview_path"):
        path = media_service.media_file_path(getattr(media, field))
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                print(f"[purge] 删除失败 {path}: {exc!r}")


# ---------- 电脑批量导入 ----------

@router.post("/import-folder")
def import_folder(data: ImportIn, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """批量导入电脑文件夹（递归扫描，复制入库，原文件保留）。"""
    _check_disk_space()
    folder = Path(data.path)
    if not folder.is_dir():
        raise HTTPException(status_code=400, detail="文件夹不存在，请检查路径")
    media_exts = media_service.PHOTO_EXTS | media_service.VIDEO_EXTS
    files = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in media_exts]
    if not files:
        return {"total": 0, "added": 0, "duplicates": 0, "failed": [], "pairs": 0}
    if len(files) > 3000:
        raise HTTPException(status_code=400,
                            detail=f"文件数过多({len(files)})，请分批导入（单次上限3000）")

    added, duplicates, failed, added_medias = 0, 0, [], []
    for path in files:
        try:
            media = media_service.process_media(db, path, original_filename=path.name, move=False)
            added += 1
            added_medias.append(media)
        except media_service.DuplicateError:
            duplicates += 1
        except media_service.MediaError as exc:
            failed.append({"file": path.name, "reason": str(exc)})
        except Exception as exc:
            print(f"[import] {path.name} 失败: {exc!r}")
            failed.append({"file": path.name, "reason": "处理失败"})
    pairs = media_service.link_live_pairs(added_medias)
    if added_medias:
        db.commit()
    return {"total": len(files), "added": added, "duplicates": duplicates,
            "failed": failed, "pairs": pairs}
