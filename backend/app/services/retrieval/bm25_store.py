"""kb_chunk 分块表读写 + 关键词路检索（混合检索方案 B）。

设计要点：
1. 写入：replace_article_chunks 整篇覆盖（先删后插），与 Chroma 同步链路的
   「upsert + 清残留」对齐，文章重同步后块数变化不会留脏行；
2. 删除：delete_article_chunks 按 article_id 清行，挂在现有 Chroma 删除入口；
3. 检索：keyword_search 查询分词（含停用词过滤 + 同义词扩展）→ PG 按
   词条倒排命中 + vis_key 下推捞候选 → 真 BM25 打分（IDF 稀有度 +
   词频饱和 + 块长归一）→ top-N。
   召回粗排即可，精度交给下游 RRF 融合与后续精排；
4. vis_key 必须在 SQL 层下推过滤（与语义路同源同钥匙），防止关键词路
   成为越权旁路。
"""

from __future__ import annotations

import logging
import math
import time

from sqlalchemy import delete, select, text

from app.core.database import async_session
from app.models.kb_chunk import KbChunk
from app.services.retrieval.tokenizer import (
    expand_synonyms,
    refresh_wordlist_async,
    tokenize_for_index,
    tokenize_query,
)

logger = logging.getLogger(__name__)

# 单次候选捞取上限（应用层打分前的 SQL 行数上限，防御性兜底；
# 正常查询词条数远小于此值，命中行由 GIN 索引定位）
_CANDIDATE_LIMIT = 2000

# BM25 参数（Robertson 经验值，业界默认）：k1 控制词频饱和速度，
# b 控制块长归一强度。不作为运行配置暴露——调参收益远小于
# 停用词/同义词表的维护
_BM25_K1 = 1.5
_BM25_B = 0.75

# BM25 之上的场景加权：
# 文号词条命中（精确字符匹配，关键词路核心价值）远强于普通词——
# BM25 的 IDF 已天然抬升稀有文号，但查询同时含文号+普通词时仍需
# 显式优先文号命中的块，保留强加权
_DOC_NUMBER_WEIGHT = 10.0
# 同义词命中的可信度低于原词命中（词表是人工/半自动维护，可能有偏），
# 打折计分防止同义词命中淹没原词命中
_SYNONYM_WEIGHT = 0.5
# 标题块加权：标题命中的文章相关性先验更高（BM25 的长度归一已部分
# 偏向短标题块，这里是文章级先验，二者叠加不冲突）
_TITLE_BOOST = 1.5

# ── 语料统计缓存 ──
# BM25 需要 N（总块数）与 avgdl（平均块词条数）做 IDF 和长度归一。
# 全表聚合成本较高，进程内缓存 + TTL 过期后重算：文章同步带来的统计
# 漂移在 TTL 窗口后自愈，检索场景可接受。多 worker 部署各进程独立
# 缓存，各自过期重算，口径一致。
_STATS_TTL_SECONDS = 600.0
_corpus_stats: dict = {"expires_at": 0.0, "n": 0, "avgdl": 1.0}


async def _get_corpus_stats(session) -> tuple[int, float]:
    """取语料统计 (总块数 N, 平均块词条数 avgdl)，带 TTL 缓存。

    查询失败时返回缓存值或安全兜底（N=1/avgdl=1，退化为弱 IDF +
    无长度归一），不阻断检索主流程。
    """
    now = time.monotonic()
    if now < _corpus_stats["expires_at"]:
        return _corpus_stats["n"], _corpus_stats["avgdl"]
    try:
        row = (
            await session.execute(
                text(
                    "SELECT count(*), COALESCE(AVG(array_length(string_to_array(tokens, ' '), 1)), 1.0) "
                    "FROM kb_chunk"
                )
            )
        ).one()
        n = max(int(row[0] or 0), 1)
        avgdl = float(row[1] or 1.0)
        if avgdl <= 0:
            avgdl = 1.0
    except Exception as e:
        # 统计失败不阻断检索：用旧缓存值（首次失败则为安全兜底值）
        logger.warning("BM25 corpus stats query failed, use cached: %s", e)
        return _corpus_stats["n"], _corpus_stats["avgdl"]
    _corpus_stats.update({"expires_at": now + _STATS_TTL_SECONDS, "n": n, "avgdl": avgdl})
    return n, avgdl


