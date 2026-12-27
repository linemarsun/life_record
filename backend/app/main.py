"""life_record 服务入口。

双击 backend/scripts/start.bat 启动；启动后会打印手机访问地址并自动打开浏览器。
"""
import socket
import threading
import webbrowser

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .database import init_db
from .routers import auth, baby, media

app = FastAPI(title="life_record 宝宝成长记录", docs_url=None, redoc_url=None)

app.include_router(auth.router)
app.include_router(baby.router)
app.include_router(media.router)

STATIC_DIR = config.FRONTEND_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
(config.FRONTEND_DIR / "static" / "icons").mkdir(parents=True, exist_ok=True)

app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")


@app.middleware("http")
async def no_cache_for_app_shell(request, call_next):
    """前端资源一律 no-cache（每次回源校验）。

    家庭局域网带宽足够，正确性优先：保证程序更新后手机/电脑立即生效，
    避免出现"改了代码但界面还是旧版"的问题。
    """
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path == "/manifest.webmanifest" or path.startswith("/assets"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(config.FRONTEND_DIR / "index.html")


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(config.FRONTEND_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.on_event("startup")
def on_startup():
    config.ensure_dirs()
    init_db()
    # M2：收件箱自动导入（放文件到 数据目录/inbox/ 即入库）
    from .services import inbox
    inbox.start_watcher()


def lan_ip() -> str:
    """取本机局域网 IP（不发实际网络请求）。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("223.5.5.5", 80))  # 仅用于确定路由出口，不发包
            ip = s.getsockname()[0]
        finally:
            s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def _open_browser_later(url: str) -> None:
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()


if __name__ == "__main__":
    config.ensure_dirs()
    url_local = f"http://127.0.0.1:{config.PORT}"
    url_lan = f"http://{lan_ip()}:{config.PORT}"
    print("=" * 52)
    print("  宝宝成长记录 已启动")
    print(f"  本机访问：  {url_local}")
    print(f"  手机访问：  {url_lan}   （手机需连同一WiFi）")
    print("  首次用手机访问若失败：允许Windows防火墙弹窗，")
    print("  或在防火墙设置中放行 Python 端口。")
    print("  关闭本窗口即停止服务。")
    print("=" * 52)
    _open_browser_later(url_local)
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=config.PORT, log_level="warning")
