/**
 * 协作者只读接口（sheet 权限管理用）：走 @zhishu/editor 注入的 HTTP 缝。
 * 写操作（增删改权限）在应用域 document api，此包只读名单做展示/判定。
 */
import { editorHttp } from '@zhishu/editor/api/client'

export interface CollaboratorInfo {
  user_id: string
  username: string
  display_name: string | null
  permission: string
  added_at: string
}

export function getCollaborators(docId: string) {
  return editorHttp().get<CollaboratorInfo[]>(`/documents/${docId}/collaborators`)
}
