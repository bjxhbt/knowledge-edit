from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, TimestampMixin, UUIDMixin


class UploadedDoc(UUIDMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "uploaded_docs"

    title: Mapped[str] = mapped_column(String(500))
    file_key: Mapped[str | None] = mapped_column(String(500))
    summary: Mapped[str | None] = mapped_column(Text)
    suggested_questions: Mapped[dict | None] = mapped_column(JSONB)
    is_chunked: Mapped[bool] = mapped_column(Boolean, default=False)
    # 上传者（既有表原本无 user_id=bug，迁移补列；新写入填 current_user.id）
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True
    )