async def _fetch_doc_frequency(session, terms: list[str]) -> dict[str, int]:
    """一次 UNION ALL 查全部查询词条的块级文档频率 df（词条 → 包含它的块数）。

    df 是 IDF 的原料：稀有词（全库少数块包含）IDF 高，常见词 IDF 趋近 0。
    单独一条 count 走 GIN 索引很快，但逐词条往返有网络延迟，合并成
    一条 SQL 一次拿全。
    """
    if not terms:
        return {}
    selects: list[str] = []
    params: dict = {}
    for i, t in enumerate(terms):
        # SELECT 投影与 WHERE 用不同参数名（同名参数在同条 SQL 出现两次
        # 在部分驱动下不兼容），值相同
        selects.append(
            f"SELECT :s{i} AS term, count(*) AS df FROM kb_chunk "
            f"WHERE to_tsvector('simple', kb_chunk.tokens) @@ plainto_tsquery('simple', :t{i})"
        )
        params[f"s{i}"] = t
        params[f"t{i}"] = t
    result = await session.execute(text(" UNION ALL ".join(selects)), params)
    return {str(r[0]): int(r[1] or 0) for r in result.all()}


async def replace_article_chunks(
    article_id: str,
    vis_key: str,
    body_chunks: list[str],
    title: str | None = None,
) -> None:
    """整篇覆盖写入分块表：先删旧行，再插标题块 + 正文块。

    与 Chroma 侧 chunk id 同格式：正文 "{article_id}_{i}"、标题 "{article_id}_title"，
    融合去重与相邻块扩展按 id 对齐。

    Args:
        article_id: 文章 ID
        vis_key: 可见范围键（compute_vis_key 计算，与 Chroma metadata 同源）
        body_chunks: 正文块列表（与写入 Chroma 的 documents 同一份）
        title: 标题文本；空/None 时标题块不写（对齐 Chroma 行为）
    """
    rows: list[KbChunk] = []

    # 词表对账（DB 自定义词/停用词更新后，重切分/新写入用最新词表）
    await refresh_wordlist_async()

    # 标题块：标题单独成行（对应 Chroma 的 {id}_title 向量），文号多在标题，
    # 是关键词路命中率最高的目标
    title_text = (title or "").strip()
    if title_text:
        rows.append(
            KbChunk(
                id=f"{article_id}_title",
                article_id=article_id,
                chunk_type="title",
                chunk_seq=None,
                content=title_text,
                tokens=tokenize_for_index(title_text),
                vis_key=vis_key,
            )
        )

    # 正文块：id 序号与 Chroma 一致（"{article_id}_{i}"）
    for i, chunk in enumerate(body_chunks):
        if not chunk or not chunk.strip():
            continue
        rows.append(
            KbChunk(
                id=f"{article_id}_{i}",
                article_id=article_id,
                chunk_type="body",
                chunk_seq=i,
                content=chunk,
                tokens=tokenize_for_index(chunk),
                vis_key=vis_key,
            )
        )

    async with async_session() as session:
        # 先删旧行（文章重同步后块数可能变少，残留行会成为搜索脏数据）
        await session.execute(
            delete(KbChunk).where(KbChunk.article_id == article_id)
        )
        if rows:
            session.add_all(rows)
        await session.commit()


async def delete_article_chunks(article_id: str) -> None:
    """按文章 ID 清空分块行（挂在现有 Chroma 删除入口，PG 行随 Chroma 增删）。"""
    async with async_session() as session:
        await session.execute(
            delete(KbChunk).where(KbChunk.article_id == article_id)
        )
        await session.commit()


