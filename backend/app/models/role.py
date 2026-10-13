from __future__ import annotations

from sqlalchemy import Boolean, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class Role(UUIDMixin, TimestampMixin, Base):
    """角色：permissions 存权限点 code 列表（JSONB）。"""

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(50))  # 显示名
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)  # 唯一编码
    description: Mapped[str | None] = mapped_column(String(200))
    # 权限点 code 列表；nullable=False，user 角色 seed 为 []，super_admin seed 为全部点
    permissions: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    # 内置角色（super_admin/user）不可删；super_admin 的 code/permissions 不可改（防锁死）
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
