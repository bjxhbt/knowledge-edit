from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class Department(UUIDMixin, TimestampMixin, Base):
    """部门（租户内树形组织）。path 为物化路径（含尾斜杠），用于祖先链查询。

    租户隔离：所有查询先按 tenant_id 过滤；code/sso_subject 租户内唯一。
    sso_subject 为外部平台部门标识（如一体化 deptNo），外部登录同步时匹配用。
    """

    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_departments_tenant_code"),
        UniqueConstraint(
            "tenant_id",
            "sso_subject",
            name="uq_departments_tenant_sso_subject",
        ),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # 租户内唯一编码
    code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # 上级部门，NULL=顶层
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # 外部平台部门唯一标识（如一体化 deptNo）；本期仅存储不做同步
    sso_subject: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 物化路径：根到当前节点 ID 路径，统一含尾斜杠（/u1/u2/），防 /u1 误匹配 /u12/
    path: Mapped[str] = mapped_column(String(1024), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class UserDepartment(UUIDMixin, TimestampMixin, Base):
    """用户-部门关联。一期一人一部门（UNIQUE(user_id)），二期放开多部门时删约束即可。"""

    __tablename__ = "user_departments"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_departments_user"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # 冗余租户，便于按租户过滤（与 departments.tenant_id 一致）
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
