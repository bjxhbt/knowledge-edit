from __future__ import annotations

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings, GOV_DOCUMENTS_COLLECTION

_client: chromadb.HttpClient | None = None


def get_chroma_client() -> chromadb.HttpClient:
    global _client
    if _client is None:
        _client = chromadb.HttpClient(
            host=settings.CHROMA_HOST,
            port=settings.CHROMA_PORT,
            settings=ChromaSettings(
                anonymized_telemetry=False,
                chroma_server_http_client_timeout_seconds=10,
            ),
        )
    return _client


def get_or_create_collection(name: str = GOV_DOCUMENTS_COLLECTION) -> chromadb.Collection:
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def add_chunks(
    collection_name: str,
    ids: list[str],
    documents: list[str],
    embeddings: list[list[float]],
    metadatas: list[dict] | None = None,
) -> None:
    collection = get_or_create_collection(collection_name)
    collection.add(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )


def query_chunks(
    collection_name: str,
    query_embedding: list[float],
    n_results: int = 10,
    where: dict | None = None,
) -> dict:
    collection = get_or_create_collection(collection_name)
    kwargs: dict = {
        "query_embeddings": [query_embedding],
        "n_results": n_results,
        # 只取调用方用到的三样：不带 include 时 Chroma 默认还返回
        # embeddings（每块 2048 浮点数），检索链路用不上，白占传输与内存
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where
    return collection.query(**kwargs)


def get_chunks_by_ids(collection_name: str, ids: list[str]) -> dict[str, str]:
    """按 chunk id 批量取块文本，返回 {id: document}；不存在的 id 被忽略。

    供相邻块扩展使用：块 id 形如 "{article_id}_{i}"，命中后可按序号推算
    前后相邻块 id 直接拉取，无需再次向量检索。
    """
    if not ids:
        return {}
    collection = get_or_create_collection(collection_name)
    results = collection.get(ids=ids, include=["documents"])
    return {
        cid: doc
        for cid, doc in zip(results.get("ids", []), results.get("documents", []))
        if doc is not None
    }


def delete_by_doc_id(collection_name: str, doc_id: str, tenant_id: str | None = None) -> None:
    collection = get_or_create_collection(collection_name)
    where: dict = {"doc_id": doc_id}
    if tenant_id:
        where = {"$and": [where, {"tenant_id": tenant_id}]}
    collection.delete(where=where)


def get_all_chunks_by_doc_id(collection_name: str, doc_id: str, tenant_id: str | None = None) -> list[str]:
    """Retrieve ALL chunks for a specific document (no semantic search).tenant_id 可选加固跨租户隔离。"""
    collection = get_or_create_collection(collection_name)
    where: dict = {"doc_id": doc_id}
    if tenant_id:
        where = {"$and": [where, {"tenant_id": tenant_id}]}
    results = collection.get(where=where, include=["documents"])
    return results.get("documents", [])


def tenant_where(user, base: dict | None = None) -> dict | None:
    """Chroma where 字典叠加租户隔离：super_admin 不过滤（返回 base），否则合并 tenant_id（$and）。

    供 query_chunks 调用方使用：where = tenant_where(current_user, {"doc_id": {"$ne": ...}})
    """
    from app.core.deps import is_super_admin

    if is_super_admin(user):
        return base
    cond = {"tenant_id": str(user.tenant_id)}
    if not base:
        return cond
    return {"$and": [base, cond]}


def backfill_tenant_metadata(docs: list[tuple[str, str]]) -> int:
    """给存量 gov_documents chunks 补 tenant_id metadata（一次性回填）。

    docs = [(doc_id_str, tenant_id_str)]；对每个 doc，按 doc_id 取其 chunks，
    用 Chroma update 合并补 tenant_id（不动 doc_id/title/chunk_index）。返回更新条数。
    幂等：重复调用覆写同值，无副作用。
    """
    import logging

    logger = logging.getLogger(__name__)
    collection = get_or_create_collection(GOV_DOCUMENTS_COLLECTION)
    updated = 0
    for doc_id, tenant_id in docs:
        try:
            res = collection.get(where={"doc_id": doc_id}, include=[])
            ids = res.get("ids", [])
            if ids:
                collection.update(ids=ids, metadatas=[{"tenant_id": tenant_id}] * len(ids))
                updated += len(ids)
        except Exception as e:
            logger.warning("backfill tenant_id for doc %s failed: %s", doc_id, e)
    return updated
