from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class SearchLog(TenantMixin, Base):
    __tablename__ = "search_log"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: uuid.uuid4().hex
    )
    query: Mapped[str] = mapped_column(String(256), index=True)
    user_id: Mapped[str | None] = mapped_column(String(64), index=True)
    search_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
