import request from '../request'
import type { DocumentItem } from './document'

export function listCollabDocuments() {
  return request.get<DocumentItem[]>('/collab/documents')
}

export function importToCollab(sourceDocumentId: string) {
  return request.post<DocumentItem>('/collab/import', { source_document_id: sourceDocumentId })
}

export function saveBackToOriginal(docId: string, contentHtml: string) {
  return request.post('/collab/' + docId + '/save-back', { content_html: contentHtml })
}

/** 定稿回传（文档中台协同副本 + 创建人）：副本回写原文档后强制回传一次中台 */
export function finalizeCollab(docId: string) {
  return request.post<{ ok: boolean; callback: { ok: boolean; status_code: number | null; error: string | null } }>('/collab/' + docId + '/finalize')
}

export interface CollabDiffPreview {
  type: 'equal' | 'insert' | 'delete' | 'replace' | 'format'
  text_a: string | null
  text_b: string | null
  html_a?: string | null
  html_b?: string | null
  inline_diffs?: { type: string; text: string }[]
}

export interface SaveBackConflictPreview {
  conflict: boolean
  source_updated_at: string | null
  baseline_source_updated_at: string | null
  source_html: string
  submitted_html: string
  diff: {
    diffs: CollabDiffPreview[]
    stats: { total: number; equal: number; inserted: number; deleted: number; replaced: number; format_changed: number; similarity: number }
  }
}

/** 只读获取协同稿与源文档差异，不会写入任何一方。 */
export function previewSaveBackConflict(docId: string, contentHtml: string) {
  return request.post<SaveBackConflictPreview>('/collab/' + docId + '/save-back/preview', { content_html: contentHtml })
}

export function saveAsMyDocument(docId: string, title: string, contentHtml: string) {
  return request.post<DocumentItem>('/collab/' + docId + '/save-as-my-document', {
    title,
    content_html: contentHtml,
  })
}

export function getSourceInfo(docId: string) {
  return request.get<{ id: string; title: string; status: string }>('/collab/' + docId + '/source-info')
}

export interface CollaborationTicket {
  token: string
  expires_in: number
  permission: 'edit' | 'view'
}

/** 获取绑定当前协同文档的短期 WebSocket 房间票据。 */
export function getCollaborationTicket(docId: string) {
  return request.get<CollaborationTicket>('/collab/' + docId + '/ws-ticket')
}

// ---- 段落级权限（block-permissions）----

/** 段落授权项（后端 DocumentBlockPermission 行） */
export interface BlockPermissionItem {
  id?: string
  block_id: string
  user_id: string
  can_write: boolean
}

/** 当前用户在指定文档可写的段落 ID → true 映射 */
export function getMyBlockPermissions(docId: string) {
  return request.get<{ permissions: Record<string, boolean> }>(`/collab/${docId}/block-permissions/me`)
}

/** 全文档段落授权列表（仅 owner） */
export function listBlockPermissions(docId: string) {
  return request.get<BlockPermissionItem[]>(`/collab/${docId}/block-permissions`)
}

/** 整体保存段落授权（仅 owner；以本次 items 为准覆盖） */
export function saveBlockPermissions(docId: string, items: BlockPermissionItem[]) {
  return request.put<BlockPermissionItem[]>(`/collab/${docId}/block-permissions`, { items })
}

/** 协同域直接建档（excel 空白工作簿经此入口创建；word 走个人文档导入） */
export function createCollabDocument(title: string, docType: 'word' | 'excel') {
  return request.post<DocumentItem>(`/collab/documents`, { title, doc_type: docType })
}

// ---- 主平台协作人选择（仅 SSO 用户；本地用户走 documents 的本地搜索）----

/** 主平台部门树节点（getOrgSimple 返回的根节点，org 嵌套子部门） */
export interface OrgNode {
  orgNo: string
  orgName: string
  orgLevel: number
  org: OrgNode[] | null
  pno: string
}

/** 主平台部门下用户（getUser 返回）。userNo=稳定标识, username=账号, nickname=姓名 */
export interface PlatformUser {
  userNo: string
  username: string | null
  nickname: string | null
  deptName: string | null
}

/** 查本单位部门树（orgNo 由后端从 SSO 档案 deptParentNo 取） */
export function getOrgTree() {
  return request.get<OrgNode>('/collab/org/tree')
}

/** 查某部门下用户（叶子部门展开） */
export function getOrgUsers(orgNo: string) {
  return request.get<PlatformUser[]>('/collab/org/users', { params: { orgNo } })
}

/** 从主平台选协作人：后端按 userNo 自动建档并写入协作关系 */
export function addCollaboratorsFromPlatform(docId: string, users: { userNo: string; username: string | null; nickname: string | null }[], permission: 'view' | 'edit' = 'edit') {
  return request.post<{ ok: boolean; added: number }>('/collab/' + docId + '/collaborators', { users, permission })
}
