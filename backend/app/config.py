"""应用配置：从 backend/config.json 读取，首次运行自动生成默认配置。"""
import json
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent          # backend/app
BACKEND_DIR = APP_DIR.parent                        # backend
PROJECT_DIR = BACKEND_DIR.parent                    # 项目根目录
FRONTEND_DIR = PROJECT_DIR / "frontend"

CONFIG_FILE = BACKEND_DIR / "config.json"

DEFAULT_CONFIG = {
    # 照片视频等数据存放的根目录（与程序代码分开，重装系统不丢数据）
    "data_root": r"D:\life_record_data",
    # 服务端口，手机访问 http://电脑IP:8787
    "port": 8787,
    # 登录会话有效期（天）
    "session_days": 30,
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            user_cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(user_cfg, dict):
                cfg.update({k: v for k, v in user_cfg.items() if k in DEFAULT_CONFIG})
        except Exception as exc:  # 配置文件损坏时退回默认值，不让服务起不来
            print(f"[config] config.json 解析失败，使用默认配置: {exc}")
    return cfg


CFG = load_config()

DATA_ROOT = Path(CFG["data_root"])
DB_PATH = DATA_ROOT / "db" / "life_record.db"
ORIGINALS_DIR = DATA_ROOT / "originals"
THUMBS_DIR = DATA_ROOT / "thumbs"
PREVIEWS_DIR = DATA_ROOT / "previews"   # M2 视频
TMP_DIR = DATA_ROOT / "tmp"
INBOX_DIR = DATA_ROOT / "inbox"         # M2 收件箱：放进来即自动入库

PORT = int(CFG["port"])
SESSION_DAYS = int(CFG.get("session_days", 30))


def ensure_dirs() -> None:
    for d in (DATA_ROOT, DB_PATH.parent, ORIGINALS_DIR, THUMBS_DIR, PREVIEWS_DIR, TMP_DIR, INBOX_DIR):
        d.mkdir(parents=True, exist_ok=True)
