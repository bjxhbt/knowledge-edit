from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import enforce_trial_quota, get_db, require_permission, tenant_scope, is_super_admin
from app.core.permissions import KNOWLEDGE_USE
from app.core.config import KB_COLLECTION, GOV_DOCUMENTS_COLLECTION
from app.models.chat import ChatMessage, ChatSession
from app.models.operation_record import OperationRecord
from app.models.document import Document
from app.models.uploaded_doc import UploadedDoc
from app.models.user import User
from app.schemas.chat import ChatRequest
from app.services.ollama_service import OllamaService
from app.api.v1.config import get_ai_config, resolve_scene_params

router = APIRouter()
logger = logging.getLogger(__name__)

# 默认值（数据库无配置时的兜底）
_KB_DEFAULT_TOP_ARTICLES = 5
_KB_DEFAULT_SEARCH_CHUNKS = 15

_DEFAULT_CHAT_SYSTEM_PROMPT = (
    '你是一个专业的文档写作助手，擅长公文与通用文稿的分析、总结、润色和基于参考文档的问答。\n'
    '\n'
    '核心原则：根据问题的复杂度自适应调整回答篇幅。\n'
    '- 笼统问题（如"帮我看看"）→ 直接给结论和 2-3 条核心建议，不超过 5 句话\n'
    '- 明确单一问题 → 只回答被问的部分，不主动扩展\n'
    '- 复杂多维度问题 → 先总评再逐条展开\n'
    '- 模糊问题 → 一句话反问确认意图，不长篇大论\n'
    '\n'
    '回答要求：\n'
    '- 先总体评价，再逐条列出问题或要点\n'
    '- 引用原文时标注具体段落\n'
    '- 修改建议具体可操作\n'
    '- 不要添加"综上所述""希望对你有帮助"等无信息量的结尾'
)

MAX_HISTORY_TURNS = 20  # Keep last N messages (user+assistant = 1 turn)

# ===== 多轮对话查询改写 =====
# 行业标准做法（LangChain ConversationalRetrievalChain / LlamaIndex CondenseQuestionChatEngine 同款）：
# 有历史就每轮改写，「是否需要改写」的判断交给改写模型自身（prompt 第 4 条：完整问题原样输出），
# 不用关键词规则做正向触发——规则词表永远无法枚举所有追问形态，漏判会导致检索召回错误。
# 改写用大模型调用超时（秒）：改写失败可降级用原句，不值得占用完整 chat 超时
_REWRITE_TIMEOUT = 15.0
# 参与改写的历史消息条数上限（约 3 轮问答），控制提示词体积
_REWRITE_HISTORY_TURNS = 6
# 单条历史消息参与改写的长度上限（字符），超长截断
_REWRITE_HISTORY_MAX_CHARS = 500


def _should_rewrite_query(message: str, history: list | None) -> bool:
    """判断是否需要查询改写：有历史对话且消息非空即改写。

    首轮对话没有可参考的上文，改写无意义；其余情况一律交给改写模型，
    由模型根据语义自行决定原样输出或补全指代。
    """
    if not history:
        return False
    return bool(message.strip())


async def _rewrite_query(message: str, history: list, cfg) -> str:
    """结合对话历史把追问改写成独立、完整的检索查询。

    典型场景：用户先问「2025年安全生产文件」，再问「那第二篇讲了什么」——
    原句直接去知识库检索会因丢失指代而召回无关内容。
    改写失败/超时/输出异常时降级返回原句，不影响主流程可用性。
    """
    # 用独立短超时实例调用：改写是可选增强，不能拖慢整体回答
    rewrite_service = OllamaService(
        api_base=cfg.api_base, api_key=cfg.api_key, default_model=cfg.model,
        timeout_chat=_REWRITE_TIMEOUT, timeout_stream=_REWRITE_TIMEOUT,
        timeout_models=_REWRITE_TIMEOUT,
    )
    # 只取最近几轮有效历史，单条截断，避免改写提示词过大
    recent = [m for m in history[-_REWRITE_HISTORY_TURNS:] if m.role in ("user", "assistant")]
    dialogue_lines: list[str] = []
    for m in recent:
        content = m.content.strip()
        if len(content) > _REWRITE_HISTORY_MAX_CHARS:
            content = content[:_REWRITE_HISTORY_MAX_CHARS] + "…"
        dialogue_lines.append(f"{'用户' if m.role == 'user' else '助手'}：{content}")
    dialogue = "\n".join(dialogue_lines)

    system_prompt = (
        "你是查询改写助手。根据对话历史，把用户的最新问题改写成一句独立、完整、"
        "可用于知识库检索的查询。要求：\n"
        "1. 补全问题中的代词和省略指代（如「那第二篇」「上面提到的」具体指什么）\n"
        "2. 保留用户原意，不要扩展、不要回答问题\n"
        "3. 只输出改写后的查询本身，不要任何解释、引号或前后缀\n"
        "4. 如果最新问题本身已独立完整，原样输出该问题"
    )
    try:
        data = await rewrite_service.chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"【对话历史】\n{dialogue}\n\n【最新问题】\n{message}"},
            ],
            # 低温度保证输出稳定、不发散
            temperature=0.1,
        )
        choices = data.get("choices") or []
        rewritten = choices[0].get("message", {}).get("content", "").strip() if choices else ""
    except Exception as e:
        # 改写是增强能力：任何失败都静默降级为原句检索
        logger.warning("查询改写失败，降级使用原句检索: %s", e)
        return message

    # 输出为空或异常超长（疑似模型输出了解释而非查询）时同样降级
    if not rewritten or len(rewritten) > 200:
        return message
    if rewritten != message:
        logger.info("多轮查询改写: %r -> %r", message, rewritten)
    return rewritten


