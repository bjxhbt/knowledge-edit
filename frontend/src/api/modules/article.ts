import request from '../request'

export interface KeywordItem {
  word: string
  count: number
}

export type VisibilityLevel = 'cross_tenant' | 'tenant' | 'department' | 'self'

/** 可见范围筛选值（列表/语义检索 doc_scope 参数） */
export type DocScope = 'cross_tenant' | 'tenant' | 'department' | 'self'

/** 可见范围筛选下拉选项（含「全部」） */
export const DOC_SCOPE_OPTIONS = [
  { value: '', label: '全部' },
  { value: 'cross_tenant', label: '全部租户' },
  { value: 'tenant', label: '本租户' },
  { value: 'department', label: '本单位' },
  { value: 'self', label: '个人' },
]

export interface ArticleItem {
  id: string
  title: string
  tab_category: string | null
  article_type: string | null
  doc_type: string | null
  office: string
  topic_tags: string | null
  source_from: string
  issue_date: string
  issue_number: string | null
  full_content: string | null
  content_summary: string | null
  keywords: KeywordItem[] | null
  source_url: string | null
  is_synced: boolean
  is_deleted: boolean
  // 可见范围（只读展示）
  visibility: VisibilityLevel
  visibility_dept_id: string | null
  tenant_id: string | null
  user_id: string | null
  create_time: string
  update_time: string
  snippets: string[]
  meta_status: number
  meta_error: string | null
  is_favorited: boolean
}

export interface ArticleDetail extends ArticleItem {
  full_content: string | null
  markdown_content: string | null
  file_url: string | null
  file_type: string | null
  // 分块策略（RAGFlow 分块能力移植）：auto/general/hierarchical/qa/table/email/one
  chunk_strategy: string | null
  toc: { level: number; text: string; source?: 'h' | 'strong' | 'text' }[] | null
  punchline: string | null
}

export interface ArticleFormData {
  title: string
  tab_category: string
  article_type: string
  doc_type?: string
  office: string
  topic_tags?: string
  source_from: string
  issue_date: string
  issue_number?: string
  full_content: string
  markdown_content?: string
  file_url?: string
  file_type?: string
  chunk_strategy?: string
  toc?: { level: number; text: string; source?: 'h' | 'strong' | 'text' }[]
  content_summary?: string
  keywords?: KeywordItem[]
  punchline?: string
  source_url?: string
  // 可见范围（后端按角色校验；department 级需同时传 visibility_dept_id）
  visibility?: VisibilityLevel
  visibility_dept_id?: string
}

/** 分块策略下拉选项（与后端 parsing/registry.STRATEGY_OPTIONS 保持一致） */
export const CHUNK_STRATEGY_OPTIONS = [
  { value: 'auto', label: '自动探测', hint: '按文件类型和内容特征选择策略（推荐）' },
  { value: 'general', label: '通用分块', hint: '强制使用 Markdown/正文的标题、编号和段落分块' },
  { value: 'hierarchical', label: '公文/法规分块', hint: '强制使用 Markdown/正文中的章、条和编号层级' },
  { value: 'qa', label: '问答对分块', hint: '仅适合明确的问答对文件；普通表格请使用表格行分块' },
  { value: 'table', label: '表格行分块', hint: '适合 .xlsx/.csv 普通台账、名单和统计数据' },
  { value: 'email', label: '邮件分块', hint: '仅适合 .eml 文件及其邮件结构' },
  { value: 'one', label: '整篇一块', hint: '强制整篇不切分，适合短文档' },
]

/** 分块策略名转业务语言（未知值原样返回） */
export function chunkStrategyLabel(value: string | null | undefined): string {
  if (!value) return '自动探测'
  const found = CHUNK_STRATEGY_OPTIONS.find(o => o.value === value)
  return found ? found.label : value
}

/** GET /articles/{id}/chunks 分块预览响应（实时复算，不落库） */
export interface ArticleChunksPreview {
  strategy: string
  chunk_strategy_saved: string
  strategy_explain: string
  chunks: string[]
  legacy_chunks: string[]
  stats: {
    new_count: number
    new_avg_chars: number
    new_max_chars: number
    old_count: number
    old_avg_chars: number
    old_max_chars: number
  }
  params: {
    target_chars: number
    max_chars: number
    overlap_chars: number
  }
}

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  pages: number
  /** 语义检索专用：查询文本的分词结果（jieba + 文号整串），供分词条高亮；关键词检索无此字段 */
  query_terms?: string[]
  /** 语义检索专用：原词无结果、AI 改写重搜命中时填改写词（展示「已按 XX 改写检索」提示）；正常检索无此字段 */
  rewritten_query?: string
}

/** 增强版语义检索结果项，含文章全部字段 + 相似度 + 匹配片段 */
export interface ArticleSearchItem extends ArticleItem {
  similarity: number
  chunks: string[]
}

