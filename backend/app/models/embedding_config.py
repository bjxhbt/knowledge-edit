from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class EmbeddingProvider(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "embedding_providers"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    api_base: Mapped[str] = mapped_column(String(500), nullable=False)
    api_key: Mapped[str] = mapped_column(String(500), default="", server_default="")
    model: Mapped[str] = mapped_column(String(200), default="bge-m3:latest", server_default="bge-m3:latest")
    timeout: Mapped[int] = mapped_column(Integer, default=120, server_default="120")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 租户归属（NULL=全局，非 NULL=租户私有）
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=True, index=True
    )
