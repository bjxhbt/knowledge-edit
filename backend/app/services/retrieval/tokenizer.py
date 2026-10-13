"""jieba 中文分词 + 公文文号识别（混合检索关键词路共用）。

核心约定：
1. 查询侧与入库侧使用同一套 tokenize 逻辑，保证词条对得上；
2. 公文文号（如「X政发〔2025〕12号」）整体作为不可切分词条——
   jieba 会把文号切碎导致精确查询失效，先用正则抠出文号整串，
   剩余文本再交给 jieba 切词；
3. tokens 存储格式：空格拼接的字符串（PG simple 分词器按空格识别词边界）；
4. 停用词过滤同样作用于两侧（同一 tokenize 函数）：旧索引 tokens 里
   残留的停用词不影响新查询（查询侧已无这些词，不会去命中它们），
   因此停用词上线无需重建索引，仅新写入的块词条更干净；
5. 同义词仅扩展查询侧（打分时同义词命中打折），索引侧不扩展——
   索引扩展会让所有文章 tokens 膨胀，且同义词表更新后旧索引失效；
6. 三类词表（停用词/同义词/jieba 自定义词）存在 DB kb_wordlist 表，
   由「检索词管理 → 检索词典」页维护；进程内缓存带 TTL + 版本号
   失效（见 wordlist_cache），改完最迟 60 秒生效，无需重启后端。
   首次启动会把内置词表 + 遗留 txt 文件词条播种进 DB（见
   wordlist_cache.seed_builtin_wordlist），此后 DB 是唯一权威源：
   页面上删除「内置预置」词条同样生效。内置表与 txt 文件仅在
   DB 未就绪（启动初期/加载失败）时兜底，不再叠加。
"""

from __future__ import annotations

import os
import re

import jieba

# 公文文号识别：机关代字 + 〔年份〕/〔年份〕 + 序号 + 号
# 覆盖常见变体：X政发〔2025〕12号、X政办发〔2025〕3号、X发改规〔2024〕第8号
_DOC_NUMBER_RE = re.compile(
    r"[\u4e00-\u9fa5A-Za-z]{1,15}"      # 机关代字（中文/字母，如 X政办发、国资发）
    r"\s*[\[［〔]\s*\d{4}\s*[\]］〕]\s*"  # 〔年份〕（兼容 [] ［］ 全角写法）
    r"(?:第\s*)?\d{1,6}\s*号"            # 序号 + 号（可带「第」）
)

# 纯数字/单字符词条无检索价值，过滤掉（文号词条已在正则阶段单独保留）
_MIN_TOKEN_LEN = 2

# 文号整串中的括号类字符：PG simple 分词器会把它们当词边界切开整串，
# 索引侧与查询侧统一剥掉后再作为词条（〔〕[]（）等变体因此自然归一）
_BRACKET_CHARS_RE = re.compile(r"[\s\[［〔\]］〕（）(){}【】]")

# 词条须含至少一个文字字符（汉字/字母/数字），纯标点碎片无检索价值
_WORD_CHAR_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z0-9]")

# ===== 停用词 =====
# 内置公文场景高频虚词表：这些词全库几乎每篇都出现，对区分文章毫无价值。
# jieba 切出的双字虚词（如「关于」「以及」）不滤掉会稀释 BM25 权重。
# BM25 的 IDF 也会自动压低常见词，但 IDF 只在词出现在全库大部分文档时
# 才起作用，停用词是确定性双保险。
# 刻意不含「通知」「办法」「意见」「报告」等文种词——用户可能单独搜索
# 文种（如只搜「通知」），滤掉会让这类纯文种查询的关键词路彻底失效；
# 高频实义词交给 IDF 按实际词频动态压制更稳。单字虚词（的/与/或等）
# 已被 _MIN_TOKEN_LEN 天然过滤，不进表。
# 增删停用词走「检索词管理 → 检索词典」页（DB 权威源）；本内置表仅随
# 首次播种进 DB，此后直接改这里不再生效（除非清掉播种标志重播）。
_DEFAULT_STOPWORDS: set[str] = {
    "关于", "对于", "有关", "进一步", "转发", "印发",
    "以及", "及其", "或者", "还有", "如下", "所有", "全部", "各种",
    "相关", "进行", "开展", "做好", "切实", "你们", "我们", "他们",
    "自己", "可以", "应当", "必须", "不得", "严禁", "禁止", "允许",
    "能够", "如果", "但是", "然而", "因此", "所以", "并且", "同时",
    "其中", "一个", "一些", "一种", "一样", "一定", "非常", "十分",
    "比较", "已经", "正在", "将要", "曾经", "刚刚", "马上", "立即",
    "逐步", "提出", "要求", "这个", "那个", "这些", "那些",
    "什么", "怎么", "为什么", "如何",
}