export function listArticles(params: {
  page?: number
  page_size?: number
  keyword?: string
  search_mode?: string // 'title' 仅标题搜索，不传或 'full' 综合搜索
  tab_category?: string
  article_type?: string
  doc_type?: string
  office?: string
  topic_tags?: string // 主题分类模糊筛选
  source_from?: string
  issue_date_start?: string
  issue_date_end?: string
  is_favorited?: boolean
  doc_scope?: DocScope // 文档范围：不传/'all' 全部 | 'tenant' 本租户 | 'department' 本单位 | 'self' 个人
  order_by?: string // 'date' 按发布日期降序，不传或 'relevance' 按更新时间降序
}) {
  return request.get<PageResult<ArticleItem>>('/articles/', { params })
}

export function getArticle(id: string) {
  return request.get<ArticleDetail>(`/articles/${id}`)
}

/** 分块预览：实时按当前配置参数复算新策略块 + 旧版 chunk_text 块（RAGFlow 分块能力移植） */
export function previewArticleChunks(id: string, strategy?: string) {
  return request.get<ArticleChunksPreview>(`/articles/${id}/chunks`, {
    params: strategy ? { strategy } : {},
  })
}

export function createArticle(data: ArticleFormData) {
  return request.post<ArticleDetail>('/articles/', data)
}

export function updateArticle(id: string, data: Partial<ArticleFormData>) {
  return request.put<ArticleDetail>(`/articles/${id}`, data)
}

export function deleteArticle(id: string) {
  return request.delete(`/articles/${id}`)
}

export function restoreArticle(id: string) {
  return request.post<ArticleDetail>(`/articles/${id}/restore`)
}

export function permanentDeleteArticle(id: string) {
  return request.delete(`/articles/${id}/permanent`)
}

/** 语义检索 + 筛选条件 + 分页；order_by='date' 结果集内按发布日期降序，不传按相关度 */
export function semanticSearchWithFilters(data: { q: string; search_mode?: string; tab_category?: string; office?: string; topic_tags?: string; article_type?: string; source_from?: string; issue_date_start?: string; issue_date_end?: string; is_favorited?: boolean; doc_scope?: DocScope; order_by?: string; page?: number; page_size?: number }) {
  return request.post<PageResult<ArticleSearchItem>>('/articles/semantic-search', data)
}

/** 检索调试面板单路命中明细行 */
export interface SearchDebugHit {
  chunk_id: string
  article_id: string
  title: string
  chunk_type: string
  content: string
  score: number
  dropped: boolean
}

/** 检索调试面板排序明细行 */
export interface SearchDebugRankItem {
  article_id: string
  title: string
  semantic_sim: number
  keyword_score: number
  fused_score?: number
  freshness_score?: number
  final_score?: number
  issue_date?: string | null
  rerank_score?: number | null
}

/** 检索调试响应：分词 → 双路召回 → 融合 → 过滤 → 精排各阶段明细 */
export interface SearchDebugResult {
  query: string
  query_terms: string[]
  doc_numbers: string[]
  config: Record<string, string | number | boolean>
  semantic_hits: SearchDebugHit[]
  keyword_hits: SearchDebugHit[]
  fused_rank: SearchDebugRankItem[]
  final_rank: SearchDebugRankItem[]
  filtered_out: { article_id: string; title: string; reason: string }[]
}

/** 检索调试面板：完整还原一次检索的各阶段明细（只读，不影响正常检索） */
export function searchDebug(data: { q: string; search_mode?: string; tab_category?: string; office?: string; topic_tags?: string; article_type?: string; source_from?: string; issue_date_start?: string; issue_date_end?: string; doc_scope?: DocScope }) {
  return request.post<SearchDebugResult>('/articles/search-debug', data)
}

/** 收藏文章 */
export function favoriteArticle(id: string) {
  return request.post(`/articles/${id}/favorite`)
}

/** 取消收藏 */
export function unfavoriteArticle(id: string) {
  return request.delete(`/articles/${id}/favorite`)
}

/** 获取收藏状态 */
export function getFavoriteStatus(id: string) {
  return request.get<{ is_favorited: boolean }>(`/articles/${id}/favorite/status`)
}

export function listRecycleBin(params: { page?: number; page_size?: number; keyword?: string }) {
  return request.get<PageResult<ArticleItem>>('/articles/recycle-bin', { params })
}

export function clearRecycleBin() {
  return request.delete('/articles/recycle-bin')
}

export function batchRestoreArticles(ids: string[]) {
  return request.post('/articles/batch-restore', { ids })
}

export function batchPermanentDeleteArticles(ids: string[]) {
  return request.post('/articles/batch-permanent-delete', { ids })
}

export function syncArticle(id: string) {
  return request.post(`/articles/${id}/sync`)
}

export function batchSyncArticles(ids: string[]) {
  return request.post('/articles/batch-sync', { ids })
}

/** 批量逻辑删除（移入回收站） */
export function batchDeleteArticles(ids: string[]) {
  return request.post('/articles/batch-delete', { ids })
}

/** 单篇重生成 AI 元数据 */
export function regenerateArticleMetadata(id: string) {
  return request.post(`/articles/${id}/regenerate-metadata`)
}

