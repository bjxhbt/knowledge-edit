import os

from pydantic_settings import BaseSettings

_env = os.getenv("ENVIRONMENT", "development")

# 合法环境名（启动预检校验用，见 app/core/preflight.py）
VALID_ENVIRONMENTS = {"development", "development2", "test", "production", "production2", "xhbt1", "community"}

# 可裁剪业务模块（core 恒启用，不在清单内）。编辑内核/AI 底座/docx/向量化切片等共享能力归 core。
# 商业化按需售卖时，用 ENABLED_MODULES 环境变量（逗号分隔）裁剪：editor / ai / collab / knowledge。
MODULE_IDS = {"editor", "ai", "collab", "knowledge"}


class Settings(BaseSettings):
    APP_NAME: str = "信恒知枢"
    DEBUG: bool = False

    # 启用的业务模块，逗号分隔，默认全量。
    # 常用组合：去知识库 editor,ai,collab；去协同 editor,ai,knowledge；纯编辑器 editor,ai；
    # 纯知识库 knowledge；编辑器+协同（无AI） editor,collab；
    # 社区版（开源导出） editor,ai —— 见 scripts/export_community.py 与《开源与商业化实施方案》
    ENABLED_MODULES: str = "editor,ai,collab,knowledge,openapi,iam,sso,cos,docassist"

    # ── 体验版（在线演示站）：注册制 + 配额 + 体验角色，仅演示部署开启 ──
    TRIAL_MODE: bool = False
    # 注册通道独立开关（2026-11-19）：体验版切认证中心登录后关闭自助注册，
    # 但保留配额/验证码/置灰锁（仍由 TRIAL_MODE 驱动）——注册是唯一被解耦的能力
    TRIAL_REGISTER_ENABLED: bool = True
    TRIAL_QUOTA_AI: int = 10        # AI 调用（生成/改写/校对/问答合计）每账号
    TRIAL_QUOTA_DOC: int = 5        # 文档创建每账号
    TRIAL_QUOTA_SHEET: int = 5      # 表格创建每账号
    TRIAL_MAX_USERS: int = 500      # 体验账号总量上限（防滥用兜底）
    # 同一 IP（公网出口）每日注册**成功**次数上限——失败不落注册日志不占额度。
    # 默认取 10：办公/家庭 NAT 下多人共享一个出口 IP，3 次不够正常多人注册；
    # 防批量注册的主闸是图形验证码，此处只兜底单机脚本化薅号，可按部署调紧。
    TRIAL_REGISTER_PER_IP_DAILY: int = 10

    DATABASE_URL: str = "postgresql+asyncpg://aiga:aiga_dev@localhost:5432/ai_gov_assistant"

    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8000

    UPLOAD_DIR: str = "./uploads"

    # 知识库附件/图片的本地存储根目录（正文 HTML 中附件 URL 前缀指向此目录）
    FILE_BASE_DIR: str = "D:/kht-files"

    # 知识库新建内容上传文件的存储子目录（位于 FILE_BASE_DIR 下，
    # 随附件目录卷映射到宿主机，访问 URL 为 {ASSET 前缀}/knowledge-upload/{stored_name}）
    KB_UPLOAD_SUBDIR: str = "knowledge-upload"

    # 上传文件 URL 前缀：子路径统一部署时与站点前缀一致（默认值即内部部署的子路径），
    # 使 docx 导入图片在正文 HTML 里存为 {前缀}/uploads/...，与 nginx 的对应反代一致。
    # 本地开发（前端 VITE_BASE=/）在 backend/.env.development 置空。
    ASSET_URL_PREFIX: str = "/kht"

    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"

    # y-websocket 通过内网调用该接口校验已有协同票据是否仍有权限。
    # 生产环境必须配置，避免权限撤销只能等待短期 JWT 自然过期。
    COLLAB_INTERNAL_SECRET: str = ""
    COLLAB_INTERNAL_URL: str = "http://backend:48078/api/v1/collab/internal/validate-ticket"

    # 单点登录（SSO）配置 —— 主平台 OAuth2 授权码模式。
    # 源码不留任何真值默认：本地开发用 backend/.env.development 覆盖，生产由 docker/.env.production
    # 经 compose 注入进程环境（优先级最高）。启动预检（app/core/preflight.py）对 production 强制全套非空。
    SSO_AUTH_BASE: str = ""  # 认证前端（拼授权 URL）
    SSO_API_BASE: str = ""  # 认证后端（换 token / 拉用户信息）
    SSO_CLIENT_ID: str = ""
    SSO_CLIENT_SECRET: str = ""
    # 主平台 SM2 公钥（hex，X.509 SPKI 或裸公钥均可）。部门/用户接口要求参数 SM2 加密
    SSO_SM2_PUBLIC_KEY: str = ""

    # 新2（协同办公 / COS）集成 —— 伪单点：新2菜单带 token+source 访问，
    # 我方拿这两个参数调 COS 的 integrate-verify/confirm 验证拿用户信息。development2 / production2 启用。
    # 部署由 docker/.env.{development2,production2} 经 compose 注入（唯一来源，backend 不保留本地副本）；
    COS_API_BASE: str = ""

    # 认证中心环境（OAuth2 授权码模式）—— 变量名对齐《认证中心对接文档》0.0 节。
    # AUTH_CENTER_BASE：认证中心基址（/oauth2/authorize、/oauth2/token、/oauth2/userinfo 三端点）
    # OAUTH2_REDIRECT_URI：登记在认证中心的回调页地址（authorize 与 token 两处必须完全一致，以后端配置为唯一来源）
    # 认证中心推送/菜单抓取接口（/api/iam/sync、/api/iam/menus）与登录影子用户同步见 app/api/v1/iam.py
    AUTH_CENTER_BASE: str = ""
    # 服务间调用基址（token 换取 / userinfo 拉取）：认证中心与 backend 同处共享 docker 网络
    # network-shared 时配 http://auth-center:8080（容器名直连，不走公网）；
    # 留空回落 AUTH_CENTER_BASE（authorize 浏览器跳转恒用 AUTH_CENTER_BASE）。
    AUTH_CENTER_INTERNAL_BASE: str = ""
    OAUTH2_CLIENT_ID: str = ""
    OAUTH2_CLIENT_SECRET: str = ""
    OAUTH2_REDIRECT_URI: str = ""

    # 文档转 Markdown 公共服务：默认空=未配置快速失败（fd008eb，给出准确原因），
    # 需要的部署在 env 显式配置；不写死内网地址（会随开源导出泄露）
    CONVERTER_BASE_URL: str = ""
    CONVERTER_API_KEY: str = ""
    CONVERTER_TIMEOUT: int = 120

    # 公开统计接口共享密钥（/operations/public-stats?key= 校验用，双方约定）
    STATS_SHARED_KEY: str = ""

    # ── 分块尺寸参数（RAGFlow 分块能力移植，见 tmp/doc-Q3/20260831 技术方案 3.0 节）──
    # 所有策略统一引用这三个值，不散落在各策略文件里；调整只需改环境变量，不动代码
    CHUNK_TARGET_CHARS: int = 800   # 目标块大小（软上限），对齐 RAGFlow 默认 512 token（中文约 700~800 字）
    CHUNK_MAX_CHARS: int = 1200     # 硬上限：任何路径产出块超此值必须再切（qa/one 例外：按语义不切尺寸）
    CHUNK_OVERLAP_CHARS: int = 80   # 句子兜底切分时相邻块重叠，约为目标的 10%

    # 开放 API edit_url 的全局对外前端基址，如 https://docs.example.com。
    # 优先级：调用方登记的 public_base → 本全局值；两者皆空时 intake / edit-url
    # 直接报错（绝不按请求方 Host 推导——经代理接入的调用方会拼出打不开的链接）。
    OPEN_API_PUBLIC_BASE: str = ""
    # 嵌入页访问令牌有效期（小时）。对方系统把 edit_url 固化进自己页面，
    # 过短会导致嵌入失效；嵌入页每次打开都会滚动换发新令牌。
    OPEN_API_EMBED_TOKEN_TTL_HOURS: int = 168

    # 文档中台对接（fileToken 取件建稿 + 定稿回传）——中台侧地址与服务凭证。
    # 任一为空时文档中台功能不可用（落地页/定稿给出明确提示）；API-Key 支持轮换（先发新再废旧）
    DOCASSIST_BASE_URL: str = ""
    DOCASSIST_API_KEY: str = ""
    # 轮换过渡期第二把钥匙（先发新、再废旧），切换零中断
    DOCASSIST_API_KEY_NEXT: str = ""
    # 取件（JSON 内含 fileBase64 ≈ 文件×1.33）与回传的超时秒数
    DOCASSIST_TIMEOUT: int = 120

    model_config = {
        "env_file": [".env", f".env.{_env}"],
        "env_file_encoding": "utf-8",
    }


settings = Settings()


def module_enabled(name: str) -> bool:
    """判断业务模块是否启用（兼容转发）——权威实现在 app/core/modules.py。"""
    from app.core.modules import module_enabled as _impl

    return _impl(name)


# ChromaDB 集合名（统一入口）
KB_COLLECTION = "knowledge_base"
GOV_DOCUMENTS_COLLECTION = "gov_documents"
