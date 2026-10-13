import request from '../request'

/** 文档中台落地页取件结果（契约：跳转公文助手方案 v3.1 §4.2/§6.1） */
export interface DocAssistImportResult {
  action: 'imported' | 'continue' | 'confirm_import'
  document_id: string | null
  file_version: number | null
  message: string | null
}

/** 取件建稿/续编/对账：幂等键 externalId，哈希口径 docx 文件字节 */
export function importDoc(data: { externalId: string; contentSha256?: string; fileToken: string; confirmImport?: boolean }) {
  return request.post<DocAssistImportResult>('/docassist/import', data)
}

/** 定稿回传结果 */
export interface DocAssistFinalizeResult {
  ok: boolean
  skipped: boolean // 内容相对上次定稿无修改，未发送
  queued: boolean // 回传失败已入重试队列
  newVersionNo: number | null // 中台新版本号（定稿里程碑展示用）
  new_sha256: string | null
  currentWasUpdated: boolean // 中台在编辑期间另有更新（契约 §5.3）
  skippedBaseVersions: number // 上述被跳过的中台新版本数
  message: string | null
}

/** 定稿：导出 docx → save-back 回传中台（服务端持 API-Key，前端不经手凭证） */
export function finalizeDoc(documentId: string) {
  return request.post<DocAssistFinalizeResult>(`/docassist/finalize/${documentId}`)
}

/** 对接配置（系统管理）：baseUrl 明文返回，凭证掩码返回 */
export interface DocAssistConfig {
  baseUrl: string
  apiKeyMasked: string
  apiKeyFromDb: boolean
  configured: boolean
}

export function getDocAssistConfig() {
  return request.get<DocAssistConfig>('/docassist/config')
}

/** 保存对接配置；apiKey 未提交 = 保留现值，空串 = 清除（回落环境变量兜底） */
export function saveDocAssistConfig(data: { baseUrl: string; apiKey?: string; apiKeyNext?: string }) {
  return request.put<DocAssistConfig>('/docassist/config', data)
}
