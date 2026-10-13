import request from '../request'
import type { DocumentItem } from './document'

export function searchDocuments(params: { q?: string; category?: string }) {
  return request.get<DocumentItem[]>('/search/', { params })
}

/** 记录一次搜索词，用于热点统计 */
export function logSearch(query: string) {
  return request.post('/search/log', { query })
}

/** 获取热点搜索词 */
export function getHotSearches(limit = 5) {
  return request.get<{ query: string; count: number }[]>('/search/hot', {
    params: { limit },
  })
}

/* ===== 检索词管理 ===== */

export interface StatsItem {
  query: string
  count: number
}

export interface ManualTermItem {
  id: string
  term: string
  sort_order: number
  is_active: boolean
}

export interface PageResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  pages: number
}

/** 按时间段分页统计检索词 */
export function getSearchTermStats(period: string, page = 1, pageSize = 15, dateStart?: string, dateEnd?: string) {
  const params: Record<string, any> = { period, page, page_size: pageSize }
  if (dateStart) params.date_start = dateStart
  if (dateEnd) params.date_end = dateEnd
  return request.get<PageResponse<StatsItem>>('/search/terms/stats', { params })
}

/** 分页获取预定义热点词 */
export function listManualTerms(page = 1, pageSize = 15) {
  return request.get<PageResponse<ManualTermItem>>('/search/terms/manual', {
    params: { page, page_size: pageSize },
  })
}

/** 新增预定义热点词 */
export function createManualTerm(data: { term: string; sort_order?: number }) {
  return request.post<ManualTermItem>('/search/terms/manual', data)
}

/** 编辑预定义热点词 */
export function updateManualTerm(id: string, data: { term?: string; sort_order?: number; is_active?: boolean }) {
  return request.put<ManualTermItem>(`/search/terms/manual/${id}`, data)
}

/** 删除预定义热点词 */
export function deleteManualTerm(id: string) {
  return request.delete(`/search/terms/manual/${id}`)
}

/** 批量更新排序 */
export function reorderManualTerms(items: { id: string; sort_order: number }[]) {
  return request.put('/search/terms/manual/reorder', items)
}

/** 搜索词联想（自动补全） */
export function searchAutocomplete(q: string, limit = 10) {
  return request.get<{ value: string; label: string }[]>('/search/autocomplete', {
    params: { q, limit },
  })
}

/** 获取当前模式 */
export function getSearchMode() {
  return request.get<{ mode: string }>('/search/terms/mode')
}

/** 切换模式 */
export function setSearchMode(mode: string) {
  return request.put<{ mode: string }>('/search/terms/mode', { mode })
}

/* ===== 检索词典（停用词/同义词/自定义词） ===== */

export type WordlistType = 'stopword' | 'synonym' | 'userdict'

export interface WordItem {
  id: string
  type: string
  term: string
  group_id: string
  synonyms: string[]
  freq: number | null
  pos: string | null
  note: string | null
}

export interface WordIn {
  term: string
  synonyms?: string[]
  freq?: number | null
  pos?: string | null
  note?: string | null
}

export interface BatchImportOut {
  added: number
  skipped: number
  message: string
}

/** 分页获取词表条目（同义词按组聚合返回整组） */
export function listWords(type: WordlistType, page = 1, pageSize = 20, keyword?: string) {
  const params: Record<string, any> = { type, page, page_size: pageSize }
  if (keyword) params.keyword = keyword
  return request.get<PageResponse<WordItem>>('/search/dict', { params })
}

/** 新增词条（同义词一次录入整组） */
export function createWord(type: WordlistType, data: WordIn) {
  return request.post<WordItem>('/search/dict', data, { params: { type } })
}

/** 编辑词条（同义词整组全量替换） */
export function updateWord(id: string, data: Partial<WordIn>) {
  return request.put<WordItem>(`/search/dict/${id}`, data)
}

/** 删除词条（同义词删除整组） */
export function deleteWord(id: string) {
  return request.delete(`/search/dict/${id}`)
}

/** 批量导入词表（textarea 文本） */
export function importWords(data: { type: WordlistType; content: string }) {
  return request.post<BatchImportOut>('/search/dict/import', data)
}
