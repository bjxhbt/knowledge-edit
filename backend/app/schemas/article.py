from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

# 分块策略合法值（与 registry.STRATEGY_OPTIONS 保持一致）
ChunkStrategy = Literal["auto", "general", "hierarchical", "qa", "table", "email", "one"]


class KeywordItem(BaseModel):
    word: str
    count: int


class ArticleCreate(BaseModel):
    title: str = Field(..., max_length=512)
    tab_category: str = Field(..., max_length=64)
    article_type: str = Field(..., max_length=64)
    doc_type: str | None = Field(None, max_length=64)
    office: str = Field(..., max_length=255)
    topic_tags: str = Field(..., max_length=1024)
    source_from: str = Field(..., max_length=32)
    issue_date: date
    issue_number: str | None = Field(None, max_length=128)
    full_content: str = ""
    # 文件上传模式：转出的 Markdown 内容（用户可编辑后提交，用于切片与摘要生成）
    markdown_content: str | None = None
    file_url: str | None = Field(None, max_length=500)
    file_type: str | None = Field(None, max_length=16)
    # 分块策略（auto=自动探测；非法值在入参校验时直接拒绝）
    chunk_strategy: ChunkStrategy | None = "auto"
    toc: list[dict] | None = None
    content_summary: str | None = Field(None, max_length=2048)
    keywords: list[KeywordItem] | None = None
    punchline: str | None = None
    source_url: str | None = Field(None, max_length=1024)
    # 可见范围（四级：cross_tenant/tenant/department/self；None 表示按角色取默认）
    visibility: str | None = Field(None, max_length=20)
    # department 级必填：目标部门 ID
    visibility_dept_id: uuid.UUID | None = None


class ArticleUpdate(BaseModel):
    title: str | None = Field(None, max_length=512)
    tab_category: str | None = Field(None, max_length=64)
    article_type: str | None = Field(None, max_length=64)
    doc_type: str | None = Field(None, max_length=64)
    office: str | None = Field(None, max_length=255)
    topic_tags: str | None = Field(None, max_length=1024)
    source_from: str | None = Field(None, max_length=32)
    issue_date: date | None = None
    issue_number: str | None = Field(None, max_length=128)
    full_content: str | None = None
    markdown_content: str | None = None
    file_url: str | None = Field(None, max_length=500)
    file_type: str | None = Field(None, max_length=16)
    # 分块策略变更（None 表示本次不修改）
    chunk_strategy: ChunkStrategy | None = None
    toc: list[dict] | None = None
    content_summary: str | None = Field(None, max_length=2048)
    keywords: list[KeywordItem] | None = None
    punchline: str | None = None
    source_url: str | None = Field(None, max_length=1024)
    # 可见范围变更（None 表示本次不修改；四级：cross_tenant/tenant/department/self）
    visibility: str | None = Field(None, max_length=20)
    # department 级必填：目标部门 ID
    visibility_dept_id: uuid.UUID | None = None


class ArticleOut(BaseModel):
    id: str
    title: str
    tab_category: str | None
    article_type: str | None
    doc_type: str | None
    office: str
    topic_tags: str | None
    source_from: str
    issue_date: date
    issue_number: str | None
    full_content: str | None
    markdown_content: str | None = None
    file_url: str | None = None
    file_type: str | None = None
    chunk_strategy: str | None = "auto"
    toc: list[dict] | None
    content_summary: str | None
    keywords: list[KeywordItem] | None
    punchline: str | None
    source_url: str | None
    is_synced: bool
    is_deleted: bool
    # 可见范围（只读展示）
    visibility: str = "cross_tenant"
    visibility_dept_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    meta_status: int = 0
    meta_error: str | None = None
    create_time: datetime
    update_time: datetime
    model_config = {"from_attributes": True}