async def _get_full_doc_text(document_id: str, current_user: User) -> str | None:
    """Retrieve ALL chunks for a document and reassemble full text.

    Task 6：Chroma 同步网络调用放入线程池，避免阻塞事件循环。
    """
    def _fetch_chunks() -> list:
        from app.services.chroma_service import get_all_chunks_by_doc_id

        _tenant = None if is_super_admin(current_user) else str(current_user.tenant_id)
        return get_all_chunks_by_doc_id(GOV_DOCUMENTS_COLLECTION, document_id, tenant_id=_tenant)

    try:
        chunks = await asyncio.get_running_loop().run_in_executor(None, _fetch_chunks)
        if not chunks:
            return None
        return "\n\n".join(chunks)
    except Exception as e:
        logger.warning("Failed to retrieve full doc text: %s", e)
        return None


async def _build_rag_context(document_id: str, query: str, n_chunks: int = 10, timeout: float = 120.0, api_base: str | None = None, api_key: str | None = None, model: str | None = None, current_user: User | None = None) -> str | None:
    """Search ChromaDB for relevant chunks (fallback).

    Task 6：embedding 与 Chroma 查询为同步网络调用，整体放入线程池执行，
    异常语义不变（失败降级直接对话）。
    """
    def _retrieve() -> str | None:
        from app.services.embedding_service import embed_query
        from app.services.chroma_service import query_chunks, tenant_where

        vec = embed_query(query, timeout=timeout, api_base=api_base, api_key=api_key or "", model=model)
        results = query_chunks(
            GOV_DOCUMENTS_COLLECTION,
            query_embedding=vec,
            n_results=n_chunks,
            where=tenant_where(current_user, {"doc_id": document_id}),
        )
        docs = results.get("documents", [[]])[0]
        if not docs:
            return None
        return "\n\n---\n\n".join(docs)

    try:
        return await asyncio.get_running_loop().run_in_executor(None, _retrieve)
    except Exception as e:
        logger.warning("RAG retrieval failed, falling back to direct chat: %s", e)
        return None


def _html_to_plain_text(html: str) -> str:
    """Quick HTML-to-text conversion for document context."""
    text = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", text).strip()


_CHUNK_ID_RE = re.compile(r"^(.+)_(\d+)$")


def _parse_chunk_seq(cid: str) -> int | None:
    """解析正文块 id "{article_id}_{i}" 的序号 i；标题块（_title）等非序号后缀返回 None。"""
    m = _CHUNK_ID_RE.match(cid or "")
    if not m:
        return None
    return int(m.group(2))


