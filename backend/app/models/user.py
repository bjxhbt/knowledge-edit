from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.role import Role
    from app.models.tenant import Tenant
    from app.models.department import UserDepartment


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    display_name: Mapped[str | None] = mapped_column(String(100))
    # 旧角色列：迁移期与 roles.code 同步双写，长度对齐 String(50)（自定义角色 code 可超 20）
    role: Mapped[str] = mapped_column(String(50), default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # 协作可发现性：关=不出现在协作者选人搜索结果（体验版默认关，防陌生人枚举/定向添加）
    discoverable: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # 本地账号首登/重置后强制改密标记；SSO/COS 恒 False（无本地密码）
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # SSO 平台稳定用户标识（连接键）。本地账号为 NULL，故 SSO 登录永不命中本地账号，杜绝越权接管
    sso_subject: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    # SSO 用户信息全量存档（含组织机构），原样落库、重复登录覆盖更新
    sso_profile: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # RBAC 关联角色。nullable（迁移期 + 外部用户新建兜底）；鉴权层对 None 返回空权限集
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    # 角色对象。lazy="raise" 强制 eager load，杜绝 async 下懒加载触发 MissingGreenlet
    rbac_role: Mapped["Role | None"] = relationship(
        "Role", foreign_keys=[role_id], lazy="raise"
    )
    # 租户归属（扁平，无组织/部门树）。每用户必属一租户；数据隔离层按 tenant_id 过滤
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # 租户对象。lazy="raise" 强制 eager load（UserOut 取 brand/theme 时由查询 joinedload）
    tenant: Mapped["Tenant"] = relationship(
        "Tenant", foreign_keys=[tenant_id], lazy="raise"
    )
    # 部门关联（一期一人一部门）。lazy="raise" 强制 eager load，UserOut 取部门信息时由查询方 selectinload
    user_departments: Mapped[list["UserDepartment"]] = relationship(
        "UserDepartment", lazy="raise"
    )

    @property
    def permissions(self) -> set[str]:
        """当前用户有效权限点集合（调用方需已 eager-load rbac_role）。"""
        return set((self.rbac_role.permissions or []) if self.rbac_role else [])
