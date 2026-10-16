from __future__ import annotations

from app.core.config import module_enabled, settings

# 系统角色 code（迁移 seed 与鉴权判定共用）
SUPER_ADMIN_CODE = "super_admin"
USER_ROLE_CODE = "user"
TENANT_ADMIN_CODE = "tenant_admin"  # 租户管理员：固定系统角色，仅可管理本租户普通用户
TRIAL_ROLE_CODE = "trial"  # 体验版在线演示账号（TRIAL_MODE 下 seed，仅使用类权限 + 配额限制）

# 认证中心 IAM 角色定义见文件末尾 IAM_ROLES（依赖下方权限点常量）

# ── 管理类权限点 ──────────────────────────────────────────────
SYSTEM_MANAGE = "system:manage"
USER_MANAGE = "user:manage"
ROLE_MANAGE = "role:manage"
AI_CONFIG = "ai:config"
LOG_VIEW = "log:view"
PROMPT_MANAGE = "prompt:manage"
SEARCH_TERM_MANAGE = "search_term:manage"
KB_MANAGE = "kb:manage"
CLASSIFICATION_MANAGE = "classification:manage"
FORMAT_TEMPLATE_MANAGE = "format_template:manage"
TENANT_MANAGE = "tenant:manage"
DEPT_MANAGE = "dept:manage"
OPENAPI_MANAGE = "openapi:manage"

# ── 使用类权限点（核心业务功能） ────────────────────────────
DOC_EDIT = "doc:edit"
COLLAB_USE = "collab:use"
GENERATION_USE = "generation:use"
KNOWLEDGE_USE = "knowledge:use"
SEARCH_USE = "search:use"
PROOFREAD_USE = "proofread:use"
COMPARE_USE = "compare:use"
PLAGIARISM_USE = "plagiarism:use"

ADMIN_PERMISSIONS = [
    SYSTEM_MANAGE,
    USER_MANAGE,
    ROLE_MANAGE,
    AI_CONFIG,
    LOG_VIEW,
    PROMPT_MANAGE,
    SEARCH_TERM_MANAGE,
    KB_MANAGE,
    CLASSIFICATION_MANAGE,
    FORMAT_TEMPLATE_MANAGE,
    TENANT_MANAGE,
    DEPT_MANAGE,
    OPENAPI_MANAGE,
]

USE_PERMISSIONS = [
    DOC_EDIT,
    COLLAB_USE,
    GENERATION_USE,
    KNOWLEDGE_USE,
    SEARCH_USE,
    PROOFREAD_USE,
    COMPARE_USE,
    PLAGIARISM_USE,
]

ALL_PERMISSIONS = ADMIN_PERMISSIONS + USE_PERMISSIONS

# 认证中心 IAM 角色：与认证中心 roleKey 一一对应（{clientKey}_{功能域}，clientKey=docassist）。
# 推送与登录都按 roleKey ↔ Role.code 匹配；用户被分配多个角色时取权限并集（见 iam.py 组合角色逻辑）。
# 「知识库管理」包含知识库域的使用类权限（能管必须能用）；docassist_user/admin 为便捷全量角色。
IAM_ROLES: dict[str, dict] = {
    "docassist_editor": {
        "name": f"{settings.APP_NAME}-基本编辑",
        "description": "编辑器撰写公文与文档比对",
        "perms": [DOC_EDIT, COMPARE_USE],
    },
    "docassist_ai": {
        "name": f"{settings.APP_NAME}-AI编辑",
        "description": "AI 公文生成与智能校对",
        "perms": [GENERATION_USE, PROOFREAD_USE],
    },
    "docassist_collab": {
        "name": f"{settings.APP_NAME}-协同编辑",
        "description": "多人协同编辑",
        "perms": [COLLAB_USE],
    },
    "docassist_knowledge": {
        "name": f"{settings.APP_NAME}-知识库",
        "description": "知识问答、文件库检索与查重",
        "perms": [KNOWLEDGE_USE, SEARCH_USE, PLAGIARISM_USE],
    },
    "docassist_kb_admin": {
        "name": f"{settings.APP_NAME}-知识库管理",
        "description": "知识库全域：使用 + 文章/字典/检索词管理",
        "perms": [KNOWLEDGE_USE, SEARCH_USE, PLAGIARISM_USE, KB_MANAGE, CLASSIFICATION_MANAGE, SEARCH_TERM_MANAGE],
    },
    "docassist_system": {
        "name": f"{settings.APP_NAME}-系统管理",
        "description": "系统设置、用户/角色/部门、AI 配置、日志、提示词与排版模板管理",
        "perms": [SYSTEM_MANAGE, USER_MANAGE, ROLE_MANAGE, DEPT_MANAGE, AI_CONFIG, LOG_VIEW, PROMPT_MANAGE, FORMAT_TEMPLATE_MANAGE, OPENAPI_MANAGE],
    },
    "docassist_tenant": {
        "name": f"{settings.APP_NAME}-租户管理",
        "description": "租户及其品牌/主题/AI 配置管理",
        "perms": [TENANT_MANAGE],
    },
    # 便捷角色：认证中心一次分配即全量（与上面细粒度角色可混用，取并集）
    "docassist_user": {
        "name": f"{settings.APP_NAME}-普通用户",
        "description": "全部使用类权限（便捷角色）",
        "perms": USE_PERMISSIONS,
    },
    "docassist_admin": {
        "name": f"{settings.APP_NAME}-管理员",
        "description": "全部权限（便捷角色）",
        "perms": ADMIN_PERMISSIONS + USE_PERMISSIONS,
    },
}

