from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class RerankProvider(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "rerank_providers"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    api_base: Mapped[str] = mapped_column(String(500), nullable=False)
    api_key: Mapped[str] = mapped_column(String(500), default="", server_default="")
    model: Mapped[str] = mapped_column(String(200), default="bge-reranker-v2-m3", server_default="bge-reranker-v2-m3")
    timeout: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    # 送入精排的候选数量上限（搜索页/AI 问答共用）
    candidate_n: Mapped[int] = mapped_column(Integer, default=40, server_default="40")
    # 精排后保留的最终条数（AI 问答取前 N 篇作为上下文）
    top_k: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    # 激活位（全表互斥，激活即视为精排开关打开）
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 租户归属（NULL=全局，非 NULL=租户私有）
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=True, index=True
    )