# ===== 同义词 =====
# 同义词映射表：查询词条 → 同义词条列表，仅查询侧扩展（见模块 docstring 第 5 条）。
# 内置少量公文场景常见同义对；增删走「检索词管理 → 检索词典」页（DB
# 权威源），本内置表仅随首次播种进 DB，此后直接改这里不再生效。
_DEFAULT_SYNONYMS: dict[str, list[str]] = {
    "三农": ["乡村振兴"],
    "乡村振兴": ["三农"],
    "社保": ["社会保险", "社会保障"],
    "医保": ["医疗保险"],
    "养老": ["养老保险"],
    "扶贫": ["脱贫攻坚", "帮扶"],
    "环保": ["环境保护", "生态环保"],
    "营商环境": ["投资环境"],
}

_jieba_initialized = False
_stopwords: set[str] | None = None
_synonyms: dict[str, list[str]] | None = None

# 已应用进 jieba 的 DB 自定义词指纹（userdict 列表序列化）：词表更新后
# 指纹变化即重放全部词条。jieba.add_word 重复添加无害（后写覆盖），
# 删除的词 jieba 无 remove_word 对策（切词仍是新词典为准，残留影响极小）
_applied_userdict_fp: str | None = None


def _load_wordlist_file(filename: str) -> list[str]:
    """读取 backend/ 下的词表文件（一行一词），不存在或读取失败返回空列表。

    与 dict_user.txt 同一套容错模式：词表是增强配置，文件缺失/损坏
    不阻断分词主流程。
    """
    path = os.path.join(os.path.dirname(__file__), "..", "..", filename)
    words: list[str] = []
    try:
        if not os.path.exists(path):
            return words
        with open(path, "r", encoding="utf-8-sig") as f:
            for line in f:
                # utf-8-sig 兼容 Windows 记事本保存的 BOM 首行
                w = line.strip()
                # 跳过空行与 # 开头的注释行
                if w and not w.startswith("#"):
                    words.append(w)
    except Exception:
        pass
    return words


def _apply_db_overrides() -> None:
    """把 DB 词表缓存（wordlist_cache 快照）应用为词表权威源。

    同步取快照、不触发 DB 加载：加载由调用链上游的 async 入口预热
    （见 refresh_wordlist_async），这里只消费结果。DB 尚未加载（快照
    db_ok=False）时维持「内置表 ∪ txt 文件」兜底词表不动；db_ok=True
    后按 DB 全量替换（删除预置词真正生效——DB 是唯一权威源）。
    """
    global _stopwords, _synonyms, _applied_userdict_fp
    from app.services.retrieval.wordlist_cache import get_wordlist_sync

    snap = get_wordlist_sync()
    # DB 未就绪：保持兜底词表（首次惰性构建时已含内置+文件）不动作
    if not snap.get("db_ok"):
        return

    # DB 就绪：停用词/同义词全量替换为 DB 内容（文件词条播种时已并入）
    if _stopwords is not None:
        _stopwords = set(snap.get("stopwords", ()))
    if _synonyms is not None:
        _synonyms = dict(snap.get("synonyms", {}))

    # jieba 自定义词：词表指纹变化时重放（覆盖式 add_word）
    userdict = snap.get("userdict", [])
    fp = repr(sorted(userdict, key=str))
    if userdict and fp != _applied_userdict_fp:
        for term, freq, pos in userdict:
            try:
                jieba.add_word(term, freq, pos)
            except Exception:
                # 单词应用失败不阻断其余词条
                continue
        _applied_userdict_fp = fp


