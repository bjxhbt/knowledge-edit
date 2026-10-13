from __future__ import annotations

from pydantic import BaseModel


class AIConfig(BaseModel):
    mode: str  # "direct" | "workflow"
    api_base: str
    api_key: str
    model: str
    # 向量模型配置（来自独立的 embedding_providers 表）
    embedding_api_base: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "bge-m3:latest"
    timeout_embedding: int = 120
    # 精排模型配置（来自独立的 rerank_providers 表；未配置时为空值，不报错）
    rerank_api_base: str = ""
    rerank_api_key: str = ""
    rerank_model: str = ""
    rerank_timeout: int = 10
    rerank_candidate_n: int = 40
    rerank_top_k: int = 5
    # 精排是否已配置并激活（False = 检索链路跳过精排）
    rerank_enabled: bool = False
    # 对话模型超时（来自 ai_providers 表）
    timeout_chat: int = 120
    timeout_stream: int = 180
    timeout_metadata: int = 300
    # 生成调用参数（temperature/top_p 采样；num_ctx/num_predict 上下文与生成长度）
    temperature: float = 0.1
    top_p: float = 0.3
    num_ctx: int = 32768
    num_predict: int = 4096
    # 按场景覆盖：{scene: {temperature/top_p/num_ctx/num_predict}}，未填字段沿用全局默认
    scene_overrides: dict = {}


class AIConfigUpdate(BaseModel):
    mode: str | None = None
    api_base: str | None = None
    api_key: str | None = None
    model: str | None = None


class AIProviderCreate(BaseModel):
    name: str
    api_base: str
    api_key: str = ""
    default_model: str
    is_active: bool = False
    timeout_chat: int = 120
    timeout_stream: int = 180
    timeout_metadata: int = 300
    temperature: float = 0.1
    top_p: float = 0.3
    num_ctx: int = 32768
    num_predict: int = 4096
    scene_overrides: dict | None = None


class AIProviderUpdate(BaseModel):
    name: str | None = None
    api_base: str | None = None
    api_key: str | None = None
    default_model: str | None = None
    is_active: bool | None = None
    timeout_chat: int | None = None
    timeout_stream: int | None = None
    timeout_metadata: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    num_ctx: int | None = None
    num_predict: int | None = None
    scene_overrides: dict | None = None


class AIProviderOut(BaseModel):
    id: str
    name: str
    api_base: str
    api_key: str
    default_model: str
    is_active: bool
    timeout_chat: int = 120
    timeout_stream: int = 180
    timeout_metadata: int = 300
    temperature: float = 0.1
    top_p: float = 0.3
    num_ctx: int = 32768
    num_predict: int = 4096
    scene_overrides: dict = {}
    created_at: str | None = None
    updated_at: str | None = None


class EmbeddingProviderCreate(BaseModel):
    name: str
    api_base: str
    api_key: str = ""
    model: str = "bge-m3:latest"
    is_active: bool = False
    timeout: int = 120


class EmbeddingProviderUpdate(BaseModel):
    name: str | None = None
    api_base: str | None = None
    api_key: str | None = None
    model: str | None = None
    is_active: bool | None = None
    timeout: int | None = None


class EmbeddingProviderOut(BaseModel):
    id: str
    name: str
    api_base: str
    api_key: str
    model: str = "bge-m3:latest"
    is_active: bool
    timeout: int = 120
    created_at: str | None = None
    updated_at: str | None = None


class RerankProviderCreate(BaseModel):
    name: str
    api_base: str
    api_key: str = ""
    model: str = "bge-reranker-v2-m3"
    is_active: bool = False
    timeout: int = 10
    candidate_n: int = 40
    top_k: int = 5


class RerankProviderUpdate(BaseModel):
    name: str | None = None
    api_base: str | None = None
    api_key: str | None = None
    model: str | None = None
    is_active: bool | None = None
    timeout: int | None = None
    candidate_n: int | None = None
    top_k: int | None = None


class RerankProviderOut(BaseModel):
    id: str
    name: str
    api_base: str
    api_key: str
    model: str = "bge-reranker-v2-m3"
    is_active: bool
    timeout: int = 10
    candidate_n: int = 40
    top_k: int = 5
    created_at: str | None = None
    updated_at: str | None = None


class CorrectionProviderCreate(BaseModel):
    name: str
    api_base: str
    timeout: int = 30


class CorrectionProviderUpdate(BaseModel):
    name: str | None = None
    api_base: str | None = None
    timeout: int | None = None


class CorrectionProviderOut(BaseModel):
    id: str
    name: str
    api_base: str
    timeout: int = 30
    is_active: bool
    created_at: str | None = None
    updated_at: str | None = None
