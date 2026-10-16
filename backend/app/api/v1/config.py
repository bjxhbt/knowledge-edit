from __future__ import annotations

import asyncio
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update

from app.core.database import async_session
from app.core.deps import require_permission
from app.core.permissions import AI_CONFIG
from app.models.ai_provider import AIProvider
from app.models.correction_provider import CorrectionProvider
from app.models.embedding_config import EmbeddingProvider
from app.models.rerank_config import RerankProvider
from app.models.user import User
from app.schemas.config import (
    AIConfig, AIProviderCreate, AIProviderOut, AIProviderUpdate,
    CorrectionProviderCreate, CorrectionProviderOut, CorrectionProviderUpdate,
    EmbeddingProviderCreate, EmbeddingProviderOut, EmbeddingProviderUpdate,
    RerankProviderCreate, RerankProviderOut, RerankProviderUpdate,
)
from app.services.ollama_service import OllamaService

router = APIRouter()


async def get_ai_config(tenant_id: uuid.UUID | None = None) -> AIConfig:
    """解析 AI 配置：租户 ai_config 指定的 provider 优先（租户覆盖），否则回退全局 active（tenant_id IS NULL）。

    tenant_id=None（默认）= 仅全局，与历史行为一致；向后兼容。
    """
    async with async_session() as session:
        provider = None
        emb = None
        rerank = None
        # 租户覆盖：读 Tenant.ai_config 指定的 provider id
        if tenant_id is not None:
            from app.models.tenant import Tenant

            t = (
                await session.execute(select(Tenant).where(Tenant.id == tenant_id))
            ).scalar_one_or_none()
            ai_cfg = (t.ai_config if t else None) if isinstance(getattr(t, "ai_config", None), dict) else None
            if ai_cfg:
                chat_pid = ai_cfg.get("chat_provider_id")
                emb_pid = ai_cfg.get("embedding_provider_id")
                rerank_pid = ai_cfg.get("rerank_provider_id")
                if chat_pid:
                    provider = (
                        await session.execute(select(AIProvider).where(AIProvider.id == chat_pid))
                    ).scalar_one_or_none()
                if emb_pid:
                    emb = (
                        await session.execute(select(EmbeddingProvider).where(EmbeddingProvider.id == emb_pid))
                    ).scalar_one_or_none()
                if rerank_pid:
                    rerank = (
                        await session.execute(select(RerankProvider).where(RerankProvider.id == rerank_pid))
                    ).scalar_one_or_none()
        # 回退全局 active（tenant_id IS NULL 的激活行）
        if provider is None:
            provider = (
                await session.execute(
                    select(AIProvider).where(AIProvider.is_active == True, AIProvider.tenant_id.is_(None))  # noqa: E712
                )
            ).scalar_one_or_none()
        if emb is None:
            emb = (
                await session.execute(
                    select(EmbeddingProvider).where(
                        EmbeddingProvider.is_active == True,  # noqa: E712
                        EmbeddingProvider.tenant_id.is_(None),
                    )
                )
            ).scalar_one_or_none()
        if rerank is None:
            rerank = (
                await session.execute(
                    select(RerankProvider).where(
                        RerankProvider.is_active == True,  # noqa: E712
                        RerankProvider.tenant_id.is_(None),
                    )
                )
            ).scalar_one_or_none()
        # rerank 是增强能力：未配置不报错，走空值 + rerank_enabled=False，检索链路自动跳过精排
        if not provider:
            raise HTTPException(503, "未配置 AI 服务商，请在管理后台添加并启用")

        return AIConfig(
            mode="direct",
            api_base=provider.api_base,
            api_key=provider.api_key,
            model=provider.default_model,
            embedding_api_base=emb.api_base if emb else provider.api_base,
            embedding_api_key=emb.api_key if emb else "",
            embedding_model=emb.model if emb else "bge-m3:latest",
            timeout_embedding=emb.timeout if emb else 120,
            rerank_api_base=rerank.api_base if rerank else "",
            rerank_api_key=rerank.api_key if rerank else "",
            rerank_model=rerank.model if rerank else "",
            rerank_timeout=rerank.timeout if rerank else 10,
            rerank_candidate_n=rerank.candidate_n if rerank else 40,
            rerank_top_k=rerank.top_k if rerank else 5,
            rerank_enabled=bool(rerank),
            timeout_chat=provider.timeout_chat,
            timeout_stream=provider.timeout_stream,
            timeout_metadata=provider.timeout_metadata,
            temperature=provider.temperature,
            top_p=provider.top_p,
            num_ctx=provider.num_ctx,
            num_predict=provider.num_predict,
            scene_overrides=provider.scene_overrides or {},
        )