def ensure_wordlist_loaded() -> None:
    """同步触发词表缓存对账（异步入口预热用，见 refresh_wordlist_async）。

    tokenizer 的分词函数是同步的，无法 await 缓存加载；所有 async 调用方
    在进入检索/入库链路前先 await refresh_wordlist_async()（真正干活），
    同步函数只消费缓存快照。此同步版是给纯同步上下文（脚本/测试）的
    空操作占位，保证签名可用。
    """
    # 快照式对账：无事件循环时什么也不做，词表退回内置+文件兜底
    _apply_db_overrides()


async def refresh_wordlist_async() -> None:
    """异步预热词表缓存（检索/入库链路的 async 入口处调用）。

    wordlist_cache.get_wordlist 内部带 TTL + 版本号对账：未过期时本调用
    只是一次内存读，零 DB 开销；过期时花一条聚合查询（版本未变）或一次
    全量加载（词表有变）。
    """
    from app.services.retrieval.wordlist_cache import get_wordlist

    await get_wordlist()
    # 缓存就绪后立即应用到进程内词表（db_ok 时替换为 DB 权威内容）
    _apply_db_overrides()


def _get_stopwords() -> set[str]:
    """获取停用词表。DB 就绪时为 DB 权威内容；否则「内置表 ∪ txt 文件」兜底。"""
    global _stopwords
    if _stopwords is None:
        extra = _load_wordlist_file("dict_stopwords.txt")
        _stopwords = _DEFAULT_STOPWORDS | set(extra)
        # 首次构建时顺带应用一次 DB 快照（db_ok 时全量替换为 DB 内容）
        _apply_db_overrides()
    return _stopwords


def _get_synonyms() -> dict[str, list[str]]:
    """获取同义词映射。DB 就绪时为 DB 权威内容；否则内置表 + txt 文件兜底。

    文件格式「词A,词B,词C」：一行一组同义词，组内每个词都映射到其余词
    （双向），加载时展开成扁平 dict。DB 侧同义词由 wordlist_cache 按
    group_id 聚合并展开成同样的扁平映射。
    """
    global _synonyms
    if _synonyms is None:
        mapping = dict(_DEFAULT_SYNONYMS)
        for line in _load_wordlist_file("dict_synonyms.txt"):
            parts = [p.strip() for p in line.split(",") if p.strip()]
            # 至少两个词才构成同义关系
            if len(parts) < 2:
                continue
            for w in parts:
                # 组内每个词 → 其余词；与内置表合并时保留内置定义
                mapping.setdefault(w, [])
                mapping[w] = list(dict.fromkeys(mapping[w] + [p for p in parts if p != w]))
        _synonyms = mapping
        # 首次构建时顺带应用一次 DB 快照（db_ok 时全量替换为 DB 内容）
        _apply_db_overrides()
    return _synonyms


def expand_synonyms(terms: list[str]) -> dict[str, list[str]]:
    """查询词条同义词扩展：返回 {原词: [同义词...]}，无同义词的词不在结果里。

    仅打分侧使用：同义词命中按打折权重计分（见 bm25_store 的
    _SYNONYM_WEIGHT），避免同义词组过大时同义词命中淹没原词命中。
    高亮、query_terms 返回给前端的仍是原词，不受扩展影响。
    """
    synonyms = _get_synonyms()
    result: dict[str, list[str]] = {}
    for t in terms:
        # 去重防文件里重复定义；排除已作为查询词出现的同义词（重复计分）
        syns = [s for s in dict.fromkeys(synonyms.get(t, [])) if s not in terms]
        if syns:
            result[t] = syns
    return result


