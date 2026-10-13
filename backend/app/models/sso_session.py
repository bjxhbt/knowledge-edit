"""SSO 单点登录会话表

记录每次 SSO 登录签发的本系统 JWT（jti）与主平台 access token 的映射，
用于实现单点登出：主平台登出回调时按 access token 撤销对应会话，
get_current_user 再按 jti 判定该 token 已失效。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, TimestampMixin, UUIDMixin


class SsoSession(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """SSO 登录会话"""

    __tablename__ = "sso_sessions"

    # 本系统 JWT 的 jti（唯一标识），get_current_user 按它判定是否已注销
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # 主平台 access token 的 SHA256（不存明文），登出回调按它定位会话
    sso_access_token_hash: Mapped[str] = mapped_column(String(64), index=True)
    # 关联本系统用户
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    # 是否已注销
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    # 会话过期时间（与 JWT exp 对齐，便于后续清理）
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
