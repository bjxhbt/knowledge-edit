import request from '../request'

/** 协同者信息 */
export interface CollaboratorInfo {
  user_id: string
  username: string
  display_name: string | null
  permission: string
  added_at: string
}

/** 活跃送审单摘要（文档列表用） */
export interface ActiveReviewSummary {
  id: string
  status: 'pending' | 'submitted'
  role: 'requester' | 'reviewer' | 'none'
}

/** 文档列表项（含协同者信息） */
export interface DocumentItem {
  id: string
  title: string
  doc_type: string | null
  status: string
  content_html: string | null
  user_id: string | null // 文档所有者 ID
  template_id: string | null
  metadata: Record<string, any> | null
  created_at: string
  updated_at: string
  source_document_id: string | null
  // 来源标记：docassist=文档中台导入 / local=本地导入 / manual=新建
  source: 'docassist' | 'local' | 'manual'
  external_path: string | null // 中台内文件夹路径（仅中台导入文档有，展示用）
  external_id: string | null // 中台文档 ID（仅 docassist 来源有）
  // 协同编辑字段
  collaborators: CollaboratorInfo[]
  is_owner: boolean
  owner_name: string | null // 文档所属人显示名称
  active_review?: ActiveReviewSummary | null // 活跃送审单摘要
  // 文档中台协同副本且当前用户为创建人：列表展示「定稿」按钮
  can_finalize?: boolean
}

/** 文档来源标签（列表展示用） */
export const DOC_SOURCE_LABELS: Record<DocumentItem['source'], string> = {
  docassist: '文档中台',
  local: '本地导入',
  manual: '新建',
}

export interface DocumentImportResult extends DocumentItem {
  detected_title: string | null
  compressed_images: string[] | null
  /** 知情降级提示：导入时未保留的物件清单（文本框/脚注/目录域…），空/无 = 无损失 */
  conversion_report: string[] | null
}

/** 用户搜索结果（协同者选择器用） */
export interface UserSearchResult {
  id: string
  username: string
  display_name: string | null
}

// ---- 文档 CRUD ----

export function listDocuments() {
  return request.get<DocumentItem[]>('/documents/')
}

export function getDocument(id: string) {
  return request.get<DocumentItem>(`/documents/${id}`)
}

export function createDocument(data: { title: string; doc_type?: string }) {
  return request.post<DocumentItem>('/documents/', data)
}

/** 表格文档（doc_type=excel，单人编辑）：内容为 Univer 快照 JSON + xlsx 原件 base64，存 metadata */
export interface ExcelDoc {
  id: string
  title: string
  content_json: string | null
  xlsx_base64: string | null
  updated_at: string | null
}

export function createExcelDoc(data: { title?: string; xlsx_base64?: string }) {
  return request.post<ExcelDoc>('/documents/excel', data)
}

export function getExcelDoc(id: string) {
  return request.get<ExcelDoc>(`/documents/${id}/excel`)
}

export function saveExcelDoc(id: string, data: { title?: string; content_json: string; export_xlsx_base64?: string }) {
  return request.put<ExcelDoc>(`/documents/${id}/excel`, data)
}

export function updateDocument(id: string, data: { title?: string; doc_type?: string; status?: string; metadata?: Record<string, any> }) {
  return request.patch<DocumentItem>(`/documents/${id}`, data)
}

export function saveContent(id: string, contentHtml: string, changeType?: string, options?: { versionType?: 'work' | 'track'; parentVersionId?: string }) {
  return request.put(`/documents/${id}/content`, {
    content_html: contentHtml,
    ...(changeType ? { change_type: changeType } : {}),
    ...(options?.versionType ? { version_type: options.versionType } : {}),
    ...(options?.parentVersionId ? { parent_version_id: options.parentVersionId } : {}),
  })
}

/** Excel 协同落库：Univer 工作簿快照（word 不走此接口）。
 *  段落权限校验由服务端按 doc_type 自行判定（excel 跳过），不带客户端 flag。 */
export function saveContentJson(id: string, contentJson: unknown, createVersion = false, changeType = 'auto_save') {
  void createVersion // 后端按 change_type 分版本，参数暂留调用侧兼容
  return request.put(`/documents/${id}/content`, {
    content_html: '',
    content_json: contentJson,
    change_type: changeType,
  })
}

export function deleteDocument(id: string) {
  return request.delete(`/documents/${id}`)
}

export function importDocx(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<DocumentImportResult>('/documents/import', form)
}

export function exportDocx(id: string, trackChanges = false) {
  return request.post(`/documents/${id}/export`, null, { params: trackChanges ? { track_changes: true } : undefined, responseType: 'blob' })
}

/** 打印导出（PDF/OFD）：前端把与打印窗口一致的完整 HTML POST 给后端，
 *  服务端 Chromium 渲染 PDF（OFD 再由 PDF 文本模式转换），响应为文件流。 */
export function exportPrintDocument(id: string, format: 'pdf' | 'ofd', html: string, title: string, baseUrl: string) {
  return request.post(`/documents/${id}/export.${format}`, { html, title, base_url: baseUrl }, { responseType: 'blob' })
}

// ---- 协同编辑 ----

export function getCollaborators(docId: string) {
  return request.get<CollaboratorInfo[]>(`/documents/${docId}/collaborators`)
}

export function addCollaborators(docId: string, userIds: string[], permission: 'view' | 'edit' = 'edit') {
  return request.post<{ ok: boolean; added: number }>(`/documents/${docId}/collaborators`, { user_ids: userIds, permission })
}

export function updateCollaboratorPermission(docId: string, userId: string, permission: 'view' | 'edit') {
  return request.patch<{ ok: boolean; permission: 'view' | 'edit' }>(`/documents/${docId}/collaborators/${userId}`, { permission })
}

export function removeCollaborator(docId: string, userId: string) {
  return request.delete(`/documents/${docId}/collaborators/${userId}`)
}

// ---- 用户搜索 ----

export function searchUsers(q: string) {
  return request.get<UserSearchResult[]>('/documents/users/search', { params: { q } })
}
