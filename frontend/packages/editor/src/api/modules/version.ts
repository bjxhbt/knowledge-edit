import { editorHttp } from '../client'

export interface VersionItem {
  id: string
  document_id: string
  version_number: number
  title: string
  change_type: string
  version_type: 'work' | 'track'
  parent_version_id: string | null
  change_summary: Record<string, unknown> | null
  // 里程碑版本对应的中台版本号（中台导入/定稿版本有值）——展示 v3 / v3.1 小数标签的依据
  external_version: number | null
  created_at: string
}

export interface VersionDetail extends VersionItem {
  content_html: string
}

export interface VersionDiffResult {
  version_a: number
  version_b: number
  diffs: DiffItem[]
  stats: DiffStats
}

export interface DiffItem {
  type: 'equal' | 'insert' | 'delete' | 'replace' | 'format'
  text_a: string | null
  text_b: string | null
  html_a: string | null
  html_b: string | null
  inline_diffs: { type: string; text: string }[]
}

export interface DiffStats {
  total: number
  equal: number
  inserted: number
  deleted: number
  replaced: number
  similarity: number
}

export function listVersions(docId: string) {
  return editorHttp().get<VersionItem[]>(`/documents/${docId}/versions`)
}

export function getVersion(docId: string, versionNumber: number) {
  return editorHttp().get<VersionDetail>(`/documents/${docId}/versions/${versionNumber}`)
}

export function restoreVersion(docId: string, versionNumber: number) {
  return editorHttp().post(`/documents/${docId}/versions/restore/${versionNumber}`)
}

export function compareVersions(docId: string, versionA: number, versionB: number) {
  return editorHttp().post<VersionDiffResult>(`/documents/${docId}/versions/compare`, {
    version_a: versionA,
    version_b: versionB,
  })
}

export function acceptLatestTrackVersion(docId: string) {
  // version_number 为 null 表示「已阅无修订」直接闭环，未生成新版本
  return editorHttp().post<{ ok: boolean; content_html: string; version_number: number | null }>(`/documents/${docId}/track/accept`)
}

export function rejectLatestTrackVersion(docId: string) {
  return editorHttp().post<{ ok: boolean; content_html: string; version_number: number | null }>(`/documents/${docId}/track/reject`)
}

export function resolveTrackItem(docId: string, contentHtml: string, action: 'accept' | 'reject', changeId?: string) {
  return editorHttp().post<{ ok: boolean; completed: boolean; content_html: string; version_number: number | null }>(`/documents/${docId}/track/resolve-item`, {
    content_html: contentHtml,
    action,
    ...(changeId ? { change_id: changeId } : {}),
  })
}
