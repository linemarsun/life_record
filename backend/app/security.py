"""密码哈希与登录会话。

- 密码：PBKDF2-SHA256（标准库实现，无额外依赖）
- 会话：随机 token 存数据库 + HttpOnly Cookie，服务重启不掉线
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from . import config
from .database import get_db
from .models import SessionToken, User

COOKIE_NAME = "lr_session"
_PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS)
    return f"pbkdf2${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest_hex = stored.split("$", 2)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def create_session(db: Session, user_id: int, response: Response) -> None:
    token = secrets.token_hex(32)
    expires_at = datetime.now() + timedelta(days=config.SESSION_DAYS)
    db.add(SessionToken(token=token, user_id=user_id, expires_at=expires_at))
    db.commit()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=config.SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
    )


def destroy_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        row = db.get(SessionToken, token)
        if row:
            db.delete(row)
            db.commit()
    response.delete_cookie(COOKIE_NAME)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """FastAPI 依赖：校验 Cookie 会话，返回当前用户；同时做会话续期。"""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="未登录")

    row = db.get(SessionToken, token)
    if row is None or row.expires_at < datetime.now():
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")

    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="账号不存在")

    # 会话续期：剩余有效期不足一半时延长，避免每次请求都写库
    full = timedelta(days=config.SESSION_DAYS)
    if row.expires_at - datetime.now() < full / 2:
        row.expires_at = datetime.now() + full
        db.commit()

    return user
