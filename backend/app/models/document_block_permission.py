from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DocumentBlockPermission(Base):
    """段落级写权限（owner 手动授权覆盖层）。

    段落归属本体存在 content_html 的 data-block-owner 属性里（随 Yjs
    同步、随保存落库）；本表只存 owner 对特定段落的显式授权。默认拒绝：
    can_write=True 的行才进权限 map，无行即无权限。
    block_id 是编辑器生成的字符串 ID（data-block-id），非数据库外键。
    """

    __tablename__ = "document_block_permissions"
    __table_args__ = (
        UniqueConstraint("document_id", "block_id", "user_id", name="uq_doc_block_permission_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    block_id: Mapped[str] = mapped_column(String(100), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    can_write: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
