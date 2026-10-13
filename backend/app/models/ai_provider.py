from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class AIProvider(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "ai_providers"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    api_base: Mapped[str] = mapped_column(String(500), nullable=False)
    api_key: Mapped[str] = mapped_column(String(500), default="", server_default="")
    default_model: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # AI 调用超时配置（秒）
    timeout_chat: Mapped[int] = mapped_column(Integer, default=120, server_default="120")
    timeout_stream: Mapped[int] = mapped_column(Integer, default=180, server_default="180")
    timeout_metadata: Mapped[int] = mapped_column(Integer, default=300, server_default="300")

    # 生成调用参数（针对 deepseek-r1 等模型稳态生成公文，可在 AI 配置页调整）
    temperature: Mapped[float] = mapped_column(Float, default=0.1, server_default="0.1")
    top_p: Mapped[float] = mapped_column(Float, default=0.3, server_default="0.3")
    num_ctx: Mapped[int] = mapped_column(Integer, default=32768, server_default="32768")
    num_predict: Mapped[int] = mapped_column(Integer, default=4096, server_default="4096")

    # 按场景覆盖的生成参数：{scene: {temperature/top_p/num_ctx/num_predict}}
    # 未填的字段沿用全局默认（上面四个）
    scene_overrides: Mapped[dict | None] = mapped_column(JSONB)
    # 租户归属（NULL=全局目录行，非 NULL=租户私有行可放专属 key/endpoint）
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=True, index=True
    )