# Per-scene sensible defaults: stable low-temp for generation/proofread,
# more natural for chat, faithful-with-variation for rewrite.
SCENE_DEFAULTS: dict[str, dict] = {
    "generation": {"temperature": 0.1, "top_p": 0.3, "num_ctx": 32768, "num_predict": 8192},
    "proofread": {"temperature": 0.1, "top_p": 0.3, "num_ctx": 32768, "num_predict": 4096},
    "chat": {"temperature": 0.5, "top_p": 0.8, "num_ctx": 16384, "num_predict": 2048},
    "rewrite": {"temperature": 0.3, "top_p": 0.7, "num_ctx": 8192, "num_predict": 2048},
}


def resolve_scene_params(cfg: AIConfig, scene: str) -> dict:
    """Return the generation params for a scene: that scene's defaults merged
    with any explicit overrides stored on the provider (non-None fields win)."""
    params = dict(SCENE_DEFAULTS.get(scene, {}))
    overrides = (cfg.scene_overrides or {}).get(scene) or {}
    for _k, _v in overrides.items():
        if _v is not None:
            params[_k] = _v
    return params


def _mask_key(key: str) -> str:
    # 脱敏回显：前4位 + **** + 后4位；过短的 key 整体脱敏，不泄露任何明文片段
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"{key[:4]}****{key[-4:]}"


def _is_masked_key(key: str) -> bool:
    # 识别回显的脱敏值（含旧格式"全星+尾4位"），防止前端原样提交时覆盖库中真实 key
    if not key:
        return False
    return key.startswith("*") or "****" in key


def _normalize_api_base(url: str) -> str:
    # 剥离首尾空白与零宽字符（从聊天窗口/富文本复制 URL 常混入，肉眼不可见，
    # 会让 httpx 报 "Request URL is missing an 'http://' or 'https://' protocol"）
    invisible = "\u200b\u200c\u200d\u2060\ufeff\u00a0"
    url = url.strip().strip(invisible).strip()
    url = url.rstrip("/")
    # 用户常误填完整接口端点（如智谱 .../v4/embeddings、网关 .../v1/rerank），
    # 剥离后再补版本号，避免出现 /embeddings/v1、/rerank/v1 这类双重拼接
    for suffix in ("/embeddings", "/rerank", "/models", "/chat/completions"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
            break
    # 已以版本段结尾（/v1、/v4 等）则不再追加，OpenAI 兼容基址只需补 /v1
    if not re.search(r"/v\d+$", url):
        url += "/v1"
    return url


def _provider_to_out(p: AIProvider) -> AIProviderOut:
    return AIProviderOut(
        id=str(p.id),
        name=p.name,
        api_base=p.api_base,
        api_key=_mask_key(p.api_key),
        default_model=p.default_model,
        is_active=p.is_active,
        timeout_chat=p.timeout_chat,
        timeout_stream=p.timeout_stream,
        timeout_metadata=p.timeout_metadata,
        temperature=p.temperature,
        top_p=p.top_p,
        num_ctx=p.num_ctx,
        num_predict=p.num_predict,
        scene_overrides=p.scene_overrides or {},
        created_at=p.created_at.isoformat() if p.created_at else None,
        updated_at=p.updated_at.isoformat() if p.updated_at else None,
    )


def _emb_provider_to_out(p: EmbeddingProvider) -> EmbeddingProviderOut:
    return EmbeddingProviderOut(
        id=str(p.id),
        name=p.name,
        api_base=p.api_base,
        api_key=_mask_key(p.api_key),
        model=p.model,
        is_active=p.is_active,
        timeout=p.timeout,
        created_at=p.created_at.isoformat() if p.created_at else None,
        updated_at=p.updated_at.isoformat() if p.updated_at else None,
    )


def _rerank_provider_to_out(p: RerankProvider) -> RerankProviderOut:
    return RerankProviderOut(
        id=str(p.id),
        name=p.name,
        api_base=p.api_base,
        api_key=_mask_key(p.api_key),
        model=p.model,
        is_active=p.is_active,
        timeout=p.timeout,
        candidate_n=p.candidate_n,
        top_k=p.top_k,
        created_at=p.created_at.isoformat() if p.created_at else None,
        updated_at=p.updated_at.isoformat() if p.updated_at else None,
    )


def _correction_provider_to_out(p: CorrectionProvider) -> CorrectionProviderOut:
    return CorrectionProviderOut(
        id=str(p.id),
        name=p.name,
        api_base=p.api_base,
        is_active=p.is_active,
        timeout=p.timeout,
        created_at=p.created_at.isoformat() if p.created_at else None,
        updated_at=p.updated_at.isoformat() if p.updated_at else None,
    )


# ---- Backward compat ----

@router.get("/ai")
async def get_config(
    _admin: User = Depends(require_permission(AI_CONFIG)),
) -> AIConfig:
    return await get_ai_config()


@router.get("/ai/models")
async def list_models(
    _admin: User = Depends(require_permission(AI_CONFIG)),
) -> list[dict]:
    cfg = await get_ai_config()
    try:
        svc = OllamaService(
            api_base=cfg.api_base,
            api_key=cfg.api_key,
            default_model=cfg.model,
            timeout_chat=cfg.timeout_chat,
            timeout_stream=cfg.timeout_stream,
        )
        return await svc.get_available_models()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"无法连接 AI 服务: {e}")


