import axios from 'axios'
import request from '../request'

export interface ApiCaller {
  id: string
  name: string
  contact: string | null
  app_id: string
  app_secret_masked: string
  /** 完整 API Key（app_id.app_secret）：管理端复制用 */
  api_key: string
  owner_user_id: string
  owner_name: string | null
  tenant_id: string
  is_active: boolean
  last_called_at: string | null
  callback_url: string | null
  /** 编辑链接对外基址：该调用方终端用户打开 edit_url 的地址前缀（对方可用自己网关代理）；空=用平台全局基址 */
  public_base: string | null
  created_at: string | null
}

export interface ApiCallerSecret {
  id: string
  name: string
  app_id: string
  app_secret: string
}

export interface OwnerCandidate {
  id: string
  username: string
  display_name: string | null
}

export interface ApiCallLog {
  id: string
  caller_id: string
  caller_name: string | null
  endpoint: string
  method: string
  status_code: number
  duration_ms: number
  error: string | null
  created_at: string
}

export interface ApiCallLogPage {
  total: number
  items: ApiCallLog[]
}

export function listCallers() {
  return request.get<ApiCaller[]>('/open/callers')
}

export function listOwnerCandidates(tenantId?: string) {
  return request.get<OwnerCandidate[]>('/open/callers/owner-candidates', { params: tenantId ? { tenant_id: tenantId } : undefined })
}

export function createCaller(data: { name: string; contact?: string; owner_user_id: string; callback_url?: string; public_base?: string }) {
  return request.post<ApiCallerSecret>('/open/callers', data)
}

export function updateCaller(id: string, data: { name?: string; contact?: string; owner_user_id?: string; is_active?: boolean; callback_url?: string; public_base?: string }) {
  return request.patch<ApiCaller>(`/open/callers/${id}`, data)
}

export function rotateCallerSecret(id: string) {
  return request.post<ApiCallerSecret>(`/open/callers/${id}/rotate-secret`)
}

export function deleteCaller(id: string) {
  return request.delete(`/open/callers/${id}`)
}

export function listCallerLogs(id: string, params: { limit: number; offset: number }) {
  return request.get<ApiCallLogPage>(`/open/callers/${id}/logs`, { params })
}

export function listAllCallLogs(params: { limit: number; offset: number }) {
  return request.get<ApiCallLogPage>('/open/logs', { params })
}

// ---- 嵌入页（免登录，Bearer 嵌入令牌；独立实例避开登录 token 拦截器）----

export interface EmbedCollab {
  enabled: boolean
  token: string
  expires_in: number
  room: string
}

export interface EmbedSession {
  document_id: string
  title: string
  content_html: string
  access_token: string
  expires_in: number
  callback_enabled: boolean
  /** 原文档页边距（mm）：编辑器纸张按原文档渲染 */
  page_margins: { top: number; right: number; bottom: number; left: number } | null
  /** 原文档页面版式（页眉页脚/页码/纸张几何）：页眉编辑的起点 */
  page_layout: Record<string, unknown> | null
  /** 标题编号模式（每级重编/全文连续）：与导出/回传 DOCX 推导同源 */
  numbering_mode: 'restart' | 'continue'
  /** 格式规则（标题编号格式/字体字号等）：透传编辑器保显示口径一致 */
  format_rules: Record<string, unknown> | null
  collab: EmbedCollab
}

export interface EmbedCallback {
  enabled: boolean
  ok: boolean | null
  status_code: number | null
  error: string | null
  /** 对方接口返回内容的摘要（JSON message/msg/detail 优先），嵌入页回显 */
  response: string | null
}

export interface EmbedSaveResult {
  saved: boolean
  updated_at: string | null
  callback: EmbedCallback
}

/** 表格嵌入会话（单人编辑，无协同）：内容为 Univer 快照或 intake 的 xlsx 原件 */
export interface SpreadsheetSession {
  document_id: string
  title: string
  content_json: string | null
  xlsx_base64: string | null
  access_token: string
  expires_in: number
  callback_enabled: boolean
}

export interface EmbedSheetSavePayload {
  title?: string
  content_json: string
  export_xlsx_base64?: string
}

const embedRequest = axios.create({ baseURL: `${import.meta.env.BASE_URL}api/v1`, timeout: 60000 })

function embedHeaders(token: string) {
  return { Authorization: `Bearer ${token}` }
}

export function getEmbedSession(docId: string, token: string) {
  return embedRequest.get<EmbedSession>(`/open/embed/${docId}/session`, { headers: embedHeaders(token) })
}

export function saveEmbedDocument(docId: string, token: string, data: { title?: string; content_html: string; page_layout?: Record<string, unknown>; numbering_mode?: 'restart' | 'continue' }, notify = true) {
  return embedRequest.post<EmbedSaveResult>(`/open/embed/${docId}/save`, data, {
    params: notify ? undefined : { notify: false },
    headers: embedHeaders(token),
  })
}

/** 嵌入页导出下载：返回 blob（调用方触发 a[download]） */
export function exportEmbedDocument(docId: string, token: string) {
  return embedRequest.get<Blob>(`/open/embed/${docId}/export.docx`, {
    headers: embedHeaders(token),
    responseType: 'blob',
  })
}

/** 嵌入页打印导出（PDF/OFD）：与主编辑器同口径——前端送与打印窗口一致的
 *  完整 HTML，服务端 Chromium 渲染 PDF（OFD 由 PDF 文本模式转换），响应为文件流 */
export function exportEmbedPrint(docId: string, token: string, format: 'pdf' | 'ofd', html: string, title: string, baseUrl: string) {
  return embedRequest.post<Blob>(`/open/embed/${docId}/export.${format}`, { html, title, base_url: baseUrl }, { headers: embedHeaders(token), responseType: 'blob' })
}

/** 表格嵌入会话：标题 + Univer 快照（或 intake 的 xlsx 原件）+ 滚动新令牌 + 回传开关 */
export function getEmbedSheetSession(docId: string, token: string) {
  return embedRequest.get<SpreadsheetSession>(`/open/embed/sheet/${docId}/session`, { headers: embedHeaders(token) })
}

/** 表格嵌入页保存：content_json 为 Univer 快照字符串；export_xlsx_base64 为前端导出的 xlsx，作为保存回传文件推给对接方并供拉取 */
export function saveEmbedSheet(docId: string, token: string, data: EmbedSheetSavePayload, notify = true) {
  return embedRequest.post<EmbedSaveResult>(`/open/embed/sheet/${docId}/save`, data, {
    params: notify ? undefined : { notify: false },
    headers: embedHeaders(token),
  })
}

/** 调用方拉取表格 xlsx（优先嵌入页保存的导出件，未保存过返回 intake 原件） */
export function exportEmbedSheet(docId: string, token: string) {
  return embedRequest.get<Blob>(`/open/embed/sheet/${docId}/export.xlsx`, {
    headers: embedHeaders(token),
    responseType: 'blob',
  })
}
