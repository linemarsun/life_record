"""登录认证：首次运行创建管理员密码，之后正常登录。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import SessionToken, User
from ..schemas import ChangePasswordIn, LoginIn, SetupIn
from ..security import (
    COOKIE_NAME,
    create_session,
    destroy_session,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_brief(user: User) -> dict:
    return {"id": user.id, "username": user.username, "display_name": user.display_name, "role": user.role}


@router.get("/status")
def auth_status(db: Session = Depends(get_db)):
    """前端据此显示"创建管理员密码"或"登录"表单。"""
    has_user = db.query(User.id).first() is not None
    return {"needs_setup": not has_user}


@router.post("/setup")
def setup(data: SetupIn, db: Session = Depends(get_db), response: Response = None):
    if db.query(User.id).first() is not None:
        raise HTTPException(status_code=400, detail="管理员已创建，请直接登录")
    user = User(username=data.username, password_hash=hash_password(data.password), display_name="爸爸妈妈")
    db.add(user)
    db.commit()
    create_session(db, user.id, response)
    return {"user": _user_brief(user)}


@router.post("/login")
def login(data: LoginIn, db: Session = Depends(get_db), response: Response = None):
    user = db.query(User).filter(User.username == data.username).first()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=400, detail="用户名或密码不对")
    create_session(db, user.id, response)
    return {"user": _user_brief(user)}


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db), response: Response = None):
    destroy_session(db, request, response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"user": _user_brief(user)}


@router.post("/change-password")
def change_password(
    data: ChangePasswordIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(data.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码不对")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    # 其他设备的会话全部失效（当前设备的这条保留）
    current_token = request.cookies.get(COOKIE_NAME)
    db.query(SessionToken).filter(
        SessionToken.user_id == user.id, SessionToken.token != current_token
    ).delete(synchronize_session=False)
    db.commit()
    return {"ok": True}
