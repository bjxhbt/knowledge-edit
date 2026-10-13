from __future__ import annotations

import logging
import time

import httpx

logger = logging.getLogger(__name__)


def _build_client(timeout: float = 120.0, api_base: str = "", api_key: str = "") -> httpx.Client:
    # 云端 OpenAI 兼容服务（如智谱）必须 Bearer 认证；本地服务无 key 时跳过，
    # 避免发送无效 Authorization 头被严格网关拒绝
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return httpx.Client(
        base_url=api_base,
        timeout=timeout,
        headers=headers,
    )


def embed_texts(
    texts: list[str],
    timeout: float = 120.0,
    api_base: str = "",
    api_key: str = "",
    model: str = "",
    batch_size: int = 16,
    max_retries: int = 2,
) -> list[list[float]]:
    """批量向量化文本，调用 /embeddings 接口。超过 batch_size 时自动分批请求再合并结果。
    逐批重试：单批失败只重试该批，400 类客户端错误不重试直接抛异常。"""
    if not texts:
        return []

    all_embeddings: list[list[float]] = []
    with _build_client(timeout=timeout, api_base=api_base, api_key=api_key) as client:
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            # 过滤掉空文本，避免 400 Bad Request
            valid_items = [(j, t) for j, t in enumerate(batch) if t and t.strip()]
            if not valid_items:
                # 全部为空，无需 embedding，跳过该 batch
                continue

            batch_embeddings = _embed_batch_with_retry(
                client, model, valid_items, max_retries, i,
            )

            # 将结果按原始顺序填回，空文本跳过（不写入 ChromaDB）
            valid_idx = 0
            for _j, t in enumerate(batch):
                if t and t.strip():
                    all_embeddings.append(batch_embeddings[valid_idx])
                    valid_idx += 1

    return all_embeddings


def _embed_batch_with_retry(
    client: httpx.Client,
    model: str,
    valid_items: list[tuple[int, str]],
    max_retries: int,
    batch_offset: int,
) -> list[list[float]]:
    """带重试的单批 embedding，仅对服务端错误（5xx）重试，客户端错误（4xx）直接抛异常。"""
    last_error: Exception | None = None
    for attempt in range(1 + max_retries):
        try:
            input_texts = [t for _, t in valid_items]
            resp = client.post("/embeddings", json={
                "model": model,
                "input": input_texts,
            })
            resp.raise_for_status()
            data = resp.json()
            return [item["embedding"] for item in data.get("data", [])]
        except httpx.HTTPStatusError as e:
            last_error = e
            # 4xx 客户端错误（如 400 Bad Request），重试无意义，直接抛出
            if e.response.status_code < 500:
                logger.warning(
                    "Embedding batch [%d-%d] client error %d, not retrying: %s",
                    batch_offset, batch_offset + len(valid_items) - 1,
                    e.response.status_code, e,
                )
                raise
            # 5xx 服务端错误，可重试
            if attempt < max_retries:
                delay = 2 * (2 ** attempt)
                logger.warning(
                    "Embedding batch [%d-%d] attempt %d failed (5xx), retrying in %ds...",
                    batch_offset, batch_offset + len(valid_items) - 1,
                    attempt + 1, delay,
                )
                time.sleep(delay)
                continue
            logger.error(
                "Embedding batch [%d-%d] failed after %d attempts: %s",
                batch_offset, batch_offset + len(valid_items) - 1,
                attempt + 1, e,
            )
            raise
        except Exception as e:
            last_error = e
            if attempt < max_retries:
                delay = 2 * (2 ** attempt)
                logger.warning(
                    "Embedding batch [%d-%d] attempt %d failed: %s, retrying in %ds...",
                    batch_offset, batch_offset + len(valid_items) - 1,
                    attempt + 1, e, delay,
                )
                time.sleep(delay)
                continue
            logger.error(
                "Embedding batch [%d-%d] failed after %d attempts: %s",
                batch_offset, batch_offset + len(valid_items) - 1,
                attempt + 1, e,
            )
            raise
    # 兜底，不应到达
    raise last_error  # type: ignore[misc]


def embed_query(
    text: str,
    timeout: float = 120.0,
    api_base: str = "",
    api_key: str = "",
    model: str = "",
) -> list[float]:
    """向量化单个查询文本。"""
    results = embed_texts([text], timeout=timeout, api_base=api_base, api_key=api_key, model=model)
    if results:
        return results[0]
    return []