def _ensure_init() -> None:
    """惰性初始化 jieba（构建前缀词典一次，进程内复用；多 worker 各自初始化）。

    自定义词典不再从 dict_user.txt 直接加载：文件词条由启动播种统一
    收集进 kb_wordlist（见 wordlist_cache.seed_builtin_wordlist），此后
    DB 是唯一权威源——页面上删除自定义词才会真正生效（文件路径直载
    无法撤销，jieba 无 remove_word）。
    """
    global _jieba_initialized
    if _jieba_initialized:
        return
    jieba.initialize()
    _jieba_initialized = True


def _normalize_doc_number(number: str) -> str:
    """文号整串归一化：剥掉括号/空白，使「X政发〔2025〕12号」与
    「X政发[2025]12号」等变体归一为同一词条（simple 分词器按空白切词，
    括号必须去掉才能保证整串是单一词条）。
    """
    return _BRACKET_CHARS_RE.sub("", number)


def _extract_doc_numbers(text: str) -> tuple[list[str], str]:
    """抠出文本中的公文文号整串，返回 (归一化文号列表, 抠掉文号后的剩余文本)。

    文号整串作为不可切分词条直接保留；归一化保证查询与索引两侧一致。
    """
    numbers: list[str] = []
    for m in _DOC_NUMBER_RE.finditer(text):
        normalized = _normalize_doc_number(m.group(0))
        if normalized and normalized not in numbers:
            numbers.append(normalized)
    rest = _DOC_NUMBER_RE.sub(" ", text)
    return numbers, rest


def extract_doc_numbers_raw(text: str) -> list[str]:
    """抠出文本中的公文文号整串，保留原始书写形态（含〔〕括号）。

    用途：前端高亮需要与正文书写一致的原始形态（归一化形态剥掉了
    括号，拿去正文里匹配「X政发〔2025〕12号」永远亮不起来）。
    打分/索引侧继续使用 tokenize_query 的归一化形态，二者互不影响。
    """
    return [m.group(0) for m in _DOC_NUMBER_RE.finditer(text)]


def _jieba_tokens(text: str) -> list[str]:
    """jieba 切词 + 清洗：去空白、纯数字、无文字字符的标点碎片、停用词。

    纯数字单独出现（如「2025」）在公文场景几乎全是年份/编号碎片，
    会稀释 BM25 权重，因此过滤；文号整串不受影响（走 _extract_doc_numbers）。
    停用词过滤在切词后做（jieba 词典无法预知哪些切出的词是停用词）。
    """
    _ensure_init()
    stopwords = _get_stopwords()
    tokens: list[str] = []
    for t in jieba.lcut(text):
        t = t.strip()
        # 长度不足（单字虚词「的」「了」等）、纯数字、无文字字符的纯标点、
        # 停用词跳过
        if len(t) < _MIN_TOKEN_LEN or t.isdigit() or not _WORD_CHAR_RE.search(t):
            continue
        if t in stopwords:
            continue
        tokens.append(t)
    return tokens


def tokenize_for_index(text: str) -> str:
    """入库侧分词：返回空格拼接的 tokens 字符串（写 kb_chunk.tokens 列）。

    文号整串排在词条最前（命中强加权的识别依据在打分侧，与顺序无关，
    排前仅便于人工排查）。
    """
    if not text or not text.strip():
        return ""
    doc_numbers, rest = _extract_doc_numbers(text)
    tokens = doc_numbers + _jieba_tokens(rest)
    return " ".join(tokens)


def tokenize_query(text: str) -> tuple[list[str], list[str]]:
    """查询侧分词：返回 (普通词条列表, 文号词条列表)。

    文号单列：打分时文号词条命中给强加权（精确字符匹配是关键词路
    存在的核心价值）。
    """
    if not text or not text.strip():
        return [], []
    doc_numbers, rest = _extract_doc_numbers(text)
    return _jieba_tokens(rest), doc_numbers
