"""
文档协同者关联模型

存储文档与协同编辑用户的多对多关系。
每个协同者有独立的权限级别。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DocumentCollaborator(Base):
    """文档协同者关联表"""

    __tablename__ = "document_collaborators"

    # 文档 ID
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # 协同者用户 ID
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # 权限级别: "edit"（编辑）| "view"（只读，预留）
    permission: Mapped[str] = mapped_column(String(20), default="edit")
    # 添加时间
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # 权限最近一次变化时间。协同 WebSocket 服务通过内部校验接口轮询此字段，
    # 使所有已有票据在权限修改/撤销后能被主动断开，而不必等到 JWT 自然过期。
    access_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    # 添加者（文档所有者）
    added_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
