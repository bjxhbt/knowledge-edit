from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CollabYjsUpdate(Base):
    """Yjs 增量日志（append-only）。

    realtime 服务捕获浏览器 Yjs update 后批量上报；重启时按
    created_at 升序回放重建房间状态。record_yjs_updates 以微秒
    递增 created_at 保证多行同批的严格顺序（PG timestamptz 微秒精度足够）。
    """

    __tablename__ = "collab_yjs_updates"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    room_name: Mapped[str] = mapped_column(String(300), index=True)
    update_binary: Mapped[bytes] = mapped_column(LargeBinary)
    state_vector: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