# 租户管理员权限：用户/部门管理 + 知识库管理与使用（能管必须能用，仅本租户范围，租户隔离由各接口实现）
TENANT_ADMIN_PERMISSIONS = [USER_MANAGE, DEPT_MANAGE, KB_MANAGE, KNOWLEDGE_USE, SEARCH_USE]

# 权限点元数据：供前端角色配置 UI 分组渲染。
# module 标注归属模块（core 恒显示），部署裁剪模块后对应权限点不再下发（见 enabled_permission_meta）。
PERMISSION_META = [
    # 功能使用
    {"code": DOC_EDIT, "name": "公文编辑", "description": "编辑器撰写公文", "group": "功能使用", "module": "editor"},
    {"code": COLLAB_USE, "name": "协同编辑", "description": "多人协同编辑文档", "group": "功能使用", "module": "collab"},
    {"code": GENERATION_USE, "name": "公文生成", "description": "AI 生成公文", "group": "功能使用", "module": "ai"},
    {"code": KNOWLEDGE_USE, "name": "问答助手", "description": "知识问答与 AI 对话", "group": "功能使用", "module": "knowledge"},
    {"code": SEARCH_USE, "name": "文件库检索", "description": "全文检索文件库", "group": "功能使用", "module": "knowledge"},
    {"code": PROOFREAD_USE, "name": "文档校对", "description": "公文校对", "group": "功能使用", "module": "ai"},
    {"code": COMPARE_USE, "name": "文档比对", "description": "文档版本比对", "group": "功能使用", "module": "editor"},
    {"code": PLAGIARISM_USE, "name": "查重检测", "description": "公文查重", "group": "功能使用", "module": "knowledge"},
    # 系统管理
    {"code": SYSTEM_MANAGE, "name": "系统设置", "description": "进入系统设置聚合页", "group": "系统管理", "module": "core"},
    {"code": USER_MANAGE, "name": "用户管理", "description": "管理用户账号、重置密码、启用/禁用", "group": "系统管理", "module": "core"},
    {"code": DEPT_MANAGE, "name": "部门管理", "description": "管理部门与成员归属（租户内）", "group": "系统管理", "module": "core"},
    {"code": ROLE_MANAGE, "name": "角色管理", "description": "管理角色与权限点配置", "group": "系统管理", "module": "core"},
    {"code": AI_CONFIG, "name": "AI 配置", "description": "管理 AI 服务商与模型参数", "group": "系统管理", "module": "core"},
    {"code": LOG_VIEW, "name": "日志管理", "description": "查看系统操作日志与统计", "group": "系统管理", "module": "core"},
    {"code": KB_MANAGE, "name": "知识库管理", "description": "管理知识库文章、导入与回收站", "group": "内容管理", "module": "knowledge"},
    {"code": CLASSIFICATION_MANAGE, "name": "知识库字典管理", "description": "管理知识库分类字典", "group": "内容管理", "module": "knowledge"},
    {"code": PROMPT_MANAGE, "name": "提示词管理", "description": "管理提示词模板", "group": "内容管理", "module": "ai"},
    {"code": SEARCH_TERM_MANAGE, "name": "检索词管理", "description": "管理热点检索词", "group": "内容管理", "module": "knowledge"},
    {"code": FORMAT_TEMPLATE_MANAGE, "name": "排版模板管理", "description": "管理公文排版模板", "group": "系统管理", "module": "editor"},
    {"code": TENANT_MANAGE, "name": "租户管理", "description": "管理租户及其品牌/主题/AI 配置（仅超管）", "group": "系统管理", "module": "core"},
    {"code": OPENAPI_MANAGE, "name": "开放接口管理", "description": "管理外部系统调用方与 API 密钥", "group": "系统管理", "module": "openapi"},
]


def enabled_permission_meta() -> list[dict]:
    """按当前启用模块过滤后的权限点元数据（core 恒含）。"""
    return [m for m in PERMISSION_META if m["module"] == "core" or module_enabled(m["module"])]


def enabled_permission_codes() -> list[str]:
    """当前部署可配置的权限点 code 集合（core + 已启用模块）。"""
    return [m["code"] for m in enabled_permission_meta()]
