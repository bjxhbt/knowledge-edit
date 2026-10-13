from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, TenantMixin, UUIDMixin


class DocumentComment(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """A persisted review thread anchored by a Tiptap comment mark."""

    __tablename__ = "document_comments"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    # 所属送审轮次（可空：平时批注不挂轮次，送审中新建的挂当前轮次备查）
    review_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("review_requests.id", ondelete="SET NULL"), index=True
    )
    content: Mapped[str] = mapped_column(Text)
    quote: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    replies: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