def _build_article_context(art: dict, neighbor_map: dict[str, str], expand: int, max_chars: int) -> str:
    """把一篇文章的命中块扩展为连续上下文窗口，并限制在字符预算内。

    相邻块扩展（small-to-big 的轻量实现）：
    - 每个命中块向前/向后各拉 expand 块，合并为连续窗口，弥补命中块被切断的上下文
    - 同篇多个命中块窗口相邻/重叠时合并去重，避免重复文本
    - 邻居块缺失（越界、文章重同步后块数变少）时跳过，窗口自然缩短
    - 预算控制：窗口按命中优先级（检索返回顺序）装填，装不下的整窗丢弃，单窗超限截断
    - max_chars <= 0 视为不限预算
    """
    sid = str(art["source_id"])
    if max_chars <= 0:
        max_chars = 2**31

    # 命中块序号 → 文本；标题块等无序号 id 作为独立兜底文本（不参与窗口合并）
    seq_text: dict[int, str] = {}
    seq_rank: dict[int, int] = {}
    fallback_texts: list[str] = []
    for rank, hit in enumerate(art["chunks"]):
        seq = _parse_chunk_seq(hit["id"])
        if seq is None:
            fallback_texts.append(hit["text"])
        elif seq not in seq_text:
            seq_text[seq] = hit["text"]
            # 记录首次命中序：检索返回顺序即相关度顺序
            seq_rank[seq] = rank

    # 每个命中块 → [start, end, rank] 区间（向前扩 expand、向后扩 expand、不越 0）
    # 区间按命中序号升序构建，相邻/重叠时合并（优先级取区间内最靠前的命中）
    ranges: list[list] = []
    for seq in sorted(seq_text):
        s, e = max(seq - expand, 0), seq + expand
        if ranges and s <= ranges[-1][1] + 1:
            ranges[-1][1] = max(ranges[-1][1], e)
            ranges[-1][2] = min(ranges[-1][2], seq_rank[seq])
        else:
            ranges.append([s, e, seq_rank[seq]])

    # 按区间拼窗口文本：命中块用检索返回的原文，邻居块从 neighbor_map 取
    windows: list[tuple[int, str]] = []
    for s, e, rank in ranges:
        parts = []
        for n in range(s, e + 1):
            if n in seq_text:
                parts.append(seq_text[n])
            else:
                t = neighbor_map.get(f"{sid}_{n}")
                if t:
                    parts.append(t)
        if parts:
            windows.append((rank, "\n".join(parts)))
    # 无序号命中块（如标题块）作为独立文本追加，优先级最低
    windows.extend((len(seq_text) + i, t) for i, t in enumerate(fallback_texts))

    # 预算控制：最相关窗口优先装填
    windows.sort(key=lambda w: w[0])
    out: list[str] = []
    used = 0
    for _rank, text in windows:
        if used >= max_chars:
            break
        remaining = max_chars - used
        if len(text) <= remaining:
            out.append(text)
            used += len(text)
        else:
            # 单窗超预算：截断保住最相关内容
            out.append(text[:remaining])
            used = max_chars
    if not out:
        # 兜底：窗口全空时退回命中块原文
        out = [c["text"] for c in art["chunks"]]
    return "\n".join(out)


