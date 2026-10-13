from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.deps import require_permission
from app.core.permissions import AI_CONFIG
from app.core.database import async_session
from app.models.system_config import SystemConfig
from app.models.user import User
from app.schemas.system_config import KBConfigResponse, KBConfigUpdateRequest
from app.services.kb_config import get_kb_config, _KB_CONFIG_DEFAULTS

router = APIRouter()


@router.get("/kb", response_model=KBConfigResponse)
async def get_kb_config_api(
    current_user: User = Depends(require_permission(AI_CONFIG)),
):
    """获取知识库运行参数配置"""
    cfg = await get_kb_config()
    return KBConfigResponse(
        classify_concurrency=cfg["kb_classify_concurrency"],
        metadata_concurrency=cfg["kb_metadata_concurrency"],
        sync_concurrency=cfg["kb_sync_concurrency"],
        chat_similarity_threshold=cfg["kb_chat_similarity_threshold"],
        chat_relative_cutoff=cfg["kb_chat_relative_cutoff"],
        search_similarity_threshold=cfg["kb_search_similarity_threshold"],
        auto_sync_enabled=cfg["kb_auto_sync_enabled"],
        chat_context_expand=cfg["kb_chat_context_expand"],
        chat_context_max_chars=cfg["kb_chat_context_max_chars"],
        hybrid_search_enabled=cfg["kb_hybrid_search_enabled"],
        keyword_top_n=cfg["kb_keyword_top_n"],
        rrf_k=cfg["kb_rrf_k"],
        rrf_semantic_weight=cfg["kb_rrf_semantic_weight"],
        rrf_keyword_weight=cfg["kb_rrf_keyword_weight"],
        freshness_enabled=cfg["kb_freshness_enabled"],
        freshness_weight=cfg["kb_freshness_weight"],
        freshness_half_life_days=cfg["kb_freshness_half_life_days"],
    )


@router.put("/kb", response_model=KBConfigResponse)
async def update_kb_config_api(
    body: KBConfigUpdateRequest,
    current_user: User = Depends(require_permission(AI_CONFIG)),
):
    """更新知识库运行参数配置，修改后立即生效"""
    # key → body 字段名映射
    field_map: dict[str, str] = {
        "kb_classify_concurrency": "classify_concurrency",
        "kb_metadata_concurrency": "metadata_concurrency",
        "kb_sync_concurrency": "sync_concurrency",
        "kb_chat_similarity_threshold": "chat_similarity_threshold",
        "kb_chat_relative_cutoff": "chat_relative_cutoff",
        "kb_search_similarity_threshold": "search_similarity_threshold",
        "kb_auto_sync_enabled": "auto_sync_enabled",
        "kb_chat_context_expand": "chat_context_expand",
        "kb_chat_context_max_chars": "chat_context_max_chars",
        "kb_hybrid_search_enabled": "hybrid_search_enabled",
        "kb_keyword_top_n": "keyword_top_n",
        "kb_rrf_k": "rrf_k",
        "kb_rrf_semantic_weight": "rrf_semantic_weight",
        "kb_rrf_keyword_weight": "rrf_keyword_weight",
        "kb_freshness_enabled": "freshness_enabled",
        "kb_freshness_weight": "freshness_weight",
        "kb_freshness_half_life_days": "freshness_half_life_days",
    }

    async with async_session() as session:
        for db_key, field_name in field_map.items():
            new_value = getattr(body, field_name, None)
            if new_value is None:
                continue

            # 类型校验和范围约束
            if "concurrency" in db_key:
                int_val = int(new_value)
                if int_val < 1:
                    int_val = 1
                if int_val > 20:
                    int_val = 20
                str_value = str(int_val)
            elif "threshold" in db_key:
                float_val = float(new_value)
                if float_val < 0:
                    float_val = 0
                if float_val > 2:
                    float_val = 2
                str_value = str(float_val)
            elif db_key == "kb_chat_context_expand":
                # 相邻块扩展数：0 关闭，上限 5 防止上下文窗口失控
                int_val = int(new_value)
                if int_val < 0:
                    int_val = 0
                if int_val > 5:
                    int_val = 5
                str_value = str(int_val)
            elif db_key == "kb_chat_context_max_chars":
                # 单篇上下文字符预算：下限 500 保证扩展有意义，上限 50000 防撑爆模型输入
                int_val = int(new_value)
                if int_val < 500:
                    int_val = 500
                if int_val > 50000:
                    int_val = 50000
                str_value = str(int_val)
            elif db_key == "kb_keyword_top_n":
                # 关键词路召回条数：下限 5 保证有候选，上限 100 防捞取过多
                int_val = int(new_value)
                if int_val < 5:
                    int_val = 5
                if int_val > 100:
                    int_val = 100
                str_value = str(int_val)
            elif db_key == "kb_rrf_k":
                # RRF 融合常数：下限 1，上限 1000（业界默认 60，过大过小都会弱化名次区分度）
                int_val = int(new_value)
                if int_val < 1:
                    int_val = 1
                if int_val > 1000:
                    int_val = 1000
                str_value = str(int_val)
            elif db_key in ("kb_rrf_semantic_weight", "kb_rrf_keyword_weight"):
                # RRF 融合权重：下限 0（该路不再贡献融合分），上限 10（极端偏置足够）
                float_val = float(new_value)
                if float_val < 0:
                    float_val = 0.0
                if float_val > 10:
                    float_val = 10.0
                str_value = str(float_val)
            elif db_key == "kb_freshness_weight":
                # 时间新鲜度加分上限：下限 0（等效关闭加权），上限 0.2（RRF 分量级约
                # 0.03，超过 0.2 时间因素会压过融合名次本身，违背「只打破平局」定位）
                float_val = float(new_value)
                if float_val < 0:
                    float_val = 0.0
                if float_val > 0.2:
                    float_val = 0.2
                str_value = str(float_val)
            elif db_key == "kb_freshness_half_life_days":
                # 半衰期：下限 1 天防除零，上限 3650 天（10 年）防配置成永不过期
                int_val = int(new_value)
                if int_val < 1:
                    int_val = 1
                if int_val > 3650:
                    int_val = 3650
                str_value = str(int_val)
            else:
                # bool 必须转成小写字符串，与 get_kb_config 的 bool 解析对齐
                if isinstance(new_value, bool):
                    str_value = "true" if new_value else "false"
                else:
                    str_value = str(new_value)

            # upsert：存在则更新，不存在则插入
            from sqlalchemy import select
            result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == db_key)
            )
            existing = result.scalar_one_or_none()
            if existing:
                existing.value = str_value
            else:
                _, _, desc = _KB_CONFIG_DEFAULTS[db_key]
                session.add(SystemConfig(key=db_key, value=str_value, description=desc))

        await session.commit()

    # 返回更新后的完整配置
    return await get_kb_config_api(current_user=current_user)