class ArticleListItem(BaseModel):
    """列表页展示用的精简字段"""
    id: str
    title: str
    tab_category: str | None
    article_type: str | None
    doc_type: str | None
    office: str
    topic_tags: str | None
    source_from: str
    issue_date: date
    issue_number: str | None
    full_content: str | None  # 正文全文（前端截取前N字符做预览）
    markdown_content: str | None = None
    file_url: str | None = None
    file_type: str | None = None
    chunk_strategy: str | None = "auto"
    content_summary: str | None
    keywords: list[KeywordItem] | None
    source_url: str | None
    snippets: list[str] = []  # 关键词检索匹配片段
    meta_status: int = 0  # AI 元数据生成状态: 0=待生成, 1=成功, 2=失败
    meta_error: str | None = None  # 失败时的错误详情（仅管理员可见）
    is_favorited: bool = False
    is_synced: bool
    is_deleted: bool
    # 可见范围（只读展示）
    visibility: str = "cross_tenant"
    visibility_dept_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    create_time: datetime
    update_time: datetime

    model_config = {"from_attributes": True}


class ArticleQuery(BaseModel):
    """文章列表查询参数"""
    keyword: str | None = None
    search_mode: str | None = None  # 'title' 仅标题 | 'metadata' 标题+发布来源+发文字号 | None 全文（标题+正文+发布来源+发文字号）
    tab_category: str | None = None
    article_type: str | None = None
    article_type_uncategorized: bool | None = None  # 只看未分类子分类（article_type 为空）
    doc_type: str | None = None
    office: str | None = None
    topic_tags: str | None = None  # 主题分类模糊筛选
    topic_tags_uncategorized: bool | None = None  # 只看未分类主题（topic_tags 为空）
    source_from: str | None = None
    issue_date_start: date | None = None
    issue_date_end: date | None = None
    is_synced: bool | None = None
    meta_status: int | None = None  # AI 元数据生成状态筛选
    is_favorited: bool | None = None  # 只看收藏文章
    uncategorized: bool | None = None  # 只看未分类文章（tab_category 为空）
    doc_scope: str | None = Field(None, description="可见范围：None/'all' 全部 | 'cross_tenant' 全部租户 | 'tenant' 本租户 | 'department' 本单位 | 'self' 个人")
    order_by: str | None = None  # 排序方式：'relevance' 按更新时间降序（默认），'date' 按发布日期降序
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class BatchIdsRequest(BaseModel):
    ids: list[str]


class PageResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    pages: int
    # 语义检索专用：查询文本的分词结果（jieba + 文号整串），供前端分词条高亮；
    # 关键词列表接口不填该字段（前端整串高亮即可）
    query_terms: list[str] | None = None
    # 语义检索专用：原词无结果、AI 改写重搜时填改写词（前端展示
    # 「已按 XX 改写检索」提示）；正常检索不填
    rewritten_query: str | None = None


class SemanticSearchQuery(BaseModel):
    """语义检索查询参数（POST body）"""
    q: str  # 查询文本（必填）
    search_mode: str | None = None  # 搜索模式：'title' 仅标题搜索，None/'full' 全文搜索（默认）
    tab_category: str | None = None  # 分类（精确匹配，如"总书记""法律条文"）
    office: str | None = None  # 发布来源模糊筛选
    topic_tags: str | None = None  # 主题分类模糊筛选
    article_type: str | None = None  # 文章类型模糊筛选
    source_from: str | None = None  # 来源类型：内部/外部
    issue_date_start: date | None = None  # 发布日期起
    issue_date_end: date | None = None  # 发布日期止
    is_favorited: bool | None = None  # 只看收藏文章
    doc_scope: str | None = Field(None, description="可见范围：None/'all' 全部 | 'cross_tenant' 全部租户 | 'tenant' 本租户 | 'department' 本单位 | 'self' 个人")
    order_by: str | None = Field(None, description="排序方式：'date' 按发布日期降序（召回集合仍由相关度决定，仅集合内按时间排序）；None/'relevance' 按相关度（默认）")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class ClassificationSuggestionRequest(BaseModel):
    """AI 分类建议请求"""
    title: str = Field(..., max_length=512, description="文章标题")
    full_content: str = Field(..., description="文章正文 HTML")
    office: str | None = Field(None, max_length=255, description="发布来源")
    issue_number: str | None = Field(None, max_length=128, description="发文字号")