/** 批量重生成 AI 元数据 */
export function batchRegenerateMetadata(ids: string[]) {
  return request.post('/articles/batch-regenerate-metadata', { ids })
}

/** 批量重分类（选中文章） */
export function batchReclassify(ids: string[]) {
  return request.post('/articles/batch-reclassify', { ids })
}

/** 未分类文章全部重新分类 */
export function batchReclassifyUncategorized() {
  return request.post('/articles/batch-reclassify-uncategorized')
}

/** 待生成元数据全部重新生成 */
export function batchRegeneratePendingMetadata() {
  return request.post('/articles/batch-regenerate-pending-metadata')
}

/** 待同步数据全部重新同步 */
export function batchSyncPending() {
  return request.post('/articles/batch-sync-pending')
}

/** 强制全量同步：清空 ChromaDB + 全量重同步 */
export function forceFullSync() {
  return request.post('/articles/force-full-sync')
}

/** 重建关键词索引：不清向量库，仅补齐 PG 关键词分块表 */
export function rebuildKeywordIndex() {
  return request.post('/articles/rebuild-keyword-index')
}

/** 获取文章统计信息 */
export interface ArticleStats {
  total: number
  uncategorized: number
  topic_uncategorized: number
  meta_pending: number
  meta_failed: number
  pending_sync: number
  /** 待处理合计：五个入库状态按文章去重后的合并数（与文章总数维度不同，不可相加比较） */
  pending_total: number
  /** 已同步到向量库的文章数，即可被 AI 检索的规模 */
  synced_total: number
  /** 本月新增文章数（业务时区自然月口径） */
  month_new: number
  /** 分类覆盖数：库内实际出现过的分类数量 */
  category_count: number
  /** 发文机关数：库内出现过的发文机关 distinct 数 */
  office_count: number
  /** 关键词索引已覆盖文章数（kb_chunk 表已建块的文章数） */
  keyword_index_covered: number
  /** 关键词索引应覆盖文章数（未删除且有任一正文来源的文章总数） */
  keyword_index_expected: number
}

export function getArticleStats() {
  return request.get<ArticleStats>('/articles/stats')
}

/** 获取相关推荐文章 */
export function getRelatedArticles(id: string, limit = 6) {
  return request.get<ArticleItem[]>('/articles/' + id + '/related', { params: { limit } })
}

/** AI 分析文章内容，给出分类建议 */
export interface ClassificationSuggestion {
  tab_category: string
  article_type: string
  topic_tags: string[]
}

export function suggestClassification(data: { title: string; full_content: string; office?: string; issue_number?: string }) {
  return request.post<ClassificationSuggestion>('/articles/suggest-classification', data)
}

/** 下载批量导入模板 */
export function downloadImportTemplate() {
  const base = import.meta.env.VITE_BASE || '/'
  window.open(`${base}api/v1/articles/import/template`, '_blank')
}

/** 上传文档文件并转 Markdown（新增文章-文件上传模式；转换失败时返回空 markdown + convert_error，文件仍已保存）
 * oldFileUrl：换文件时本次上传前的旧文件地址，新文件落盘成功后后端会删除旧文件（仅新增模式传） */
export function uploadConvertDocument(file: File, oldFileUrl?: string) {
  const formData = new FormData()
  formData.append('file', file)
  // old_file_url 为查询参数；为空时不携带，保持原有请求形态
  const query = oldFileUrl ? `?old_file_url=${encodeURIComponent(oldFileUrl)}` : ''
  return request.post<{
    file_url: string
    file_type: string
    filename: string
    markdown: string
    convert_error: string
  }>(`/articles/upload-convert${query}`, formData, { timeout: 180000 })
}

/** 删除尚未关联文章的上传文件（新增模式切回富文本时清理本次上传的孤儿文件） */
export function deleteUploadedFile(fileUrl: string) {
  return request.delete('/articles/upload-convert', { params: { file_url: fileUrl } })
}

/** 上传批量导入 Excel */
export function uploadImportFile(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return request.post<{
    task_id: string
    total: number
    valid: number
    invalid: number
    empty_classification: number
    errors: { row: number; title: string; reason: string }[]
  }>('/articles/import/upload', formData)
}

/** 查询导入进度 */
export function getImportProgress(taskId: string) {
  return request.get<{
    task_id: string
    status: string
    phase: string
    total: number
    processed: number
    percent: number
    succeeded: number
    failed: number
    batch: number
    total_batches: number
    current_title: string
    errors: { row: number; title: string; reason: string }[]
  }>(`/articles/import/${taskId}/progress`)
}

/** 下载导入失败记录（使用 fetch blob 避免 401） */
export async function downloadImportErrors(taskId: string) {
  const resp = await request.get(`/articles/import/${taskId}/errors`, {
    responseType: 'blob',
  })
  const url = URL.createObjectURL(resp.data as Blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '导入失败记录.xlsx'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export async function cancelImportTask(taskId: string) {
  return request.post(`/articles/import/${taskId}/cancel`)
}

export async function startImportTask(taskId: string) {
  return request.post(`/articles/import/${taskId}/start`)
}
