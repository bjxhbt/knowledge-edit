from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin, TimestampMixin, UUIDMixin


class ApiCaller(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """开放 API 调用方：外部系统接入本编辑器的凭据主体。

    - app_id 公开（请求头携带），app_secret 服务端留存用于签名校验——与
      ai_providers.api_key 同为明文存储惯例（私有化部署、数据库不出内网）。
    - owner_user_id：经调用方接入生成的文档归属到此用户（对接账号），
      避免外部文档散落在随机用户名下。
    """

    __tablename__ = "api_callers"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    contact: Mapped[str | None] = mapped_column(String(200))
    app_id: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    app_secret: Mapped[str] = mapped_column(String(100), nullable=False)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 保存回传：嵌入页手动保存后向该地址推送编辑结果文件（multipart）
    callback_url: Mapped[str | None] = mapped_column(String(500))
    # 回调附带的自定义请求头（如对方网关自身的鉴权头 {"Authorization": "Bearer x"}）；
    # 我方 X-Aiga-* 签名头与 Content-Type 不可被覆盖
    callback_headers: Mapped[dict | None] = mapped_column(JSONB)
    # 编辑链接对外基址：该调用方终端用户打开 edit_url 的地址前缀（对接方可用自己
    # 的网关域名代理本系统，故各调用方可能不同）。空则用全局 OPEN_API_PUBLIC_BASE；
    # 两者皆空时 intake / edit-url 直接报错——绝不回落 request.base_url，否则经代理
    # 接入的调用方拿到的是打不开的链接
    public_base: Mapped[str | None] = mapped_column(String(500))
