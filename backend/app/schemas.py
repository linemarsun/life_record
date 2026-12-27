"""请求/响应结构（Pydantic）。"""
from datetime import date, datetime

from pydantic import BaseModel, Field


class SetupIn(BaseModel):
    username: str = Field(default="admin", min_length=2, max_length=50)
    password: str = Field(min_length=6, max_length=64)


class LoginIn(BaseModel):
    username: str
    password: str


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=64)


class BabyIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    gender: str = Field(pattern="^(女|男|保密)$")
    birth_date: date | None = None
    birth_height_cm: float | None = Field(default=None, gt=0, le=120)
    birth_weight_kg: float | None = Field(default=None, gt=0, le=30)


class UploadInitIn(BaseModel):
    filename: str
    size: int | None = None


class MediaPatchIn(BaseModel):
    """拍摄时间/拍摄者修正；None 表示不修改，空字符串表示清空拍摄者。"""
    taken_at: datetime | None = None
    shooter: str | None = Field(default=None, max_length=50)


class ImportIn(BaseModel):
    path: str = Field(min_length=1, max_length=260)