# ---- Chat Provider CRUD ----

@router.get("/ai/providers", response_model=list[AIProviderOut])
async def list_providers(
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        result = await session.execute(
            select(AIProvider).order_by(AIProvider.created_at.desc())
        )
        return [_provider_to_out(p) for p in result.scalars().all()]


@router.post("/ai/providers", response_model=AIProviderOut)
async def create_provider(
    body: AIProviderCreate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        if body.is_active:
            await session.execute(
                update(AIProvider).values(is_active=False)
            )
        provider = AIProvider(
            name=body.name,
            api_base=_normalize_api_base(body.api_base),
            api_key=body.api_key,
            default_model=body.default_model,
            is_active=body.is_active,
            timeout_chat=body.timeout_chat,
            timeout_stream=body.timeout_stream,
            timeout_metadata=body.timeout_metadata,
            temperature=body.temperature,
            top_p=body.top_p,
            num_ctx=body.num_ctx,
            num_predict=body.num_predict,
            scene_overrides=body.scene_overrides,
        )
        session.add(provider)
        await session.commit()
        await session.refresh(provider)
        return _provider_to_out(provider)


@router.put("/ai/providers/{provider_id}", response_model=AIProviderOut)
async def update_provider(
    provider_id: uuid.UUID,
    body: AIProviderUpdate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(AIProvider, provider_id)
        if not provider:
            raise HTTPException(404, "服务商不存在")
        if body.name is not None:
            provider.name = body.name
        if body.api_base is not None:
            provider.api_base = _normalize_api_base(body.api_base)
        if body.api_key is not None and body.api_key and not _is_masked_key(body.api_key):
            provider.api_key = body.api_key
        if body.default_model is not None:
            provider.default_model = body.default_model
        if body.timeout_chat is not None:
            provider.timeout_chat = body.timeout_chat
        if body.timeout_stream is not None:
            provider.timeout_stream = body.timeout_stream
        if body.timeout_metadata is not None:
            provider.timeout_metadata = body.timeout_metadata
        if body.temperature is not None:
            provider.temperature = body.temperature
        if body.top_p is not None:
            provider.top_p = body.top_p
        if body.num_ctx is not None:
            provider.num_ctx = body.num_ctx
        if body.num_predict is not None:
            provider.num_predict = body.num_predict
        if body.scene_overrides is not None:
            provider.scene_overrides = body.scene_overrides
        await session.commit()
        await session.refresh(provider)
        return _provider_to_out(provider)


@router.delete("/ai/providers/{provider_id}")
async def delete_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(AIProvider, provider_id)
        if not provider:
            raise HTTPException(404, "服务商不存在")
        if provider.is_active:
            raise HTTPException(400, "不能删除当前激活的服务商")
        await session.delete(provider)
        await session.commit()
    return {"ok": True}


@router.put("/ai/providers/{provider_id}/activate", response_model=AIProviderOut)
async def activate_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(AIProvider, provider_id)
        if not provider:
            raise HTTPException(404, "服务商不存在")
        await session.execute(
            update(AIProvider).values(is_active=False)
        )
        provider.is_active = True
        await session.commit()
        await session.refresh(provider)
        return _provider_to_out(provider)


@router.post("/ai/providers/{provider_id}/test")
async def test_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(AIProvider, provider_id)
        if not provider:
            raise HTTPException(404, "服务商不存在")
    try:
        svc = OllamaService(
            api_base=provider.api_base,
            api_key=provider.api_key,
            default_model=provider.default_model,
            timeout_chat=provider.timeout_chat,
            timeout_stream=provider.timeout_stream,
        )
        models = await svc.get_available_models()
        return {"ok": True, "models_count": len(models)}
    except Exception as e:
        raise HTTPException(502, f"连接失败: {e}")


@router.get("/ai/providers/{provider_id}/models")
async def fetch_provider_models(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(AIProvider, provider_id)
        if not provider:
            raise HTTPException(404, "服务商不存在")
    try:
        svc = OllamaService(
            api_base=provider.api_base,
            api_key=provider.api_key,
            default_model=provider.default_model,
            timeout_chat=provider.timeout_chat,
            timeout_stream=provider.timeout_stream,
        )
        return await svc.get_available_models()
    except Exception as e:
        raise HTTPException(502, f"获取模型列表失败: {e}")


# ---- Embedding Provider CRUD ----

@router.get("/ai/emb-providers", response_model=list[EmbeddingProviderOut])
async def list_emb_providers(
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        result = await session.execute(
            select(EmbeddingProvider).order_by(EmbeddingProvider.created_at.desc())
        )
        return [_emb_provider_to_out(p) for p in result.scalars().all()]


@router.post("/ai/emb-providers", response_model=EmbeddingProviderOut)
async def create_emb_provider(
    body: EmbeddingProviderCreate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        if body.is_active:
            await session.execute(
                update(EmbeddingProvider).values(is_active=False)
            )
        provider = EmbeddingProvider(
            name=body.name,
            api_base=_normalize_api_base(body.api_base),
            api_key=body.api_key,
            model=body.model,
            is_active=body.is_active,
            timeout=body.timeout,
        )
        session.add(provider)
        await session.commit()
        await session.refresh(provider)
        return _emb_provider_to_out(provider)


@router.put("/ai/emb-providers/{provider_id}", response_model=EmbeddingProviderOut)
async def update_emb_provider(
    provider_id: uuid.UUID,
    body: EmbeddingProviderUpdate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(EmbeddingProvider, provider_id)
        if not provider:
            raise HTTPException(404, "向量服务商不存在")
        if body.name is not None:
            provider.name = body.name
        if body.api_base is not None:
            provider.api_base = _normalize_api_base(body.api_base)
        if body.api_key is not None and body.api_key and not _is_masked_key(body.api_key):
            provider.api_key = body.api_key
        if body.model is not None:
            provider.model = body.model
        if body.timeout is not None:
            provider.timeout = body.timeout
        await session.commit()
        await session.refresh(provider)
        return _emb_provider_to_out(provider)


@router.delete("/ai/emb-providers/{provider_id}")
async def delete_emb_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(EmbeddingProvider, provider_id)
        if not provider:
            raise HTTPException(404, "向量服务商不存在")
        if provider.is_active:
            raise HTTPException(400, "不能删除当前激活的向量服务商")
        await session.delete(provider)
        await session.commit()
    return {"ok": True}


@router.put("/ai/emb-providers/{provider_id}/activate", response_model=EmbeddingProviderOut)
async def activate_emb_provider(
    provider_id: uuid.UUID,
    force: bool = False,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(EmbeddingProvider, provider_id)
        if not provider:
            raise HTTPException(404, "向量服务商不存在")

        # ===== embedding 维度检测（防生产事故）=====
        # 背景：Chroma 集合内已有向量维度固定，切换到输出维度不同的 embedding
        # 模型后，查询向量与库内向量维度冲突会导致语义检索全线报错。
        # 策略：激活前用新模型实测一条测试向量，与集合内已有向量维度比对；
        # 不一致时默认拒绝激活（409 + 警告信息），前端弹确认框让用户知情，
        # 用户确认后带 force=True 重调强制激活（配合知识库管理的强制全量同步重建索引）。
        # 跳过检测的场景：force=True（用户已确认）、检测服务不可用（不让
        # 维度检测反而阻断正常切换——此时退回旧行为，无检测直接激活）。
        if not force:
            # 检测函数含 Chroma 同步调用与同步 httpx 请求，整段放线程池执行，
            # 避免阻塞事件循环（与 articles.py 检索链路的 executor 模式一致）
            dim_mismatch = await asyncio.to_thread(_check_emb_dimension_mismatch, provider)
            if dim_mismatch:
                raise HTTPException(409, dim_mismatch)

        await session.execute(
            update(EmbeddingProvider).values(is_active=False)
        )
        provider.is_active = True
        await session.commit()
        await session.refresh(provider)
        return _emb_provider_to_out(provider)


def _check_emb_dimension_mismatch(provider: EmbeddingProvider) -> str | None:
    """检测激活目标 provider 的向量维度是否与 Chroma knowledge_base 集合冲突。

    同步实现（Chroma / httpx 均为同步客户端），调用方需放线程池执行。
    检测超时取 10s（而非 provider.timeout 的 120s）：前端 axios 全局超时
    30s，超了前端先断连看不到 409 警告框；且检测失败本就放行，不值得久等。

    Returns:
        警告文案：维度不一致时返回，调用方据此阻断激活；
        None：维度一致、集合为空（无可比数据）或检测链路异常——均放行激活。
    """
    # 服务不可用/集合不可读时不阻断激活：维度检测是增强保护，不能因为
    # Chroma 或向量服务临时故障导致正常的模型切换都做不了
    try:
        from app.core.config import KB_COLLECTION
        from app.services.chroma_service import get_or_create_collection

        collection = get_or_create_collection(KB_COLLECTION)
        # 集合为空（首次部署）时无维度可比，直接放行
        if collection.count() == 0:
            return None
        # 取一条已有向量实测维度（集合 metadata 未存维度，只能从数据侧取；
        # numpy 数组与 list 均可直接 len()，无需特殊处理）
        sample = collection.get(limit=1, include=["embeddings"])
        embeddings = sample.get("embeddings")
        if embeddings is None or len(embeddings) == 0:
            # 有 count 但取不到向量（异常状态）——不阻断，退回无检测行为
            return None
        existing_dim = len(embeddings[0])

        # 用目标 provider 实测一条测试向量的维度
        from app.services.embedding_service import embed_query

        new_vec = embed_query(
            "维度检测",
            timeout=min(int(provider.timeout or 120), 10),
            api_base=provider.api_base,
            api_key=provider.api_key,
            model=provider.model,
        )
        if len(new_vec) == existing_dim:
            return None
        return (
            f"新模型 {provider.model} 输出向量维度为 {len(new_vec)}，"
            f"与现有索引维度 {existing_dim} 不一致。激活后语义检索将报维度冲突错误，"
            f"需在知识库管理执行「强制全量同步」重建索引。确认仍要激活吗？"
        )
    except Exception:
        # 检测链路任何异常（向量服务超时、Chroma 故障等）都不阻断激活
        return None


@router.post("/ai/emb-providers/{provider_id}/test")
async def test_emb_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(EmbeddingProvider, provider_id)
        if not provider:
            raise HTTPException(404, "向量服务商不存在")
    try:
        from app.services.embedding_service import embed_query
        vec = embed_query("测试", timeout=provider.timeout, api_base=provider.api_base, api_key=provider.api_key, model=provider.model)
        return {"ok": True, "dimensions": len(vec)}
    except Exception as e:
        raise HTTPException(502, f"向量服务连接失败: {e}")


@router.get("/ai/emb-providers/{provider_id}/models")
async def fetch_emb_provider_models(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(EmbeddingProvider, provider_id)
        if not provider:
            raise HTTPException(404, "向量服务商不存在")
    try:
        svc = OllamaService(
            api_base=provider.api_base,
            api_key=provider.api_key,
            default_model=provider.model,
        )
        return await svc.get_available_models()
    except Exception as e:
        raise HTTPException(502, f"获取向量模型列表失败: {e}")


# ---- Rerank Provider CRUD ----

@router.get("/ai/rerank-providers", response_model=list[RerankProviderOut])
async def list_rerank_providers(
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        result = await session.execute(
            select(RerankProvider).order_by(RerankProvider.created_at.desc())
        )
        return [_rerank_provider_to_out(p) for p in result.scalars().all()]


@router.post("/ai/rerank-providers", response_model=RerankProviderOut)
async def create_rerank_provider(
    body: RerankProviderCreate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        # 互斥激活：新建即激活时先把全部行置为未激活
        if body.is_active:
            await session.execute(
                update(RerankProvider).values(is_active=False)
            )
        provider = RerankProvider(
            name=body.name,
            api_base=_normalize_api_base(body.api_base),
            api_key=body.api_key,
            model=body.model,
            is_active=body.is_active,
            timeout=body.timeout,
            candidate_n=body.candidate_n,
            top_k=body.top_k,
        )
        session.add(provider)
        await session.commit()
        await session.refresh(provider)
        return _rerank_provider_to_out(provider)


@router.put("/ai/rerank-providers/{provider_id}", response_model=RerankProviderOut)
async def update_rerank_provider(
    provider_id: uuid.UUID,
    body: RerankProviderUpdate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(RerankProvider, provider_id)
        if not provider:
            raise HTTPException(404, "精排服务商不存在")
        if body.name is not None:
            provider.name = body.name
        if body.api_base is not None:
            provider.api_base = _normalize_api_base(body.api_base)
        # 脱敏回显值不覆盖库中真实 key
        if body.api_key is not None and body.api_key and not _is_masked_key(body.api_key):
            provider.api_key = body.api_key
        if body.model is not None:
            provider.model = body.model
        if body.timeout is not None:
            provider.timeout = body.timeout
        if body.candidate_n is not None:
            provider.candidate_n = body.candidate_n
        if body.top_k is not None:
            provider.top_k = body.top_k
        await session.commit()
        await session.refresh(provider)
        return _rerank_provider_to_out(provider)


@router.delete("/ai/rerank-providers/{provider_id}")
async def delete_rerank_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(RerankProvider, provider_id)
        if not provider:
            raise HTTPException(404, "精排服务商不存在")
        # 激活行不允许删除，防止误删后检索链路静默失去精排配置
        if provider.is_active:
            raise HTTPException(400, "不能删除当前激活的精排服务商")
        await session.delete(provider)
        await session.commit()
    return {"ok": True}


@router.put("/ai/rerank-providers/{provider_id}/activate", response_model=RerankProviderOut)
async def activate_rerank_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(RerankProvider, provider_id)
        if not provider:
            raise HTTPException(404, "精排服务商不存在")
        # 全表互斥：先清空激活位再激活目标行
        await session.execute(
            update(RerankProvider).values(is_active=False)
        )
        provider.is_active = True
        await session.commit()
        await session.refresh(provider)
        return _rerank_provider_to_out(provider)


@router.post("/ai/rerank-providers/{provider_id}/test")
async def test_rerank_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(RerankProvider, provider_id)
        if not provider:
            raise HTTPException(404, "精排服务商不存在")
    try:
        # 发一次真实 rerank 打分验证服务连通与模型可用性（非仅 ping）
        from app.services.retrieval.rerank import rerank_documents
        results = await rerank_documents(
            query="测试",
            documents=["这是一条用于连通性测试的文档内容。"],
            api_base=provider.api_base,
            api_key=provider.api_key,
            model=provider.model,
            timeout=provider.timeout,
        )
        return {"ok": True, "results_count": len(results)}
    except Exception as e:
        raise HTTPException(502, f"精排服务连接失败: {e}")


@router.get("/ai/rerank-providers/{provider_id}/models")
async def fetch_rerank_provider_models(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(RerankProvider, provider_id)
        if not provider:
            raise HTTPException(404, "精排服务商不存在")
    try:
        # OpenAI 兼容网关（含 Xinference）统一暴露 GET {base}/models，与向量/对话同构
        svc = OllamaService(
            api_base=provider.api_base,
            api_key=provider.api_key,
            default_model=provider.model,
        )
        return await svc.get_available_models()
    except Exception as e:
        raise HTTPException(502, f"获取精排模型列表失败: {e}")


# ---- Correction Provider CRUD ----

@router.get("/ai/correction-providers", response_model=list[CorrectionProviderOut])
async def list_correction_providers(
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        result = await session.execute(
            select(CorrectionProvider).order_by(CorrectionProvider.created_at.desc())
        )
        return [_correction_provider_to_out(p) for p in result.scalars().all()]


@router.post("/ai/correction-providers", response_model=CorrectionProviderOut)
async def create_correction_provider(
    body: CorrectionProviderCreate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        await session.execute(
            update(CorrectionProvider).values(is_active=False)
        )
        provider = CorrectionProvider(
            name=body.name,
            api_base=body.api_base.rstrip("/"),
            timeout=body.timeout,
            is_active=True,
        )
        session.add(provider)
        await session.commit()
        await session.refresh(provider)
        return _correction_provider_to_out(provider)


@router.put("/ai/correction-providers/{provider_id}", response_model=CorrectionProviderOut)
async def update_correction_provider(
    provider_id: uuid.UUID,
    body: CorrectionProviderUpdate,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(CorrectionProvider, provider_id)
        if not provider:
            raise HTTPException(404, "纠错服务商不存在")
        if body.name is not None:
            provider.name = body.name
        if body.api_base is not None:
            provider.api_base = body.api_base.rstrip("/")
        if body.timeout is not None:
            provider.timeout = body.timeout
        await session.commit()
        await session.refresh(provider)
        return _correction_provider_to_out(provider)


@router.delete("/ai/correction-providers/{provider_id}")
async def delete_correction_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(CorrectionProvider, provider_id)
        if not provider:
            raise HTTPException(404, "纠错服务商不存在")
        if provider.is_active:
            raise HTTPException(400, "不能删除当前激活的纠错服务商")
        await session.delete(provider)
        await session.commit()
    return {"ok": True}


@router.put("/ai/correction-providers/{provider_id}/activate", response_model=CorrectionProviderOut)
async def activate_correction_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(CorrectionProvider, provider_id)
        if not provider:
            raise HTTPException(404, "纠错服务商不存在")
        await session.execute(
            update(CorrectionProvider).values(is_active=False)
        )
        provider.is_active = True
        await session.commit()
        await session.refresh(provider)
        return _correction_provider_to_out(provider)


@router.post("/ai/correction-providers/{provider_id}/test")
async def test_correction_provider(
    provider_id: uuid.UUID,
    _admin: User = Depends(require_permission(AI_CONFIG)),
):
    async with async_session() as session:
        provider = await session.get(CorrectionProvider, provider_id)
        if not provider:
            raise HTTPException(404, "纠错服务商不存在")
    try:
        import httpx
        async with httpx.AsyncClient(timeout=provider.timeout) as client:
            resp = await client.get(f"{provider.api_base.rstrip('/')}/health")
            resp.raise_for_status()
            data = resp.json().get("data", {})
            return {
                "ok": True,
                "model_id": data.get("model_id", ""),
                "loaded": data.get("loaded", False),
            }
    except Exception as e:
        raise HTTPException(502, f"纠错服务连接失败: {e}")
