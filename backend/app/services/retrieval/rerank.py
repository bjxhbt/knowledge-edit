"""Rerank 精排服务：调用 Xinference（OpenAI 兼容 /v1/rerank 协议）对候选重排。

三条降级保险（零风险上线的关键，任何一条触发都返回 None / 原顺序）：
1. 未配置/未激活 provider（cfg.rerank_enabled == False）→ 调用方跳过精排；
2. 调用失败/超时 → rerank_documents 抛异常，安全包装层记 warning 后
   返回 None（不中断检索主流程）；
3. 返回条数不足 → 调用方将未打分条目按原顺序补齐。
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)


# 精排输入单条截断长度（字符数）：bge-reranker 对前部文本最敏感，取标题+首块
# 的前 300 字足以判断文章级相关性。CPU 推理耗时随输入长度超线性增长
# （实测 300字×40条≈4s、558字×40条≈45s、1560字×40条≈115s），不截断必然打满
# 10s 超时导致精排永远不生效。
RERANK_DOC_MAX_CHARS = 300


async def rerank_documents(
    query: str,
    documents: list[str],
    *,
    api_base: str,
    api_key: str = "",
    model: str = "bge-reranker-v2-m3",
    timeout: int = 10,
) -> list[dict]:
    """调用精排服务，返回打分结果列表。

    Args:
        query: 检索查询（已改写）
        documents: 候选文本列表（顺序即原始排名顺序）
        api_base: 精排服务基址（已规范化，以 /v1 结尾）
        api_key: 鉴权密钥（内网自部署通常为空）
        model: 精排模型名
        timeout: 超时秒数

    Returns:
        [{"index": 原列表下标, "relevance_score": 相关性分}, ...]
        按相关性从高到低排列（服务端已排序）

    Raises:
        Exception: 网络/超时/HTTP 错误、响应结构异常——由调用方决定降级策略
    """
    url = f"{api_base.rstrip('/')}/rerank"
    headers = {"Content-Type": "application/json"}
    # 内网自部署无需鉴权，仅在填写了 key 时携带（兼容云 API 形态）
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model,
        "query": query,
        "documents": documents,
        # 按相关性降序返回全部候选，截断逻辑由调用方控制
        "top_n": len(documents),
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    results = data.get("results") or []
    parsed: list[dict] = []
    for item in results:
        idx = item.get("index")
        # 下标非法的条目直接丢弃，不让单条脏数据炸掉整次精排
        if isinstance(idx, int) and 0 <= idx < len(documents):
            parsed.append({"index": idx, "relevance_score": float(item.get("relevance_score") or 0.0)})
    # 客户端兜底排序：协议约定服务端按相关性降序返回，但不依赖这一假设
    parsed.sort(key=lambda s: s["relevance_score"], reverse=True)
    return parsed


async def safe_rerank(
    query: str,
    documents: list[str],
    *,
    cfg,
) -> list[dict] | None:
    """带降级保险的精排入口：失败/超时记 warning 并返回 None（调用方保持原顺序）。

    Args:
        query: 检索查询
        documents: 候选文本列表
        cfg: AIConfig（读取 rerank_* 字段；rerank_enabled=False 时直接返回 None）

    Returns:
        打分列表（按相关性降序）；未配置或调用失败返回 None
    """
    # 保险 1：未配置/未激活 → 不发起调用
    if not getattr(cfg, "rerank_enabled", False) or not documents:
        return None
    try:
        # 输入截断：所有调用方统一在入口处截到固定长度，控制 CPU 推理耗时
        # 在超时预算内（详见 RERANK_DOC_MAX_CHARS 注释）
        truncated = [d[:RERANK_DOC_MAX_CHARS] for d in documents]
        return await rerank_documents(
            query,
            truncated,
            api_base=cfg.rerank_api_base,
            api_key=cfg.rerank_api_key,
            model=cfg.rerank_model,
            timeout=cfg.rerank_timeout,
        )
    # 保险 2：失败/超时 → warning 日志 + 返回 None，检索主流程不受影响
    except Exception as e:
        logger.warning("精排服务调用失败，已降级跳过精排: %s", e)
        return None
