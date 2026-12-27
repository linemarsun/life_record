"""收件箱自动导入：往 数据目录/inbox/ 里放照片视频，30 秒内自动入库并清空收件箱。

重复文件移入 inbox/_重复/，处理失败移入 inbox/_失败/，保持收件箱干净可审查。
"""
import shutil
import threading
import time

from .. import config
from . import media_service

_SCAN_INTERVAL = 30      # 扫描周期（秒）
_STABLE_SECONDS = 5      # 文件落盘需稳定这么久才导入（避免复制一半的文件）
_started = False
_lock = threading.Lock()


def start_watcher() -> None:
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, daemon=True).start()


def _loop() -> None:
    config.ensure_dirs()
    while True:
        time.sleep(_SCAN_INTERVAL)
        try:
            scan_once()
        except Exception as exc:
            print(f"[inbox] 扫描异常: {exc!r}")


def scan_once() -> int:
    """扫一轮收件箱，返回成功导入数。"""
    inbox = config.INBOX_DIR
    if not inbox.exists():
        return 0
    media_exts = media_service.PHOTO_EXTS | media_service.VIDEO_EXTS
    pending = []
    for p in inbox.iterdir():
        if not p.is_file() or p.suffix.lower() not in media_exts:
            continue
        try:
            if time.time() - p.stat().st_mtime > _STABLE_SECONDS:
                pending.append(p)
        except OSError:
            pass  # 文件正在被移动/复制，下轮再处理
    if not pending:
        return 0

    from ..database import SessionLocal

    db = SessionLocal()
    imported = []
    try:
        for path in pending:
            try:
                media = media_service.process_media(
                    db, path, original_filename=path.name, move=True
                )
                imported.append(media)
            except media_service.DuplicateError:
                _quarantine(path, inbox / "_重复")
            except Exception as exc:
                print(f"[inbox] 导入失败 {path.name}: {exc!r}")
                _quarantine(path, inbox / "_失败")
        if imported:
            media_service.link_live_pairs(imported)
            db.commit()
    finally:
        db.close()
    return len(imported)


def _quarantine(path, target_dir) -> None:
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        dest = target_dir / path.name
        if dest.exists():  # 同名再加哈希前缀，绝不覆盖
            dest = target_dir / f"{int(time.time())}_{path.name}"
        shutil.move(str(path), str(dest))
    except Exception as exc:
        print(f"[inbox] 隔离失败 {path.name}: {exc!r}")
