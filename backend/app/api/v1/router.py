"""API v1 路由聚合：按业务模块条件挂载。

模块边界（商业化可裁剪）：
- core（恒挂载）：认证/RBAC/租户/审计/AI 底座/编辑内核/向量化切片等共享能力
- editor：公文编辑 + 文档/版本/批注/修订/审阅 + 比对 + 排版模板
- ai：AI 驱动的编辑增强（公文生成 / AI 改写 / 文档校对 / 提示词）
- collab：实时多人同编（yjs + y-websocket）+ 协同办公平台（COS）对接
- knowledge：知识库管理 + 问答助手 + 文件库检索 + 字典/检索词 + 查重

去掉某模块后：对应路由不挂载（接口 404），且相关重依赖不被 import。
"""
from fastapi import APIRouter, Depends

from app.core.config import module_enabled
from app.core.deps import enforce_trial_quota

# ── core 模块（恒挂载，不参与裁剪） ─────────────────────────────
from app.api.v1.auth import router as auth_router
from app.api.v1.config import router as config_router
from app.api.v1.departments import router as departments_router
from app.api.v1.operations import router as operations_router
from app.api.v1.roles import router as roles_router
from app.api.v1.tenant import router as tenant_router
from app.api.v1.ai_chat import router as ai_chat_router
from app.api.v1.system_config import router as system_config_router

api_router = APIRouter(prefix="/api/v1")


def build_api_router() -> APIRouter:
    """按登记的启用模块组装 v1 路由（由应用工厂在装配时调用）。"""
    router = APIRouter(prefix="/api/v1")
    router.include_router(auth_router, prefix="/auth", tags=["auth"])


    # ── iam 模块：认证中心 OAuth 登录链路（authorize-url / exchange）；推送与菜单接口在 main.py 挂 /api/iam ──
    if module_enabled("iam"):
        from app.api.v1.iam import iam_auth_router

        router.include_router(iam_auth_router, prefix="/auth", tags=["auth"])

    router.include_router(config_router, prefix="/config", tags=["config"])
    router.include_router(operations_router, prefix="/operations", tags=["operations"])
    router.include_router(roles_router, prefix="/roles", tags=["roles"])
    router.include_router(tenant_router, prefix="/tenants", tags=["tenants"])
    router.include_router(departments_router, prefix="/departments", tags=["departments"])
    router.include_router(ai_chat_router, prefix="/ai", tags=["ai"])
    # 系统配置键值（AI 配置页等 core 页面使用，不随 knowledge 裁剪）
    router.include_router(system_config_router, prefix="/system-config", tags=["system-config"])
    # ── openapi 模块：开放 API 调用方管理（内部权限）+ 外部文档接入（X-Aiga-Key/签名鉴权，见 app/core/openapi_auth.py）──
    if module_enabled("openapi"):
        from app.api.v1.open_api import router as open_api_router

        router.include_router(open_api_router, prefix="/open", tags=["open-api"])

    # ── editor 模块 ─────────────────────────────────────────────────
    if module_enabled("editor"):
        from app.api.v1.documents import router as documents_router
        from app.api.v1.templates import router as templates_router
        from app.api.v1.compare import router as compare_router
        from app.api.v1.versions import router as versions_router
        from app.api.v1.comments import router as comments_router
        from app.api.v1.reviews import router as reviews_router
        from app.api.v1.format_templates import router as format_templates_router

        router.include_router(documents_router, prefix="/documents", tags=["documents"])
        router.include_router(versions_router, prefix="/documents", tags=["versions"])
        router.include_router(templates_router, prefix="/templates", tags=["templates"])
        router.include_router(compare_router, prefix="/compare", tags=["compare"])
        router.include_router(comments_router, prefix="/documents", tags=["comments"])
        router.include_router(format_templates_router, prefix="/format-templates", tags=["format-templates"])
        # reviews 路由不带前缀（内部路径写全：/documents/{id}/review-requests 与 /reviews/my-pending）
        router.include_router(reviews_router, tags=["reviews"])

    # ── docassist 模块：文档中台对接（fileToken 取件建稿 + 定稿回传，契约见《跳转公文助手方案 v3.1》）──
    if module_enabled("docassist"):
        from app.api.v1.docassist import router as docassist_router

        router.include_router(docassist_router, prefix="/docassist", tags=["docassist"])

    # ── ai 模块（AI 驱动的编辑增强：生成/改写/校对/提示词） ──────────
    if module_enabled("ai"):
        from app.api.v1.generation import router as generation_router
        from app.api.v1.proofread import router as proofread_router
        from app.api.v1.ai_rewrite import router as ai_rewrite_router
        from app.api.v1.prompt_templates import router as prompt_templates_router

        # AI 生成/校对/改写挂体验配额（trial 角色每账号 10 次；其他角色直通）
        trial_ai_quota = Depends(enforce_trial_quota("ai"))
        router.include_router(generation_router, prefix="/generation", tags=["generation"], dependencies=[trial_ai_quota])
        router.include_router(proofread_router, prefix="/proofread", tags=["proofread"], dependencies=[trial_ai_quota])
        router.include_router(ai_rewrite_router, prefix="/ai", tags=["ai"], dependencies=[trial_ai_quota])
        router.include_router(prompt_templates_router, prefix="/prompt-templates", tags=["prompt-templates"])

    # ── collab 模块 ─────────────────────────────────────────────────
    if module_enabled("collab"):
        from app.api.v1.collab import router as collab_router
        from app.api.v1.collab_block_permissions import router as collab_block_permissions_router
        from app.api.v1.collab_yjs_internal import router as collab_yjs_internal_router

        router.include_router(collab_router, prefix="/collab", tags=["collab"])
        router.include_router(collab_block_permissions_router)
        router.include_router(collab_yjs_internal_router)

    # ── knowledge 模块 ──────────────────────────────────────────────
    if module_enabled("knowledge"):
        from app.api.v1.articles import router as articles_router
        from app.api.v1.knowledge import router as knowledge_router
        from app.api.v1.search import router as search_router
        from app.api.v1.search_terms import router as search_terms_router
        from app.api.v1.wordlist import router as wordlist_router
        from app.api.v1.plagiarism import router as plagiarism_router
        from app.api.v1.read_history import router as read_history_router
        from app.api.v1.classifications import router as classifications_router
        from app.api.v1.chat import router as chat_router

        router.include_router(articles_router, prefix="/articles", tags=["articles"])
        router.include_router(knowledge_router, prefix="/knowledge", tags=["knowledge"])
        router.include_router(search_router, prefix="/search", tags=["search"])
        router.include_router(search_terms_router, prefix="/search", tags=["search"])
        router.include_router(wordlist_router, prefix="/search", tags=["search"])
        router.include_router(plagiarism_router, prefix="/plagiarism", tags=["plagiarism"])
        router.include_router(read_history_router, prefix="/read-history", tags=["read-history"])
        router.include_router(classifications_router, prefix="/classifications", tags=["classifications"])
        # chat 路由是会话/消息 CRUD（浏览、改名、删改、持久化），不消耗 AI——
        # 曾在此挂 router 级 ai 配额，翻页/发消息持久化都偷偷计数，正常试用几下即「额度用完」。
        # 真正的 AI 调用配额挂在各自端点：/ai/chat/stream 与 /chat/sessions/{id}/generate-title。
        router.include_router(chat_router, prefix="/chat", tags=["chat"])

    return router


# 应用工厂装配点：默认按 settings.ENABLED_MODULES 组装（兼容既有入口）
api_router = build_api_router()
