"""混合检索编排：语义路 + 关键词路并发召回，RRF 倒数排名融合。

语义路由调用方以协程形式传入（各入口的过滤/超采口径不同，复用现有
Chroma 查询代码），关键词路统一走 bm25_store.keyword_search；两路
asyncio.gather 并发执行互不阻塞。

RRF（Reciprocal Rank Fusion）：两路打分单位不同（余弦相似度 vs BM25
风格分），不能直接比大小，故比名次——条目在某路结果中名次越靠前，
融合分越高；两路都靠前的（语义相关且字符精确命中）冲到最前。
公式 sum(1 / (k + rank))，k 为平滑常数（业界默认 60），无需调参。
"""

from __future__ import annotations

import asyncio
import math
from datetime import date


def rrf_fuse(
    ranked_lists: list[list[str]],
    k: int = 60,
    weights: list[float] | None = None,
) -> dict[str, float]:
    """RRF 融合：多路「按名次排序的 id 列表」→ {id: 融合分}。

    Args:
        ranked_lists: 每路一个列表，元素按相关度从高到低排列（id 粒度
            由调用方决定——文章级或块级，两侧保持一致即可）
        k: 平滑常数，业界默认 60
        weights: 每路的话语权系数，与 ranked_lists 按位置对应；
            None 或长度不足时该路按 1.0（两路等权，与旧版行为一致）。
            用于按场景偏向某路召回（如公文库文号查询多可调高关键词路）

    Returns:
        {id: 融合分}，分数越高综合排名越靠前；仅出现在一路的条目
        只累计该路贡献（自然降权，不会丢）
    """
    scores: dict[str, float] = {}
    for list_idx, ranked in enumerate(ranked_lists):
        weight = weights[list_idx] if weights and list_idx < len(weights) else 1.0
        for rank, item_id in enumerate(ranked, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + weight / (k + rank)
    return scores


def freshness_bonus(issue_date: date | None, today: date, weight: float, half_life_days: int) -> float:
    """时间新鲜度加分：exp 指数衰减，今天发布拿满 weight，越旧衰减越多。

    公式 weight × 0.5 ^ (年龄天数 / 半衰期)：
    - 年龄 0 天（今天发布）→ 加满 weight；
    - 年龄 = 半衰期（默认 365 天）→ 加 weight 的一半；
    - 年龄 = 2×半衰期 → 四分之一，以此类推。
    设计量级：weight 默认 0.02，仅够打破融合分接近的平局，不会把弱相关
    的新文章顶到强相关旧文章前面；无日期/参数非法时返回 0（不加权）。
    """
    if issue_date is None or weight <= 0 or half_life_days <= 0:
        return 0.0
    age_days = (today - issue_date).days
    # 未来日期（数据脏值）按 0 天处理：只拿满加分，不产生负年龄放大
    if age_days < 0:
        age_days = 0
    return weight * math.pow(0.5, age_days / half_life_days)


async def dual_recall(
    semantic_coro,
    query: str,
    *,
    allowed_vis_keys: list[str] | None,
    keyword_top_n: int,
    title_only: bool = False,
):
    """两路并发召回：语义路协程 + 关键词路查询，返回 (语义路结果, 关键词路结果)。

    Args:
        semantic_coro: 语义路协程（调用方现有 Chroma 查询，返回原始结构）
        query: 检索查询（已改写，两路共用同一份）
        allowed_vis_keys: 关键词路 vis_key 过滤；None 表示不过滤（超管），
            必须与语义路同源（visibility_allowed_keys 同一结果）
        keyword_top_n: 关键词路召回条数
        title_only: True 时关键词路仅标题块（对齐语义路 search_mode == 'title'）

    关键词路失败不阻断检索：keyword_search 内部捕获异常返回空列表，
    语义路结果照常返回（等效关闭关键词路）。
    """
    from app.services.retrieval.bm25_store import keyword_search

    semantic_task = asyncio.ensure_future(semantic_coro)
    keyword_task = asyncio.ensure_future(
        keyword_search(
            query,
            allowed_vis_keys,
            top_n=keyword_top_n,
            title_only=title_only,
        )
    )
    semantic_hits, keyword_hits = await asyncio.gather(semantic_task, keyword_task)
    return semantic_hits, keyword_hits
