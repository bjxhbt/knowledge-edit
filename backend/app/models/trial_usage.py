from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class TrialUsage(UUIDMixin, TimestampMixin, Base):
    """体验版账号用量计数（每账号一行，原子自增）。

    ai_used/doc_used/sheet_used 分别对应 AI 调用、文档创建、表格创建的累计次数，
    由 deps.enforce_trial_quota 在请求入口条件自增并限次。
    """

    __tablename__ = "trial_usage"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    ai_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    doc_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sheet_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class RegistrationLog(UUIDMixin, TimestampMixin, Base):
    """体验版注册流水（按 IP 限次与注册量统计的依据）。"""

    __tablename__ = "trial_registration_log"

    ip: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str | None] = mapped_column(String(50))


class CaptchaUsed(Base):
    """图形验证码一次性消费记录（captcha_id 即主键，防 5 分钟窗口内重放）。"""

    __tablename__ = "captcha_used"

    captcha_id: Mapped[str] = mapped_column(String(256), primary_key=True)