async def _search_knowledge_base(
    query: str,
    user: User | None = None,
    timeout: float = 120.0,
    api_base: str = "",
    api_key: str = "",
    model: str = "",
    rerank_cfg=None,
):
    """在 knowledge_base 集合中语义检索相关文章，返回 (上下文文本, 参考文档列表)。

    可见范围（阶段3）：user 非空且非超管时按 vis_key $in 过滤，
    防 RAG 上下文泄露不可见文章。

    rerank_cfg：AIConfig（含 rerank_* 字段）。传入且 rerank_enabled=True 时，
    融合排序后的候选先送精排调座次再取前 top_k 篇（候选放宽至
    candidate_n，不足有多少排多少）；未配置/调用失败按原顺序降级。

    返回值：
        context_text: 拼接好的知识库上下文字符串，无结果时为空字符串
        references: [{id: int, title: str}, ...] 参考文档列表
    """
    # 从数据库读取知识库检索配置
    from app.services.kb_config import get_kb_config
    kb_cfg = await get_kb_config()
    kb_similarity_threshold = kb_cfg["kb_chat_similarity_threshold"]
    kb_relative_cutoff = kb_cfg["kb_chat_relative_cutoff"]
    # 相邻块扩展配置：每侧扩展块数（0 关闭）与单篇上下文预算
    kb_context_expand = kb_cfg["kb_chat_context_expand"]
    kb_context_max_chars = kb_cfg["kb_chat_context_max_chars"]
    # 混合检索配置（开关关闭时回退纯向量）
    hybrid_enabled = kb_cfg["kb_hybrid_search_enabled"]
    keyword_top_n = kb_cfg["kb_keyword_top_n"]
    rrf_k = kb_cfg["kb_rrf_k"]
    rrf_weights = [kb_cfg["kb_rrf_semantic_weight"], kb_cfg["kb_rrf_keyword_weight"]]
    # 时间新鲜度加权配置（RRF 融合后叠加）
    freshness_enabled = kb_cfg["kb_freshness_enabled"]
    freshness_weight = kb_cfg["kb_freshness_weight"]
    freshness_half_life = kb_cfg["kb_freshness_half_life_days"]

    try:
        from app.services.embedding_service import embed_query
        from app.services.chroma_service import query_chunks
        from app.core.deps import is_super_admin
        from app.services.visibility_service import (
            oversample_n,
            visibility_allowed_keys,
            visibility_where,
        )

        # 步骤①：向量化用户问题（Task 6：同步 embedding 调用放入线程池）
        loop = asyncio.get_running_loop()
        query_vec = await loop.run_in_executor(
            None,
            lambda: embed_query(query, timeout=timeout, api_base=api_base, api_key=api_key, model=model),
        )
        if not query_vec:
            return "", []

        # 可见范围过滤：超管不传 where；其余按 allowed vis_key 扁平 $in 过滤
        where_clause = None
        allowed_vis_keys = None
        if user is not None and not is_super_admin(user):
            from app.core.database import async_session

            async with async_session() as session:
                from app.services.visibility_service import get_visible_dept_ids

                dept_ids = await get_visible_dept_ids(session, user)
            allowed_vis_keys = visibility_allowed_keys(user, dept_ids)
            where_clause = visibility_where(allowed_vis_keys)

        # 步骤②：在 knowledge_base 集合中做余弦相似度检索
        # （Task 6：Chroma 同步查询放入线程池；超采参数需先在事件循环侧计算）
        _n_results = oversample_n(_KB_DEFAULT_SEARCH_CHUNKS) if where_clause else _KB_DEFAULT_SEARCH_CHUNKS
        semantic_coro = loop.run_in_executor(
            None,
            lambda: query_chunks(
                KB_COLLECTION,
                query_embedding=query_vec,
                n_results=_n_results,
                where=where_clause,
            ),
        )

        # 混合检索：语义路 + 关键词路两路并发召回
        # 关键词路 vis_key 与语义路同源同集合，防 RAG 上下文越权旁路；
        # 关键词路失败不阻断检索（内部捕获异常返回空列表，等效关闭）
        keyword_hits: list[dict] = []
        if hybrid_enabled:
            from app.services.retrieval.hybrid import dual_recall

            results, keyword_hits = await dual_recall(
                semantic_coro,
                query,
                allowed_vis_keys=allowed_vis_keys,
                keyword_top_n=keyword_top_n,
            )
        else:
            results = await semantic_coro
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        # Chroma 按请求顺序返回命中块 id（"{article_id}_{i}"），相邻块扩展依赖它推算邻居
        raw_ids = results.get("ids", [[]])[0]

        if not docs or not metas:
            # 语义路空结果不能直接判无结果：关键词路可能有命中（文号查询
            # 语义路常空），空结果只跳过语义聚合，继续走关键词路
            docs, metas, distances, raw_ids = [], [], [], []

        # 步骤③：语义路按 source_id 聚合去重，保留每篇文章的最高相似度
        # 相似度阈值只约束语义路候选（关键词路纯命中不受卡，见步骤③b）
        article_best: dict[str, dict] = {}
        for i, meta in enumerate(metas):
            sid = meta.get("source_id")
            if sid is None:
                continue
            dist = distances[i] if i < len(distances) else 1.0
            # 相似度阈值过滤：距离过大（不相似）则跳过
            if dist > kb_similarity_threshold:
                continue
            sid = str(sid)
            if sid not in article_best or dist < article_best[sid]["distance"]:
                article_best[sid] = {
                    "source_id": sid,
                    "title": meta.get("title", "未知文档"),
                    "distance": dist,
                    "chunks": [],
                }

        # 步骤③b：关键词路按文章聚合——最高块分定名次，命中块每篇暂存 2 个
        # 纯关键词命中的文章不经过语义阈值/相对截断，直接进入候选
        # （文号等精确字符查询是关键词路核心价值，不能被语义阈值架空）
        keyword_articles: dict[str, dict] = {}
        for h in keyword_hits:
            sid = str(h["article_id"])
            entry = keyword_articles.get(sid)
            if entry is None:
                entry = keyword_articles[sid] = {"score": 0.0, "chunks": []}
            entry["score"] = max(entry["score"], float(h.get("score", 0.0)))
            if len(entry["chunks"]) < 2:
                entry["chunks"].append({"id": h["chunk_id"], "text": h.get("content", ""), "distance": None})

        if not article_best and not keyword_articles:
            return "", []

        # 步骤④：收集每篇语义命中文章的命中块（只取最相关的 2 个）
        # 记录 id 供相邻块扩展推算邻居序号；hit_ids_all 汇总所有命中块 id，
        # 步骤⑤b 拉邻居时排除它们（命中块文本已在手，无需重复拉取）
        hit_ids_all: list[str] = []
        for i, meta in enumerate(metas):
            sid = str(meta.get("source_id"))
            if meta.get("source_id") is None or sid not in article_best:
                continue
            if len(article_best[sid]["chunks"]) < 2:
                article_best[sid]["chunks"].append({"id": raw_ids[i], "text": docs[i], "distance": distances[i]})
                hit_ids_all.append(raw_ids[i])

        # 步骤⑤a：语义路候选排序（距离升序）+ 相对截断（质量断崖截断），
        # 只作用于语义路候选；关键词路候选不参与判定也不受影响
        semantic_sorted = sorted(article_best.values(), key=lambda a: a["distance"])
        semantic_accepted: list[dict] = []
        if semantic_sorted:
            semantic_accepted.append(semantic_sorted[0])
            cutoff = semantic_sorted[0]["distance"] * kb_relative_cutoff
            for a in semantic_sorted[1:]:
                if a["distance"] > cutoff:
                    break
                semantic_accepted.append(a)

        # 步骤⑤b：确定最终顺序——混合开启且关键词路有命中时用 RRF 融合
        # （两路名次倒数求和，两路都靠前的综合排最前），否则纯语义距离序
        if hybrid_enabled and keyword_articles:
            from app.services.retrieval.hybrid import rrf_fuse

            semantic_ranked = [a["source_id"] for a in semantic_sorted]
            keyword_ranked = sorted(
                keyword_articles.keys(),
                key=lambda s: keyword_articles[s]["score"],
                reverse=True,
            )
            fused = rrf_fuse([semantic_ranked, keyword_ranked], k=rrf_k, weights=rrf_weights)
            # 候选集合 = 语义路截断后候选 ∪ 关键词路命中（纯关键词命中放行：
            # 被语义截断拦掉但关键词命中的文章仍可入选）
            candidate_ids = {a["source_id"] for a in semantic_accepted} | set(keyword_articles)
            # 时间新鲜度加权（开启时）：融合分上叠加发布日期加分再排序
            if freshness_enabled and candidate_ids:
                from datetime import date as _date

                from app.core.database import async_session
                from app.models.gov_article import GovArticle

                async with async_session() as session:
                    date_rows = await session.execute(
                        select(GovArticle.id, GovArticle.issue_date).where(GovArticle.id.in_(list(candidate_ids)))
                    )
                    date_map = {str(r[0]): r[1] for r in date_rows.all()}
                today = _date.today()
                from app.services.retrieval.hybrid import freshness_bonus

                ordered_ids = sorted(
                    candidate_ids,
                    key=lambda s: fused.get(s, 0.0) + freshness_bonus(date_map.get(s), today, freshness_weight, freshness_half_life),
                    reverse=True,
                )
            else:
                ordered_ids = sorted(candidate_ids, key=lambda s: fused.get(s, 0.0), reverse=True)
        else:
            ordered_ids = [a["source_id"] for a in semantic_accepted]

        # 步骤⑤c：合并两路条目——语义条目保留并并入关键词命中块（按块 id
        # 去重，块 id 与 Chroma 同格式，相邻块扩展天然兼容）；纯关键词文章
        # 新建条目（distance 置 None 表示无语义分）
        final_articles: dict[str, dict] = {a["source_id"]: a for a in semantic_accepted}
        for sid, kw in keyword_articles.items():
            target = final_articles.get(sid)
            if target is None:
                final_articles[sid] = {
                    "source_id": sid,
                    "title": "",
                    "distance": None,
                    "chunks": list(kw["chunks"]),
                }
                hit_ids_all.extend(c["id"] for c in kw["chunks"])
            else:
                existing_ids = {c["id"] for c in target["chunks"]}
                for c in kw["chunks"]:
                    if c["id"] not in existing_ids:
                        target["chunks"].append(c)
                        existing_ids.add(c["id"])
                        hit_ids_all.append(c["id"])

        # 纯关键词文章标题补齐：kb_chunk 表不存文章标题，批量查 PG 取
        missing_titles = [sid for sid, a in final_articles.items() if not a["title"]]
        if missing_titles:
            from app.core.database import async_session
            from app.models.gov_article import GovArticle

            async with async_session() as session:
                rows = await session.execute(
                    select(GovArticle.id, GovArticle.title).where(GovArticle.id.in_(missing_titles))
                )
                id_to_title = {str(r[0]): r[1] or "未知文档" for r in rows.all()}
            for sid in missing_titles:
                final_articles[sid]["title"] = id_to_title.get(sid, "未知文档")

        # 步骤⑤d：rerank 精排——候选放宽至 candidate_n 篇送精排调座次，再取前 top_k。
        # 未配置/未激活（rerank_enabled=False）不触发；调用失败/超时在
        # safe_rerank 内部记 warning 后返回 None，此处按原顺序降级（行为与现状一致）
        if rerank_cfg is not None and getattr(rerank_cfg, "rerank_enabled", False):
            from app.services.retrieval.rerank import safe_rerank

            # 候选放宽：精排开启时从默认 5 篇放宽至 candidate_n（不足有多少排多少）
            candidate_limit = max(int(getattr(rerank_cfg, "rerank_candidate_n", 40) or 0), 1)
            candidates = [final_articles[sid] for sid in ordered_ids[:candidate_limit]]
            # 每篇只送第 1 命中块参与精排：精排输入有 300 字截断（rerank.py），
            # 标题+第 1 块已占满预算，第 2 块本就进不了打分输入，砍掉可让精排
            # 文档数减半（80→40 条），CPU 环境耗时随之减半，且不损失打分信息
            per_article_blocks = [a["chunks"][:1] for a in candidates]
            # 精排输入文本 = 标题 + 命中块文本（标题权重交由 rerank 模型自行判断）
            rerank_docs = [
                f"{a['title']}\n{c['text']}" for a, blocks in zip(candidates, per_article_blocks) for c in blocks
            ]
            if rerank_docs:
                scores = await safe_rerank(query, rerank_docs, cfg=rerank_cfg)
                if scores:
                    # 块级打分映射回文章：取每篇最高块分作为文章代表分重排
                    block_owner = [(ai, ci) for ai, blocks in enumerate(per_article_blocks) for ci in range(len(blocks))]
                    article_best_score: dict[int, float] = {}
                    for s in scores:
                        if s["index"] < len(block_owner):
                            ai, _ci = block_owner[s["index"]]
                            article_best_score[ai] = max(
                                article_best_score.get(ai, float("-inf")), s["relevance_score"]
                            )
                    # 有打分的文章按分排序，无打分的（精排截断）按原顺序补齐
                    scored_idx = sorted(article_best_score, key=lambda ai: article_best_score[ai], reverse=True)
                    seen_ai = set(scored_idx)
                    rest_idx = [ai for ai in range(len(candidates)) if ai not in seen_ai]
                    candidates = [candidates[ai] for ai in scored_idx + rest_idx]
                    # 仅在拿到打分时才重写排序，避免候选截断影响后续取 top_k
                    ordered_ids = [a["source_id"] for a in candidates]

        # 按融合顺序取 top N 文章进入上下文
        rerank_on = rerank_cfg is not None and getattr(rerank_cfg, "rerank_enabled", False)
        top_n = rerank_cfg.rerank_top_k if rerank_on else _KB_DEFAULT_TOP_ARTICLES
        sorted_articles = [final_articles[sid] for sid in ordered_ids[:top_n]]

        # 步骤⑤b：相邻块扩展——批量拉取每篇命中块的前后邻居块
        # expand=0 或所有命中块都无序号（如纯标题命中）时跳过，上下文退回原命中块
        neighbor_map: dict[str, str] = {}
        if kb_context_expand > 0:
            wanted: set[str] = set()
            for art in sorted_articles:
                sid = str(art["source_id"])
                for hit in art["chunks"]:
                    seq = _parse_chunk_seq(hit["id"])
                    # 序号 < expand 时窗口截到 0，避免推算出负数 id
                    if seq is not None:
                        for n in range(max(seq - kb_context_expand, 0), seq + kb_context_expand + 1):
                            wanted.add(f"{sid}_{n}")
            # 命中块本身已在检索结果中，不必重复拉取
            wanted -= set(hit_ids_all)
            if wanted:
                from app.services.chroma_service import get_chunks_by_ids

                fetched = await loop.run_in_executor(
                    None, lambda: get_chunks_by_ids(KB_COLLECTION, list(wanted))
                )
                neighbor_map = fetched

        # 步骤⑥：构建上下文字符串和 references 列表
        # 每篇用相邻块扩展拼成连续上下文窗口（预算 kb_chat_context_max_chars），
        # 扩展关闭（expand=0）时窗口即为命中块本身，行为与旧版一致
        context_parts: list[str] = []
        references: list[dict] = []
        for art in sorted_articles:
            art_context = _build_article_context(
                art, neighbor_map, kb_context_expand, kb_context_max_chars
            )
            context_parts.append(f"--- 文档：{art['title']} ---\n" + art_context)
            # 引用核验：附第 1 命中块片段（两行截断由前端做）与相似度
            # （distance 为余弦距离，None 表示纯关键词命中、无语义分）
            # text 取 or "" 兜底：Chroma 文档缺失时返回 None，len(None) 会抛错
            first_chunk = (art["chunks"][0].get("text") or "") if art["chunks"] else ""
            first_dist = art["chunks"][0].get("distance") if art["chunks"] else None
            references.append({
                "id": art["source_id"],
                "title": art["title"],
                "snippet": (first_chunk[:120] + "…") if len(first_chunk) > 120 else first_chunk,
                "similarity": round(1 - first_dist, 2) if first_dist is not None else None,
            })

        context_text = "\n\n".join(context_parts)
        return context_text, references

    except Exception as e:
        logger.warning("knowledge_base 语义检索失败，降级为直接回答: %s", e)
        return "", []


