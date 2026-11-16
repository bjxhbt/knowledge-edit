"""应用工厂（F3-B1）：显式模块表 → FastAPI 实例。

装配顺序（有依赖，勿乱）：
1. set_enabled_modules 登记启用模块（路由组装/seed/lifespan 全部读登记态）；
2. build_api_router 按登记态组装 v1 路由；
3. FastAPI 实例挂 lifespan（main.py 定义，延时导入避免循环）。

入口约定：uvicorn app.main:app 不变——main.py 底部 `app = create_app()`。
"""

from __future__ import annotations

from fastapi import FastAPI

from app.core.config import settings
from app.core.modules import set_enabled_modules


def _schema_kwargs() -> dict:
    # 体验部署不暴露 API Schema（/docs /redoc /openapi.json）：公网 strangers 可借此
    # 枚举全部端点与参数形状，属于无谓的攻击面放大；内部部署保留便于联调。
    return {} if not settings.TRIAL_MODE else {"docs_url": None, "redoc_url": None, "openapi_url": None}


def create_app(modules: list[str] | None = None) -> FastAPI:
    """装配应用。modules=None 时按 settings.ENABLED_MODULES（部署环境变量）。"""
    set_enabled_modules(modules)

    # 延时导入：lifespan 与路由聚合都在 main 侧定义，避免循环
    from app.api.v1.router import build_api_router
    from app.main import lifespan

    application = FastAPI(title=settings.APP_NAME, lifespan=lifespan, **_schema_kwargs())
    application.include_router(build_api_router())

    # 认证中心服务端回调接口（独立于 /api/v1 命名空间，地址按协议固定登记在认证中心 sys_client）
    from app.core.modules import module_enabled

    if module_enabled("iam"):
        from app.api.v1.iam import iam_sync_router

        application.include_router(iam_sync_router, prefix="/api/iam", tags=["iam"])

    return application
