"""启动期数据 seed（F3-B2 Phase A）：自 main.py lifespan 原样迁移。

执行序与迁移逻辑保持不变（Chroma 回填 → admin 预置 → dev 演示用户 →
知识库同步任务 → AI 服务商/提示词/词典/版式模板/kb_config 播种）；
返回知识库同步后台任务的句柄，由 lifespan 在关停时取消。
"""

import asyncio
import os

from sqlalchemy import select, text

from app.core.database import async_session
from app.core.modules import module_enabled
from app.core.security import hash_password
from app.models.user import User


async def run_data_seeds(_seed_classification_dict) -> asyncio.Task | None:
    # Seed default admin user
                
    # 回填存量 gov_documents chunks 的 tenant_id metadata（一次性，system_config 标记；Chroma 不可用则跳过下次重试）
    # 仅知识库模块启用时执行（Chroma 向量库属知识库基础设施）
    if module_enabled("knowledge"):
        try:
            async with async_session() as _bf_session:
                from app.models.system_config import SystemConfig
                from app.models.uploaded_doc import UploadedDoc

                _bf_marker = (
                    await _bf_session.execute(
                        select(SystemConfig).where(SystemConfig.key == "chroma_tenant_backfilled")
                    )
                ).scalar_one_or_none()
                if not _bf_marker:
                    _docs = (await _bf_session.execute(select(UploadedDoc.id, UploadedDoc.tenant_id))).all()
                    if _docs:
                        from app.services.chroma_service import backfill_tenant_metadata

                        _n = backfill_tenant_metadata([(str(d.id), str(d.tenant_id)) for d in _docs])
                        print(f"[migrate] backfilled tenant_id metadata for {_n} gov_documents chunks")
                    _bf_session.add(
                        SystemConfig(key="chroma_tenant_backfilled", value="true", description="Chroma tenant_id 回填完成标记")
                    )
                    await _bf_session.commit()
        except Exception as _bf_err:
            print(f"[migrate] Chroma tenant backfill skipped (will retry next startup): {_bf_err}")

    # 社区版不预置 admin（源码公开则默认密码形同虚设），统一走 scripts/create_admin.py；
    # 内部部署保留预置以便首启即用（must_change_password 强制首登改密）
    if os.getenv("ENVIRONMENT") != "community":
        # 社区版不预置 admin（源码公开则默认密码形同虚设），统一走 scripts/create_admin.py；
        # 内部部署保留预置以便首启即用（must_change_password 强制首登改密）
        async with async_session() as session:
            result = await session.execute(
                select(User).where(User.username == "admin")
            )
            if not result.scalar_one_or_none():
                from app.core.permissions import SUPER_ADMIN_CODE
                from app.models.role import Role

                sa_result = await session.execute(
                    select(Role.id).where(Role.code == SUPER_ADMIN_CODE)
                )
                super_admin_id = sa_result.scalar_one_or_none()
                # 默认租户（迁移已 seed，每启动校正恰 1 条）—— admin 归属默认租户
                from app.models.tenant import Tenant

                default_tenant_id = (
                    await session.execute(select(Tenant.id).where(Tenant.is_default.is_(True)))
                ).scalar_one()
                admin = User(
                    username="admin",
                    password_hash=hash_password("Bj2008@@##"),
                    display_name="系统管理员",
                    role="admin",
                    role_id=super_admin_id,  # 显式绑超管，避免首启 role_id=NULL 锁死
                    tenant_id=default_tenant_id,
                    must_change_password=True,  # 首启 admin 口令已半公开，首登强制改密
                )
                session.add(admin)
                await session.commit()

    # ── dev/test 演示数据：三租户绑定不同主题 + 三演示用户（production/production2/community 不执行） ──
    if os.getenv("ENVIRONMENT", "development") not in ("production", "production2", "community"):
        async with async_session() as session:
            from sqlalchemy import update

            from app.models.tenant import Tenant
            from app.core.permissions import USER_ROLE_CODE
            from app.models.role import Role

            # 1) 三租户绑定不同主题（仅 theme_id 为空时设，幂等；超管可后续改）
            for code, theme in (("default", "default"), ("kjb", "red"), ("xtjs", "dark")):
                await session.execute(
                    update(Tenant).where(Tenant.code == code, Tenant.theme_id.is_(None)).values(theme_id=theme)
                )
            # 2) 三演示用户（各属一租户，普通角色，密码 demo123456），不存在才建
            user_role_id = (
                await session.execute(select(Role.id).where(Role.code == USER_ROLE_CODE))
            ).scalar_one()
            tenant_ids = {r.code: r.id for r in (await session.execute(select(Tenant))).scalars()}
            for uname, tcode in (("demo_blue", "default"), ("demo_red", "kjb"), ("demo_dark", "xtjs")):
                if not (await session.execute(select(User).where(User.username == uname))).scalar_one_or_none():
                    session.add(
                        User(
                            username=uname,
                            password_hash=hash_password("demo123456"),
                            display_name=f"演示·{uname}",
                            role="user",
                            role_id=user_role_id,
                            tenant_id=tenant_ids[tcode],
                        )
                    )
            await session.commit()

    import asyncio

    # 知识库同步后台任务：仅知识库模块启用时启动（依赖 Chroma/embedding）
    sync_task = None
    if module_enabled("knowledge"):
        from app.services.sync_service import run_sync_loop

        sync_task = asyncio.ensure_future(run_sync_loop())

    async with async_session() as session:
        # Default AI 对话服务商：AI 底座（生成/校对/改写/问答），core 恒 seed
        from app.models.ai_provider import AIProvider
        result = await session.execute(select(AIProvider).limit(1))
        if not result.scalar_one_or_none():
            provider = AIProvider(
                name="Default Ollama",
                api_base="http://127.0.0.1:11434/v1",
                api_key="",
                default_model="qwen3.5:9b",
                is_active=True,
            )
            session.add(provider)
            await session.commit()

        # 向量服务商：知识库基础设施（语义检索/查重/索引），仅知识库模块 seed
        if module_enabled("knowledge"):
            from app.models.embedding_config import EmbeddingProvider
            result = await session.execute(select(EmbeddingProvider).limit(1))
            if not result.scalar_one_or_none():
                emb = EmbeddingProvider(
                    name="Default Ollama",
                    api_base="http://127.0.0.1:11434/v1",
                    api_key="",
                    model="bge-m3:latest",
                    is_active=True,
                )
                session.add(emb)
                await session.commit()

        # 纠错服务：AI 模块（文档校对），仅 ai 模块 seed
        if module_enabled("ai"):
            from app.models.correction_provider import CorrectionProvider
            result = await session.execute(select(CorrectionProvider).limit(1))
            if not result.scalar_one_or_none():
                correction = CorrectionProvider(
                    name="纠错服务",
                    api_base="http://corrector:8000",
                    timeout=30,
                    is_active=True,
                )
                session.add(correction)
                await session.commit()

        # 精排服务：知识库模块（检索精排），仅 knowledge 模块 seed。
        # 地址按环境取值：dev 后端跑宿主机（compose 仅绑 127.0.0.1:9997）；test/prod 后端在容器内走服务名。
        # 激活后服务未就绪不影响检索：safe_rerank 失败自动降级为原顺序。
        if module_enabled("knowledge"):
            from app.models.rerank_config import RerankProvider
            result = await session.execute(select(RerankProvider).limit(1))
            if not result.scalar_one_or_none():
                _rerank_api_base = (
                    "http://xinference:9997/v1"
                    if os.getenv("ENVIRONMENT", "development") not in ("development", "development2")
                    else "http://127.0.0.1:9997/v1"
                )
                rerank = RerankProvider(
                    name="精排服务",
                    api_base=_rerank_api_base,
                    api_key="",
                    model="bge-reranker-v2-m3",
                    timeout=10,
                    candidate_n=40,
                    top_k=5,
                    is_active=True,
                )
                session.add(rerank)
                await session.commit()

        # 提示词模板：AI 模块（生成/校对/改写用），仅 ai 模块 seed
        if module_enabled("ai"):
            from app.services.prompt_service import seed_prompt_templates
            await seed_prompt_templates()

        # 分类字典：知识库内容管理，仅知识库模块 seed
        if module_enabled("knowledge"):
            await _seed_classification_dict(session)

    # Seed format templates (排版模板)：编辑器能力
    if module_enabled("editor"):
        from app.api.v1.format_templates import seed_format_templates
        await seed_format_templates()

    # Seed 知识库运行参数配置 + ALTER TABLE 补充 description 列：知识库模块
    if module_enabled("knowledge"):
        try:
            async with async_session() as session:
                await session.execute(
                    text("ALTER TABLE system_config ADD COLUMN IF NOT EXISTS description VARCHAR(200) NOT NULL DEFAULT ''")
                )
                await session.commit()
        except Exception:
            pass
        from app.services.kb_config import seed_kb_config
        await seed_kb_config()
        # 检索词典播种：内置词表 + 遗留 txt 文件词条灌入 kb_wordlist（幂等，
        # system_config 落播种标志），此后 DB 是词表唯一权威源
        from app.services.retrieval.wordlist_cache import seed_builtin_wordlist
        await seed_builtin_wordlist()


    return sync_task

