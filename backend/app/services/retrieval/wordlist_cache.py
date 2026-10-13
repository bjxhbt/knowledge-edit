"""检索词典进程内缓存：版本化懒加载 + 定期对版本号自动失效。

背景（多 worker 部署）：停用词/同义词/自定义词存在 PG 的 kb_wordlist 表，
检索链路每次分词都要读词表，不能每词一查；进程内缓存后，管理页保存
只 bump 了本 worker 的版本号，其他 worker 需要自行发现词表已变。

方案（双保险）：
1. 本 worker 写操作 → bump_wordlist_version() 直接清缓存（立即生效）；
2. 所有 worker 的缓存带 TTL（60 秒）：过期后重查一次 DB 的
   max(updated_at) 作为全局版本号，与内存版本号不同则重载词表。
   DB 写入必然推高 max(updated_at)，因此任何 worker 最迟 60 秒内
   感知变更；版本号相同时只花一条极轻的聚合查询。

词表加载失败（DB 抖动等）时退回内置表，不阻断检索主流程。
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

from sqlalchemy import func, select

from app.core.database import async_session
from app.models.kb_wordlist import KbWordlist

logger = logging.getLogger(__name__)

# 缓存 TTL：超过后下一词调用时对一次 DB 版本号（秒）
_CHECK_INTERVAL_SECONDS = 60.0

# 进程内缓存状态（多 worker 各自一份）
_cache_lock = asyncio.Lock()
_cache: dict = {
    "loaded_at": 0.0,        # 上次完整加载时间
    "db_version": None,      # 上次加载时的 DB 版本号（max(updated_at)）
    "db_ok": False,          # DB 词表是否成功加载过（False=内置+txt 兜底）
    "stopwords": set(),      # 停用词全集（DB 权威内容）
    "synonyms": {},          # 同义词映射 {词: [同义词...]}（DB 权威内容）
    "userdict": [],          # jieba 自定义词 [(term, freq, pos)]
}


def bump_wordlist_version() -> None:
    """写操作后调用：清空本进程缓存时间戳与版本号，下次分词时强制重载。

    只影响本 worker；其他 worker 靠 TTL 到期对版本号自愈（见模块 docstring）。
    db_version 一并清空：若只清 loaded_at，TTL 窗口内对版本号会因
    db_version 仍等于 DB 当前值而误判「未变」，绕过重载。
    """
    _cache["loaded_at"] = 0.0
    _cache["db_version"] = None


async def _fetch_db_version() -> float | None:
    """查 DB 全局版本号：max(updated_at) 的 epoch 秒。表空/查询失败返回 None。"""
    try:
        async with async_session() as session:
            row = await session.execute(select(func.max(KbWordlist.updated_at)))
            latest = row.scalar()
            return latest.timestamp() if latest is not None else 0.0
    except Exception as e:
        logger.warning("查询词表版本号失败，沿用缓存: %s", e)
        return None


async def _load_from_db() -> None:
    """从 kb_wordlist 全量加载三类词表进缓存。失败退回空自定义集（内置表兜底）。"""
    try:
        async with async_session() as session:
            rows = await session.execute(select(KbWordlist))
            words = rows.scalars().all()
    except Exception as e:
        logger.warning("加载检索词典失败，退回内置词表: %s", e)
        # 加载失败不翻转 db_ok：tokenizer 继续用内置+文件兜底，避免
        # DB 抖动时把进程内权威词表替换成空集
        return

    stopwords: set[str] = set()
    synonyms: dict[str, list[str]] = {}
    userdict: list[tuple[str, int | None, str | None]] = []
    # 同义词先按组聚合再展开成双向映射
    syn_groups: dict[str, list[str]] = {}
    for w in words:
        if w.type == "stopword":
            stopwords.add(w.term)
        elif w.type == "synonym" and w.group_id:
            syn_groups.setdefault(w.group_id, []).append(w.term)
        elif w.type == "userdict":
            userdict.append((w.term, w.freq, w.pos))
    for gid, terms in syn_groups.items():
        # 组内至少两词才构成同义关系（单个词的残组跳过）
        if len(terms) < 2:
            continue
        for t in terms:
            others = [x for x in terms if x != t]
            merged = list(dict.fromkeys(synonyms.get(t, []) + others))
            synonyms[t] = merged

    _cache["stopwords"] = stopwords
    _cache["synonyms"] = synonyms
    _cache["userdict"] = userdict
    _cache["db_ok"] = True
    _cache["loaded_at"] = time.time()
    logger.info("检索词典缓存已加载：停用词 %d、同义词 %d、自定义词 %d",
                len(stopwords), len(synonyms), len(userdict))


async def get_wordlist() -> dict:
    """获取词表缓存（带 TTL + 版本号对账）。调用方：tokenizer。"""
    now = time.time()
    # 未加载或已过期：对一次 DB 版本号决定是否重载
    if _cache["loaded_at"] == 0.0 or now - _cache["loaded_at"] > _CHECK_INTERVAL_SECONDS:
        async with _cache_lock:
            # 双重检查：等锁期间其他协程可能已完成重载
            if _cache["loaded_at"] == 0.0 or now - _cache["loaded_at"] > _CHECK_INTERVAL_SECONDS:
                db_ver = await _fetch_db_version()
                if db_ver is None:
                    # 查询失败：只刷新时间戳（避免每次分词都撞 DB），内容沿用旧缓存
                    if _cache["loaded_at"] > 0:
                        _cache["loaded_at"] = now
                    else:
                        # 首次加载就失败：退回空自定义集，内置表兜底
                        _cache["stopwords"] = set()
                        _cache["synonyms"] = {}
                        _cache["userdict"] = []
                        _cache["loaded_at"] = now
                elif db_ver != _cache["db_version"]:
                    # DB 有变化（或首次加载）：全量重载
                    await _load_from_db()
                    _cache["db_version"] = db_ver
                else:
                    # 版本未变：只刷新检查时间戳
                    _cache["loaded_at"] = now
    return _cache


def get_wordlist_sync() -> dict:
    """同步取缓存快照（不触发加载）。tokenizer 的同步分词路径用。"""
    return _cache


# 播种完成标志（system_config 表的 key）：存在即不再重复播种
_SEED_FLAG_KEY = "kb_wordlist_seeded"


async def seed_builtin_wordlist() -> None:
    """首次启动播种：内置词表 + 遗留 txt 文件词条灌入 kb_wordlist。

    幂等：system_config 里已有播种标志则跳过。播种后 DB 成为词表
    唯一权威源（tokenizer 侧 db_ok=True 全量替换），管理页删除
    「内置预置」词条真正生效。同义词入库前先归并成互不相交的组
    （内置双向映射 + 文件行组之间可能有共享词，直接入库会拆出
    交叉组，查询侧扩展会重复）。
    """
    from sqlalchemy import text

    from app.models.system_config import SystemConfig
    from app.services.retrieval.tokenizer import (
        _DEFAULT_STOPWORDS,
        _DEFAULT_SYNONYMS,
        _load_wordlist_file,
    )

    try:
        async with async_session() as session:
            # 多 worker 同时启动防重复播种：事务级 advisory 锁串行化，
            # 后进者等锁期间前者已提交播种标志，进来即跳过
            await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": 20260927})
            # 播种标志检查（幂等锚点）
            flag = await session.execute(
                select(SystemConfig).where(SystemConfig.key == _SEED_FLAG_KEY)
            )
            if flag.scalar_one_or_none() is not None:
                return

            # ── 播种内容收集 ──────────────────────────────
            # 停用词：内置 ∪ txt 文件（note 标记「内置预置」便于页面区分）
            stopwords = _DEFAULT_STOPWORDS | set(_load_wordlist_file("dict_stopwords.txt"))

            # 同义词：归并成互不相交的组。候选组 = 文件行组 + 内置映射边
            # （双向映射每对出现两次）；反复扫描合并共享词的组直到稳定，
            # 保证最终组间互不相交（查询侧扩展才不会重复）
            candidates: list[set[str] | None] = []
            for line in _load_wordlist_file("dict_synonyms.txt"):
                parts = {p.strip() for p in line.split(",") if p.strip()}
                # 至少两个词才构成同义关系
                if len(parts) >= 2:
                    candidates.append(parts)
            candidates.extend(
                {word, *syns} for word, syns in _DEFAULT_SYNONYMS.items()
            )
            changed = True
            while changed:
                changed = False
                for i in range(len(candidates)):
                    if candidates[i] is None:
                        continue
                    for j in range(i + 1, len(candidates)):
                        # None 占位 = 已被并入其他组
                        if candidates[j] is not None and candidates[i] & candidates[j]:
                            candidates[i] |= candidates[j]
                            candidates[j] = None
                            changed = True
            groups: list[set[str]] = [g for g in candidates if g]

            # jieba 自定义词：txt 文件一行一词（可带「词 频率 词性」尾缀）
            userdict: list[tuple[str, int | None, str | None]] = []
            for line in _load_wordlist_file("dict_user.txt"):
                segs = line.split()
                if not segs:
                    continue
                freq = int(segs[1]) if len(segs) >= 2 and segs[1].isdigit() else None
                pos = segs[2][:16] if len(segs) >= 3 else None
                userdict.append((segs[0], freq, pos))

            # ── 写入 kb_wordlist ─────────────────────────
            for term in sorted(stopwords):
                session.add(KbWordlist(
                    type="stopword", term=term, group_id="", note="内置预置"
                ))
            for g in groups:
                gid = uuid.uuid4().hex
                for term in sorted(g):
                    session.add(KbWordlist(
                        type="synonym", term=term, group_id=gid, note="内置预置"
                    ))
            for term, freq, pos in userdict:
                session.add(KbWordlist(
                    type="userdict", term=term, group_id="", freq=freq,
                    pos=pos, note="内置预置",
                ))

            # 播种标志落库（与词条同事务，成功即完整）
            session.add(SystemConfig(
                key=_SEED_FLAG_KEY, value="true",
                description="检索词典内置词表播种完成标志（勿动）",
            ))
            await session.commit()
            logger.info(
                "检索词典播种完成：停用词 %d、同义词组 %d、自定义词 %d",
                len(stopwords), len(groups), len(userdict),
            )
    except Exception as e:
        # 播种失败不阻断启动：下次启动重试（标志未落库）
        logger.warning("检索词典播种失败（下次启动重试）: %s", e)
