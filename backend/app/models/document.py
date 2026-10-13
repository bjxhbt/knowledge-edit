from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, TimestampMixin, UUIDMixin


class Document(UUIDMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "documents"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(500))
    doc_type: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    content_html: Mapped[str | None] = mapped_column(Text)
    file_key: Mapped[str | None] = mapped_column(String(500))
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB)
    # Excel 协同文档存 Univer 快照（word 协同仍用 content_html）
    content_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # ---- 来源标记与文档中台对接 ----
    # source: manual=新建 / local=本地导入 / docassist=文档中台导入（开放接口导入的历史数据同归此类）
    source: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual", nullable=False)
    # 中台文档稳定标识（幂等键，tenant 内唯一，本地文档为 NULL）；external_path 为中台内路径，仅展示
    external_id: Mapped[str | None] = mapped_column(String(100))
    external_path: Mapped[str | None] = mapped_column(String(500))
    # 最近一次与中台同步（导入/定稿）的内容哈希与中台版本号——打开时对账与定稿基线的依据
    sync_baseline_sha256: Mapped[str | None] = mapped_column(String(64))
    sync_external_version: Mapped[int | None] = mapped_column(Integer)
    sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
