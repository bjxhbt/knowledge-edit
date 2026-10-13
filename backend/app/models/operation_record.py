from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, TimestampMixin, UUIDMixin


class OperationRecord(UUIDMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "operation_records"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    op_type: Mapped[str] = mapped_column(String(30))  # "proofread" | "compare" | "plagiarism" | "generation"
    input_summary: Mapped[str | None] = mapped_column(Text)  # input summary (first 200 chars)
    result_summary: Mapped[str | None] = mapped_column(Text)  # result summary
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB)