class ClassificationSuggestionResponse(BaseModel):
    """AI 分类建议响应"""
    tab_category: str = Field(..., description="建议的顶部分类")
    article_type: str = Field(..., description="建议的文章子类型")
    topic_tags: list[str] = Field(default=[], description="建议的主题标签（1~3个）")


class SearchDebugHit(BaseModel):
    """调试面板单路召回明细行：块级命中及该路原始分数"""
    chunk_id: str = ""
    article_id: str
    title: str = ""
    chunk_type: str = ""
    content: str = ""  # 命中块前 160 字（截断展示，定位问题够用）
    score: float  # 该路原始分：语义路 = 1-余弦距离（相似度），关键词路 = 加权分
    dropped: bool = False  # 语义路专用：True 表示被相似度阈值砍掉（未进聚合）


class SearchDebugResponse(BaseModel):
    """检索调试面板响应：完整还原一次检索的各阶段明细。

    面向开发/运维排查「为什么搜不到 / 为什么排前面」，只读不写：
    复现 semantic-search 的分词 → 双路召回 → 聚合 → RRF 融合 → 过滤 →
    rerank 全链路，把每一步的中间产物带出来。
    """
    query: str
    query_terms: list[str] = []   # jieba 普通词条
    doc_numbers: list[str] = []   # 识别出的文号（原始书写形态，含〔〕）
    config: dict = {}             # 本次生效的关键参数快照（阈值/开关/权重等）
    semantic_hits: list[SearchDebugHit] = []  # 语义路：过阈值后的块级命中（按距离升序）
    keyword_hits: list[SearchDebugHit] = []   # 关键词路：top_n 块级命中（按分数降序）
    fused_rank: list[dict] = []   # 融合排序明细 [{article_id, title, semantic_sim, keyword_score, fused_score, freshness_score, final_score, issue_date}]
    final_rank: list[dict] = []   # 最终排序明细（业务过滤 + rerank 后；字段同上 + rerank_score）
    filtered_out: list[dict] = []  # 融合后被业务条件/可见范围过滤掉的文章 [{article_id, title, reason}]


class ImportProgressOut(BaseModel):
    """批量导入进度"""
    task_id: str
    status: str  # pending | parsing | importing | classifying | completed | failed | cancelled
    phase: str = ""
    total: int = 0
    processed: int = 0
    percent: int = 0  # 后端计算的全局进度百分比（0~100），前端直接使用
    succeeded: int = 0
    failed: int = 0
    batch: int = 0
    total_batches: int = 0
    current_title: str = ""
    errors: list[dict] = []


class ImportSummaryOut(BaseModel):
    """批量导入上传解析摘要"""
    task_id: str
    total: int
    valid: int
    invalid: int
    empty_classification: int
    errors: list[dict] = []


class ArticleSearchItem(BaseModel):
    """检索结果项，含语义检索相似度和匹配片段"""
    id: str
    title: str
    tab_category: str | None
    article_type: str | None
    doc_type: str | None
    office: str
    topic_tags: str | None
    source_from: str
    issue_date: date
    issue_number: str | None
    full_content: str | None
    markdown_content: str | None = None
    file_url: str | None = None
    file_type: str | None = None
    chunk_strategy: str | None = "auto"
    content_summary: str | None
    keywords: list[KeywordItem] | None
    source_url: str | None
    is_synced: bool
    is_deleted: bool
    # 可见范围（只读展示）
    visibility: str = "cross_tenant"
    visibility_dept_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    meta_status: int = 0
    meta_error: str | None = None
    is_favorited: bool = False
    create_time: datetime
    update_time: datetime
    similarity: float = 0.0  # 语义检索相似度（0~1）
    chunks: list[str] = []  # 匹配的文本片段
    model_config = {"from_attributes": True}
