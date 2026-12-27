"""数据模型（M1：user / session_token / baby / media / settings）。

时间统一存本地 naive datetime（家用单时区场景，简化处理）。
"""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    display_name: Mapped[str] = mapped_column(String(50), default="")
    # admin=可管理；viewer=只读（V5 亲情分享预留）
    role: Mapped[str] = mapped_column(String(20), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class SessionToken(Base):
    __tablename__ = "session_token"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class Baby(Base):
    __tablename__ = "baby"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), default="宝宝")
    # 女 / 男 / 保密
    gender: Mapped[str] = mapped_column(String(10), default="女")
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    birth_height_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    birth_weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    avatar_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Media(Base):
    __tablename__ = "media"

    id: Mapped[int] = mapped_column(primary_key=True)
    baby_id: Mapped[int | None] = mapped_column(ForeignKey("baby.id"), nullable=True, index=True)
    # photo | video（M2 起有 video）
    type: Mapped[str] = mapped_column(String(10), default="photo", index=True)

    # 相对 DATA_ROOT 的路径，如 originals/2027/03/xxx.jpg
    original_path: Mapped[str] = mapped_column(String(300))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), index=True)

    thumb_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    medium_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    preview_path: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # 拍摄时间（权威排序依据）；无 EXIF 时用上传时间
    taken_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)

    exif_json: Mapped[str] = mapped_column(Text, default="{}")
    # 拍摄者（M2 落地 UI）
    shooter: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # M2: 处理状态（视频转码）/ 实况配对 / 原始文件名（配对与展示用）
    process_status: Mapped[str] = mapped_column(String(20), default="ready")  # pending|ready|failed
    process_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    pair_key: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    original_filename: Mapped[str | None] = mapped_column(String(200), nullable=True)

    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
