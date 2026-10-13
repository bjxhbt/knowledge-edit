from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.core.database import async_session
from app.models.system_config import SystemConfig

logger = logging.getLogger(__name__)

# 知识库配置的 key → (默认值, 类型, 说明)
_KB_CONFIG_DEFAULTS: dict[str, tuple[str, type, str]] = {
    "kb_classify_concurrency": ("5", int, "AI 分析分类并发数"),
    "kb_metadata_concurrency": ("3", int, "AI 生成元数据并发数"),
    "kb_sync_concurrency": ("5", int, "ChromaDB 同步并发数"),
    "kb_chat_similarity_threshold": ("0.35", float, "AI 问答相关度阈值（余弦距离）"),
    "kb_chat_relative_cutoff": ("3.0", float, "AI 问答相对截断倍率"),
    "kb_search_similarity_threshold": ("0.4", float, "语义检索相关度阈值（余弦距离）"),
    "kb_chat_context_expand": ("1", int, "AI 问答上下文相邻块扩展数（0 关闭，每侧最多扩展块数）"),
    "kb_chat_context_max_chars": ("3000", int, "AI 问答单篇文章上下文字符预算"),
    "kb_auto_sync_enabled": ("false", bool, "是否开启自动同步"),
    # ── 混合检索（语义 + 关键词两路召回 + RRF 融合）──
    "kb_hybrid_search_enabled": ("true", bool, "是否开启混合检索（关闭回退纯向量）"),
    "kb_keyword_top_n": ("30", int, "关键词路召回条数（进入融合的候选量）"),
    "kb_rrf_k": ("60", int, "RRF 融合常数（业界默认 60，一般不动）"),
    "kb_rrf_semantic_weight": ("1.0", float, "RRF 融合语义路权重（与关键词路相对，越大越偏向语义召回）"),
    "kb_rrf_keyword_weight": ("1.0", float, "RRF 融合关键词路权重（文号/标题字面查询多可适当调高）"),
    # ── 时间新鲜度加权（RRF 融合后叠加，越新越靠前）──
    "kb_freshness_enabled": ("false", bool, "是否开启时间新鲜度加权（融合分上按发布日期叠加加分）"),
    "kb_freshness_weight": ("0.02", float, "时间新鲜度加分上限（今天发布的文章最多加的分，量级只够打破平局）"),
    "kb_freshness_half_life_days": ("365", int, "时间新鲜度半衰期天数（文章年龄每过一个半衰期加分衰减一半）"),
}


def _cast_config_value(raw: str, typ: type) -> Any:
    """将数据库中的字符串值转换为强类型值。

    bool 类型需要特殊处理：bool("false") 在 Python 中为 True（非空字符串皆真），
    因此必须显式判断字符串内容；其他类型直接调用 typ(raw)。
    """
    if typ is bool:
        return str(raw).strip().lower() in ("true", "1", "yes", "on")
    return typ(raw)


async def get_kb_config() -> dict[str, Any]:
    """从数据库读取知识库配置，返回强类型 dict。无记录时用默认值。"""
    result: dict[str, Any] = {}
    # 先填充默认值
    for key, (default_val, typ, _) in _KB_CONFIG_DEFAULTS.items():
        result[key] = _cast_config_value(default_val, typ)

    try:
        async with async_session() as session:
            rows = await session.execute(
                select(SystemConfig).where(
                    SystemConfig.key.in_(_KB_CONFIG_DEFAULTS.keys())
                )
            )
            for row in rows.scalars():
                key = row.key
                if key in _KB_CONFIG_DEFAULTS:
                    _, typ, _ = _KB_CONFIG_DEFAULTS[key]
                    try:
                        result[key] = _cast_config_value(row.value, typ)
                    except (ValueError, TypeError):
                        pass  # 转换失败时保留默认值
    except Exception as e:
        logger.warning("读取知识库配置失败，使用默认值: %s", e)

    return result


async def seed_kb_config() -> None:
    """启动时检查并插入缺失的知识库配置默认记录。"""
    try:
        async with async_session() as session:
            existing = await session.execute(
                select(SystemConfig.key).where(
                    SystemConfig.key.in_(_KB_CONFIG_DEFAULTS.keys())
                )
            )
            existing_keys = {row[0] for row in existing.all()}

            for key, (default_val, _, desc) in _KB_CONFIG_DEFAULTS.items():
                if key not in existing_keys:
                    cfg = SystemConfig(key=key, value=default_val, description=desc)
                    session.add(cfg)
                    logger.info("Seed system_config: %s = %s", key, default_val)

            await session.commit()
    except Exception as e:
        logger.warning("Seed 知识库配置失败: %s", e)
