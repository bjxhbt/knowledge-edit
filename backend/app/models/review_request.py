from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, TenantMixin, UUIDMixin


class ReviewRequest(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """送审单：文档批阅流程的状态载体（同一文档同时最多一个活跃单）。

    状态机：pending(批阅中) -> submitted(待作者处理) -> done
            pending -> cancelled(作者撤回，本轮作废)
    """

    __tablename__ = "review_requests"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    # 发起人（文档所有者）
    requester_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    # 批阅人
    reviewer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    # pending / submitted / done / cancelled
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    # 送审留言
    message: Mapped[str | None] = mapped_column(Text)
    # 送审时定格的 work 版本（批阅轮次基线）
    baseline_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="SET NULL")
    )
    # 批阅产出的修订稿版本（空 = 已阅无修订）
    track_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="SET NULL")
    )
    # 闭环时间（done/cancelled）
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
