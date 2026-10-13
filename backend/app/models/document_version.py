from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint, func, DateTime
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, UUIDMixin


class DocumentVersion(UUIDMixin, TenantMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_doc_version"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    content_html: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(500))
    change_type: Mapped[str] = mapped_column(String(20), default="save")
    change_summary: Mapped[dict | None] = mapped_column(JSONB)
    # work is the clean, editable document state; track retains review marks.
    version_type: Mapped[str] = mapped_column(String(16), default="work", nullable=False)
    parent_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    # 里程碑版本对应的中台版本号（仅中台导入/定稿版本有值）；工作版本为 NULL，
    # 展示层据此拼小数标签（如基线 v3 后的第 2 个工作版本显示 v3.2）
    external_version: Mapped[int | None] = mapped_column(Integer)
    created_at = mapped_column(DateTime, server_default=func.now())
