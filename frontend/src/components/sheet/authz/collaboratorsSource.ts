/**
 * 协作者数据源：把后端文档协作者接口转为 Univer IUser 名单（去 owner，面板候选不应含 owner 自身——
 * Univer 面板自身也会按 currentUser 过滤，这里双保险）。
 * 失败由 SystemAuthzIoService.listCollaborators 捕获（返回空 + console.warn），本函数只做纯转换。
 */
import { getCollaborators } from '../../../api/modules/document'

export function createCollaboratorsSource(docId: string, getOwnerUserId: () => string): () => Promise<{ userID: string; name: string }[]> {
  return async () => {
    const res = await getCollaborators(docId)
    const ownerUserId = getOwnerUserId()
    return (res.data || []).filter(c => String(c.user_id) !== ownerUserId).map(c => ({ userID: String(c.user_id), name: c.display_name || c.username }))
  }
}
