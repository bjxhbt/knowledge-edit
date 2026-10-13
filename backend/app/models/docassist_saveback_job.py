"""文档中台定稿回传重试队列。

save-back 网络/5xx 失败时任务落表：缓存同一份回传字节（docx 字节具备确定性——
重新导出字节会变、幂等键失效会产生重复版本，故重试必须复用缓存字节），
按 1m/5m/30m 指数退避惰性重试（每次定稿/import 触发时顺带处理到期任务）。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, TimestampMixin, UUIDMixin


class DocAssistSavebackJob(UUIDMixin, TimestampMixin, TenantMixin, Base):
    __tablename__ = "docassist_saveback_jobs"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    external_id: Mapped[str] = mapped_column(String(100), index=True)
    # 编辑基线（审计字段，中台侧不影响处理逻辑）
    base_sha256: Mapped[str | None] = mapped_column(String(64))
    # 回传内容哈希（对 file_base64 解码后的 docx 字节计算，中台重算校验 + 幂等键）
    content_sha256: Mapped[str] = mapped_column(String(64), index=True)
    # 缓存的回传字节（Base64）——重试必须复用，不可重新导出
    file_base64: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(String(500))
    # 入队时的内容快照（我方 HTML 态哈希）：重试成功后按「实际送达的内容」更新同步快照，
    # 而不是文档当前内容（文档在重试期间可能又前进了）
    content_snapshot_sha: Mapped[str | None] = mapped_column(String(64))
    editor_name: Mapped[str | None] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
