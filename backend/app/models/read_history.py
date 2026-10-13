from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class ReadHistory(TenantMixin, Base):
    """用户文章阅读历史"""
    __tablename__ = "read_history"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: uuid.uuid4().hex
    )
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    article_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    article_title: Mapped[str] = mapped_column(String(500), nullable=False)
    tab_category: Mapped[str] = mapped_column(String(64), default="")
    accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
