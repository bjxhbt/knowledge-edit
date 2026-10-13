from __future__ import annotations

from pydantic import BaseModel


class KBConfigItem(BaseModel):
    """知识库单条配置项"""
    key: str
    value: str
    description: str


class KBConfigResponse(BaseModel):
    """知识库配置完整响应"""
    classify_concurrency: int = 5
    metadata_concurrency: int = 3
    sync_concurrency: int = 5
    chat_similarity_threshold: float = 0.35
    chat_relative_cutoff: float = 3.0
    search_similarity_threshold: float = 0.4
    auto_sync_enabled: bool = False
    chat_context_expand: int = 1
    chat_context_max_chars: int = 3000
    hybrid_search_enabled: bool = True
    keyword_top_n: int = 30
    rrf_k: int = 60
    rrf_semantic_weight: float = 1.0
    rrf_keyword_weight: float = 1.0
    freshness_enabled: bool = False
    freshness_weight: float = 0.02
    freshness_half_life_days: int = 365


class KBConfigUpdateRequest(BaseModel):
    """知识库配置更新请求"""
    classify_concurrency: int | None = None
    metadata_concurrency: int | None = None
    sync_concurrency: int | None = None
    chat_similarity_threshold: float | None = None
    chat_relative_cutoff: float | None = None
    search_similarity_threshold: float | None = None
    auto_sync_enabled: bool | None = None
    chat_context_expand: int | None = None
    chat_context_max_chars: int | None = None
    hybrid_search_enabled: bool | None = None
    keyword_top_n: int | None = None
    rrf_k: int | None = None
    rrf_semantic_weight: float | None = None
    rrf_keyword_weight: float | None = None
    freshness_enabled: bool | None = None
    freshness_weight: float | None = None
    freshness_half_life_days: int | None = None
