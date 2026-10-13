from __future__ import annotations

from sqlalchemy import Boolean, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class Tenant(UUIDMixin, TimestampMixin, Base):
    """租户（扁平：租户 + 成员，无组织/部门树）。

    绑定品牌 / 主题 / AI 配置；业务数据按 tenant_id 隔离。
    code 与前端 brand.id / 部署 ENVIRONMENT 对齐（kjb / xtjs / default）。
    """

    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # 稳定编码：kjb(科技部/一体化) / xtjs(协同办公) / default；与 ENVIRONMENT、前端 brand.id 对齐
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    # 本部署默认租户（新 SSO/COS 用户归属地）。每启动按 ENVIRONMENT 校正，全表恰 1 条
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 品牌 {primary, productName, shortName, logo, logoAlt}，映射前端 BrandInput；余色由前端 withDerivedPalette 派生
    brand: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # 主题 id，引用前端 THEME_PRESETS（default/red/dark），NULL=默认蓝
    theme_id: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # AI 配置 {chat_provider_id, embedding_provider_id, correction_provider_id}；NULL=回退全局 active provider
    ai_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