@router.get("/models")
async def list_models(current_user: User = Depends(require_permission(KNOWLEDGE_USE))):
    cfg = await get_ai_config(current_user.tenant_id)
    service = OllamaService(
        api_base=cfg.api_base, api_key=cfg.api_key, default_model=cfg.model,
        timeout_chat=cfg.timeout_chat, timeout_stream=cfg.timeout_stream,
        timeout_models=cfg.timeout_chat,
    )
    return await service.get_available_models()


@router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(KNOWLEDGE_USE)),
    # 体验版 AI 配额挂点：问答是真实的 LLM 调用，每次计入「ai」额度。
    # 会话 CRUD 不在此列（chat 路由已无 router 级配额），浏览/改名/删除永不计数。
    _quota: None = Depends(enforce_trial_quota("ai")),
):
    cfg = await get_ai_config(current_user.tenant_id)
    service = OllamaService(
        api_base=cfg.api_base, api_key=cfg.api_key, default_model=cfg.model,
        timeout_chat=cfg.timeout_chat, timeout_stream=cfg.timeout_stream,
        timeout_models=cfg.timeout_chat,
    )

    # ① 知识库语义检索 + 用户文档上下文构建
    kb_context = ""
    article_references: list[dict] = []

    # ①a 多轮对话查询改写：追问句（如「那第二篇讲了什么」）结合历史改写成完整查询再检索；
    # 改写结果仅用于检索，最终回答仍基于原句 + 完整历史，用户观感不变
    search_query = body.message
    if _should_rewrite_query(body.message, body.history):
        search_query = await _rewrite_query(body.message, body.history, cfg)

    # 知识库语义检索（直接 await，因为 _search_knowledge_base 现在是 async）
    kb_context, article_references = await _search_knowledge_base(
        search_query,
        user=current_user,
        timeout=cfg.timeout_embedding,
        api_base=cfg.embedding_api_base,
        api_key=cfg.embedding_api_key,
        model=cfg.embedding_model,
        rerank_cfg=cfg,
    )

    # ② 构建用户文档上下文（同时进行）
    context_parts: list[str] = []
    doc_title = ""

    # Uploaded doc — full text
    if body.document_id:
        full_text = await _get_full_doc_text(str(body.document_id), current_user)
        if full_text:
            try:
                ud_stmt = select(UploadedDoc).where(UploadedDoc.id == body.document_id)
                ud_cond = tenant_scope(UploadedDoc, current_user)
                if ud_cond is not None:
                    ud_stmt = ud_stmt.where(ud_cond)
                doc = (await db.execute(ud_stmt)).scalar_one_or_none()
                if doc:
                    doc_title = doc.title
            except Exception:
                pass
            label = f"参考文档：{doc_title}" if doc_title else "参考文档"
            context_parts.append(f"【{label}（完整内容）】\n{full_text}")
        else:
            rag_ctx = await _build_rag_context(str(body.document_id), search_query, timeout=cfg.timeout_embedding, api_base=cfg.embedding_api_base, api_key=cfg.embedding_api_key, model=cfg.embedding_model, current_user=current_user)
            if rag_ctx:
                context_parts.append(f"【参考文档（检索结果）】\n{rag_ctx}")

    # Editor doc — full content
    if body.editor_doc_id:
        d_stmt = select(Document).where(Document.id == body.editor_doc_id)
        d_cond = tenant_scope(Document, current_user)
        if d_cond is not None:
            d_stmt = d_stmt.where(d_cond)
        doc = (await db.execute(d_stmt)).scalar_one_or_none()
        if doc and doc.content_html:
            plain = _html_to_plain_text(doc.content_html)
            if plain:
                context_parts.append(f"【参考文档：{doc.title}】\n{plain}")
                doc_title = doc.title

    # ④ 拼接最终的上下文：知识库上下文 → 用户文档上下文 → 用户问题
    if kb_context:
        context_parts.insert(
            0,
            "【知识库参考文档】\n请基于以下知识库参考文档内容回答用户问题。"
            "如果参考文档与问题无关，请忽略并基于你的知识回答。\n\n" + kb_context,
        )

    if context_parts:
        user_content = "\n\n".join(context_parts) + f"\n\n【用户问题】\n{body.message}"
    else:
        user_content = body.message

    # Build messages array with history
    from app.services.prompt_service import get_prompt_content
    system_prompt = await get_prompt_content("ai_chat_system", _DEFAULT_CHAT_SYSTEM_PROMPT)
    messages = [{"role": "system", "content": system_prompt}]

    if body.history and len(body.history) > 0:
        # Trim history to last N turns
        history = body.history[-MAX_HISTORY_TURNS:]
        for m in history:
            messages.append({"role": m.role, "content": m.content})

        # 若有新的上下文（知识库或用户文档），始终发送完整的 user_content，
        # 因为本轮新检索的知识库文档可能与上一轮不同
        if context_parts:
            messages.append({"role": "user", "content": user_content})
        else:
            messages.append({"role": "user", "content": body.message})
    else:
        messages.append({"role": "user", "content": user_content})

    # Handle session: get or create
    session_id = body.session_id
    chat_session = None
    if session_id:
        stmt = select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id,
        )
        cond = tenant_scope(ChatSession, current_user)
        if cond is not None:
            stmt = stmt.where(cond)
        result = await db.execute(stmt)
        chat_session = result.scalar_one_or_none()

    if not chat_session:
        chat_session = ChatSession(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            session_type="qa",
            title=body.message[:50] if body.message else None,
        )
        db.add(chat_session)
        await db.commit()
        await db.refresh(chat_session)
        session_id = str(chat_session.id)

    # Save user message (立即提交，确保流被打断时问题已入库)
    user_msg = ChatMessage(
        session_id=chat_session.id,
        role="user",
        content=body.message,
    )
    db.add(user_msg)
    await db.commit()

    # Collect full response to save after streaming
    collected_content = []
    final_session_id = str(chat_session.id)
    # 引用文档列表（在 closure 中捕获，流结束后推送）
    refs_to_push = article_references

    # 创建操作记录（用于统计）
    import time as _time
    _start_time = _time.time()
    op_record = OperationRecord(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        op_type="chat",
        input_summary=body.message[:200],
    )
    db.add(op_record)
    await db.commit()
    await db.refresh(op_record)
    _op_record_id = op_record.id

    async def _sse_generator(stream: AsyncIterator[str]) -> AsyncIterator[str]:
        try:
            async for chunk in stream:
                collected_content.append(chunk)
                data = json.dumps(
                    {"choices": [{"delta": {"content": chunk}}], "session_id": final_session_id},
                    ensure_ascii=False,
                )
                yield f"data: {data}\n\n"
        except Exception as e:
            # 上游网关连接失败发生在 200 流内部：以 SSE 错误事件透出真实原因。
            # 不捕的话前端只能看到连接被掐断，无从分辨配额、配置还是网络问题。
            logger.warning("chat stream upstream failed: %s", e)
            err = json.dumps(
                {"type": "error", "detail": f"AI 服务连接失败：{e}"},
                ensure_ascii=False,
            )
            yield f"data: {err}\n\n"
            yield "data: [DONE]\n\n"
            return

        # 推送参考文档列表（在 [DONE] 之前）
        ref_data = json.dumps(
            {"type": "references", "articles": refs_to_push},
            ensure_ascii=False,
        )
        yield f"data: {ref_data}\n\n"

        # 正常完成 - 保存完整回答
        full_content = "".join(collected_content)
        assistant_msg = ChatMessage(
            session_id=chat_session.id,
            role="assistant",
            content=full_content,
            metadata_={"references": refs_to_push} if refs_to_push else None,
        )
        db.add(assistant_msg)

        # 更新操作记录：耗时 + token
        duration = _time.time() - _start_time
        rec = await db.get(OperationRecord, _op_record_id)
        if rec:
            meta = rec.metadata_ or {}
            meta["duration_seconds"] = round(duration, 2)
            if usage_container.get("usage"):
                meta["token_usage"] = usage_container["usage"]
            if usage_container.get("model"):
                meta["model_name"] = usage_container["model"]
            rec.metadata_ = meta

        await db.commit()
        yield "data: [DONE]\n\n"

    usage_container: dict = {}
    _p = resolve_scene_params(cfg, "chat")
    stream = service.stream_completion(
        messages, model=body.model, usage_container=usage_container,
        temperature=_p["temperature"], top_p=_p["top_p"],
        options={"num_ctx": _p["num_ctx"], "num_predict": _p["num_predict"]},
    )
    return StreamingResponse(
        _sse_generator(stream),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
