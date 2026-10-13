from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GovArticle(Base):
    __tablename__ = "gov_article"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: uuid.uuid4().hex
    )
    title: Mapped[str] = mapped_column(String(512), index=True)
    tab_category: Mapped[str | None] = mapped_column(String(64), index=True)
    article_type: Mapped[str | None] = mapped_column(String(64), index=True)
    doc_type: Mapped[str | None] = mapped_column(String(64), index=True)
    office: Mapped[str] = mapped_column(String(255), index=True)
    topic_tags: Mapped[str | None] = mapped_column(String(1024))
    source_from: Mapped[str] = mapped_column(String(32), index=True)
    issue_date: Mapped[date] = mapped_column(Date, index=True)
    issue_number: Mapped[str | None] = mapped_column(String(128), index=True)
    full_content: Mapped[str] = mapped_column(Text)
    # 文件上传模式专用字段：file_url 非空即文件型文章（full_content 此时为空或占位）
    file_url: Mapped[str | None] = mapped_column(String(500))
    file_type: Mapped[str | None] = mapped_column(String(16))
    markdown_content: Mapped[str | None] = mapped_column(Text)
    # 分块策略（RAGFlow 分块能力移植）：general/hierarchical/qa/table/email/one/auto
    # auto = 按扩展名与内容特征自动探测（registry._resolve_text_strategy）
    chunk_strategy: Mapped[str | None] = mapped_column(String(20), default="auto", server_default="auto")
    content_summary: Mapped[str | None] = mapped_column(String(2048))
    keywords: Mapped[list[dict] | None] = mapped_column(JSONB)
    punchline: Mapped[str | None] = mapped_column(Text)
    toc: Mapped[list[dict] | None] = mapped_column(JSONB)
    source_url: Mapped[str | None] = mapped_column(String(1024))
    # ── 可见范围（部门权限体系阶段2）──
    # 可见级别：cross_tenant（跨租户公共）/ tenant（本租户）/ department（部门及子部门）/ self（仅本人）
    # 存量数据默认 cross_tenant + 三个关联字段全 NULL，与历史「所有人可见」行为一致
    visibility: Mapped[str] = mapped_column(
        String(20), nullable=False, default="cross_tenant", server_default="cross_tenant", index=True
    )
    # department 级时的目标部门（须与 tenant_id 同租户）
    visibility_dept_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    # 归属租户：tenant/department 级必填；cross_tenant 恒 NULL
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    # 创建人：self 级过滤依据；存量为 NULL
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_synced: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    meta_status: Mapped[int] = mapped_column(Integer, default=0, index=True)
    meta_error: Mapped[str | None] = mapped_column(String(1024))
    create_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    update_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