async def keyword_search(
    query: str,
    allowed_vis_keys: list[str] | None,
    top_n: int = 30,
    title_only: bool = False,
) -> list[dict]:
    """关键词路检索：查询分词 → PG 倒排命中 + vis_key 下推 → 真 BM25 打分。

    Args:
        query: 检索查询（已改写）
        allowed_vis_keys: 允许的 vis_key 列表；None 表示不过滤（超管），
            必须由调用方保证语义——普通用户传 visibility_allowed_keys 结果
        top_n: 返回条数（默认 30，精度交给 RRF 融合与后续精排）
        title_only: True 时仅标题块参与（对应语义路 search_mode == 'title'）

    Returns:
        [{chunk_id, article_id, chunk_type, content, score}, ...]
        按 score 降序，最多 top_n 条；查询无有效词条时返回空列表
    """
    # 词表对账（TTL 内零 DB 开销；词表有变时本次检索即用新词表）
    await refresh_wordlist_async()
    terms, doc_numbers = tokenize_query(query)
    # 同义词扩展：{原词: [同义词...]}，仅打分侧使用（高亮仍用原词）
    synonym_map = expand_synonyms(terms)
    # 同义词整串按索引侧同一套分词切成 token 组：多字同义词（如
    # 「乡村振兴」）在索引侧被 jieba 切成「乡村/振兴」两个 token 存储，
    # 整串词条匹配永远无法命中；按 token 组处理，打分时组内全部 token
    # 都命中才算同义词命中（近似短语匹配，防止只含「乡村」不含「振兴」
    # 的块被误判为同义词命中）
    synonym_groups: list[list[str]] = []
    # 组级去重：不同原词扩展出完全相同的同义词（自定义词表可能出现）
    # 时只保留一组，避免打分循环重复计分
    seen_groups: set[tuple[str, ...]] = set()
    for syns in synonym_map.values():
        for s in dict.fromkeys(syns):
            group = tokenize_for_index(s).split()
            if group and tuple(group) not in seen_groups:
                seen_groups.add(tuple(group))
                synonym_groups.append(group)
    # 捞取词表只放普通词与文号：同义词 token 不展开进 OR 链——
    # 拆散进 OR 会让常见单 token 的全部命中块灌进候选集，超 LIMIT
    # 截断把稀有词的块挤出去；同义词靠下方独立 AND 组条件捞取
    all_terms = list(dict.fromkeys(terms + doc_numbers))
    if not all_terms and not synonym_groups:
        return []

    try:
        async with async_session() as session:
            # 语料统计（N / avgdl）与词条文档频率（df）：BM25 打分原料。
            # df 统计词表包含同义词 token（打分侧 IDF 要用），但捞取
            # OR 链只放普通词与文号——两个词表职责不同，不能混用
            n_chunks, avgdl = await _get_corpus_stats(session)
            df_terms = list(
                dict.fromkeys(all_terms + [tk for g in synonym_groups for tk in g])
            )
            df_map = await _fetch_doc_frequency(session, df_terms)

            # SQL：GIN 索引倒排命中 + vis_key 下推 + chunk_type 过滤，
            # 捞候选行回应用层打分。命中条件：普通词/文号之间 OR；
            # 同义词组内 token AND（组内全命中才捞，与打分口径一致），
            # 组间再 OR
            tsq_parts: list[str] = [
                f"plainto_tsquery('simple', :t{i})" for i in range(len(all_terms))
            ]
            params: dict = {f"t{i}": t for i, t in enumerate(all_terms)}
            synonym_ands: list[str] = []
            for gi, group in enumerate(synonym_groups):
                # 参数名 s{组号}_{token序号}，与普通词条 t{i} 命名空间隔离
                ph = []
                for j, tok in enumerate(group):
                    pname = f"s{gi}_{j}"
                    params[pname] = tok
                    ph.append(f"plainto_tsquery('simple', :{pname})")
                synonym_ands.append(" && ".join(ph))
            tsq = " || ".join(tsq_parts + synonym_ands)
            sql = (
                select(
                    KbChunk.id,
                    KbChunk.article_id,
                    KbChunk.chunk_type,
                    KbChunk.content,
                    KbChunk.tokens,
                )
                .where(
                    text(f"to_tsvector('simple', kb_chunk.tokens) @@ ({tsq})"),
                    KbChunk.vis_key.in_(allowed_vis_keys) if allowed_vis_keys else text("TRUE"),
                )
                # 确定性排序：命中超 LIMIT 时截断可复现（同一查询两次结果一致），
                # 避免无排序时按物理存储顺序截断、随机丢弃高分候选
                .order_by(KbChunk.id)
                .limit(_CANDIDATE_LIMIT)
            )
            if title_only:
                sql = sql.where(KbChunk.chunk_type == "title")

            result = await session.execute(sql, params)
            rows = result.all()
    except Exception as e:
        # 关键词路失败不阻断检索：返回空列表，语义路照常工作
        logger.warning("Keyword search failed, skip keyword path: %s", e)
        return []

    if not rows:
        return []

    # 预计算 IDF：ln(1 + (N - df + 0.5) / (df + 0.5))，df=0（候选集外
    # 全库无此词，理论上仅同义词表新词会出现）时 IDF 达到最大值，
    # 稀有词天然高权重、常见词（df 接近 N）权重趋近 0
    def _idf(term: str) -> float:
        df = df_map.get(term, 0)
        return math.log(1.0 + (n_chunks - df + 0.5) / (df + 0.5))

    # 打分词条 → (词条, IDF, 场景权重) 两类语义：
    # - 普通词 / 文号：块命中该词本身，分别按 1.0 / 文号强加权计分
    # - 同义词：组内 token 全命中时按打折权重计分（见下方打分循环）
    # （原词与同义词各自独立计分，不会重复——它们是不同的词条，
    #   一个块同时含两词时各按各自权重贡献，语义合理）
    scored_terms: list[tuple[str, float, float]] = []
    for t in terms:
        scored_terms.append((t, _idf(t), 1.0))
    for dn in doc_numbers:
        scored_terms.append((dn, _idf(dn), _DOC_NUMBER_WEIGHT))
    # 同义词整串本身不进 scored_terms：多字同义词整串在索引侧被切碎，
    # 永远打不中，靠 token 组在打分循环里单独处理
    # 按词条去重取最大权重：不同原词扩展出同一同义词 token（自定义词表
    # 可能出现）时避免同词条重复计分
    merged: dict[str, tuple[str, float, float]] = {}
    for term, idf, weight in scored_terms:
        if term not in merged or weight > merged[term][2]:
            merged[term] = (term, idf, weight)
    scored_terms = list(merged.values())
    # 同义词 token 组 IDF：取组内 token 的最小 IDF（最稀有成分代表该组
    # 的区分度）；组不因与查询词重叠而削减——若削减成单 token 残组（如
    # 搜「环保」时组 [生态，环保] 剩 [生态]），只含「生态」的块会被误判
    # 为同义词命中，而常见 token（生态 df=98/663）会拉回大量伪命中
    synonym_groups_scored: list[tuple[list[str], float]] = []
    for group in synonym_groups:
        synonym_groups_scored.append((group, min(_idf(tk) for tk in group)))

    # 应用层打分：标准 BM25 公式
    # score(D) = Σ IDF(t) × 权重(t) × tf·(k1+1) / (tf + k1·(1-b+b·|D|/avgdl))
    scored: list[dict] = []
    for row in rows:
        chunk_tokens = (row.tokens or "").split()
        if not chunk_tokens:
            continue
        token_freq: dict[str, int] = {}
        for tk in chunk_tokens:
            token_freq[tk] = token_freq.get(tk, 0) + 1
        dl = len(chunk_tokens)
        # 块长归一因子：块越长因子越大，同 tf 下得分被压得越低
        norm = _BM25_K1 * (1.0 - _BM25_B + _BM25_B * dl / avgdl)
        score = 0.0
        for term, idf, weight in scored_terms:
            tf = token_freq.get(term, 0)
            if tf <= 0:
                continue
            score += idf * weight * (tf * (_BM25_K1 + 1.0)) / (tf + norm)
        # 同义词 token 组：组内全部 token 都命中该块才计分（近似短语
        # 匹配）；tf 取组内 token 的最小词频（最保守估计，避免高频单
        # token 抬高整组得分），按打折权重计一次
        for group_tokens, group_idf in synonym_groups_scored:
            tfs = [token_freq.get(tk, 0) for tk in group_tokens]
            if min(tfs) <= 0:
                continue
            tf = min(tfs)
            score += group_idf * _SYNONYM_WEIGHT * (tf * (_BM25_K1 + 1.0)) / (tf + norm)
        if score <= 0:
            continue
        # 标题块加权：标题命中的文章相关性先验更高
        if row.chunk_type == "title":
            score *= _TITLE_BOOST
        scored.append(
            {
                "chunk_id": row.id,
                "article_id": row.article_id,
                "chunk_type": row.chunk_type,
                "content": row.content,
                "score": round(score, 6),
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_n]
