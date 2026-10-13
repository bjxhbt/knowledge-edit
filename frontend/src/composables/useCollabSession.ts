/**
 * useCollabSession — 协同会话生命周期（阶段3 页面 ts 化）
 *
 * 职责：按文档取票据 → 建立(useCollaboration)会话 → 权限撤销的票据刷新与只读
 * 切换；在线名单（头像堆叠/溢出计数）与协作者名的派生计算。页面保留编辑器
 * 装配、保存与文档 CRUD。
 */
import { computed, ref, shallowRef, type Ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getCollaborationTicket } from '../api/modules/collab'
import { useCollaboration, type CollaborationInstance } from './useCollaboration'
import { useUserStore } from '../stores/user'

/** 在线名单条目：自己排第一 + 其他协作者 */
export interface OnlineUser {
  /** Yjs clientID，天然唯一，作 key 防同名重复 */
  clientId: number
  name: string
  color: string
  write: boolean
  isSelf: boolean
}

export function useCollabSession(options: { currentUserName: Ref<string>; collabReadonly: Ref<boolean> }) {
  const userStore = useUserStore()
  // shallowRef：避免 yjs 实例被深度代理（instance 内部 ref 需保持 .value 访问惯例）
  const collabInstance = shallowRef<CollaborationInstance | null>(null)
  const currentUserName = options.currentUserName
  const collabReadonly = options.collabReadonly

  async function initCollaboration(docId: string): Promise<CollaborationInstance> {
    // Destroy previous instance
    if (collabInstance.value) {
      collabInstance.value.destroy()
      collabInstance.value = null
    }

    currentUserName.value = userStore.user?.display_name || userStore.user?.username || '匿名用户'
    const ticket = (await getCollaborationTicket(docId)).data
    collabReadonly.value = ticket.permission === 'view'
    let accessRefreshInFlight = false
    const instance = useCollaboration({
      docId,
      userName: currentUserName.value,
      userId: String(userStore.user?.id || ''), // awareness 身份透传（表格保护等身份功能用）
      // awareness 的 user.write 标记必须与实际票据权限一致（view → 只读端不参与 leader 选举）
      readonly: collabReadonly.value,
      authToken: ticket.token,
      authExpiresAt: Date.now() + ticket.expires_in * 1000,
      refreshAuthToken: async () => {
        const refreshed = (await getCollaborationTicket(docId)).data
        // 权限变更在下一次票据刷新时同步到编辑器，避免仍以旧的可编辑状态操作。
        collabReadonly.value = refreshed.permission === 'view'
        return { token: refreshed.token, expiresIn: refreshed.expires_in }
      },
      onAccessRevoked: async (reason, provider) => {
        // 后端权限变更会主动关闭旧连接。立即重新取票据，避免 provider
        // 自动用旧票据循环重连；被移除时保留页面但切换为只读，防止继续编辑。
        if (accessRefreshInFlight) return
        accessRefreshInFlight = true
        provider.disconnect()
        try {
          const refreshed = (await getCollaborationTicket(docId)).data
          provider.params.token = refreshed.token
          collabReadonly.value = refreshed.permission === 'view'
          provider.connect()
          ElMessage.warning(collabReadonly.value ? '协同权限已改为只读' : '协同权限已更新')
        } catch {
          collabReadonly.value = true
          provider.disconnect()
          ElMessage.warning(`${reason || '协同权限已撤销'}，当前页面已切换为只读`)
        } finally {
          accessRefreshInFlight = false
        }
      },
    })
    collabInstance.value = instance
    return instance
  }

  // ---- 在线名单 ----
  const onlineUsers = computed<OnlineUser[]>(() => {
    if (!collabInstance.value) return []
    return [
      {
        clientId: collabInstance.value.ydoc.clientID,
        name: currentUserName.value,
        color: collabInstance.value.userColor,
        write: !collabReadonly.value,
        isSelf: true,
      },
      ...collabInstance.value.collaborators.value.map(item => ({ clientId: item.clientId, name: item.name, color: item.color, write: item.write, isSelf: false })),
    ]
  })

  const onlineCount = computed(() => onlineUsers.value.length)

  // 头像堆叠上限，超出折叠为 +N（气泡内始终显示完整名单）
  const MAX_VISIBLE_AVATARS = 5
  const visibleUsers = computed(() => onlineUsers.value.slice(0, MAX_VISIBLE_AVATARS))
  const overflowCount = computed(() => Math.max(0, onlineUsers.value.length - MAX_VISIBLE_AVATARS))

  /** 协同身份（awareness user）：CollaborationCursor 覆盖 awareness 时必须带 write 标记 */
  const collabUser = computed(() => ({
    name: currentUserName.value,
    color: collabInstance.value?.userColor || '#1565C0',
    write: !collabReadonly.value,
  }))

  return {
    collabInstance,
    currentUserName,
    collabReadonly,
    initCollaboration,
    onlineUsers,
    onlineCount,
    visibleUsers,
    overflowCount,
    collabUser,
  }
}

export type CollabSession = ReturnType<typeof useCollabSession>
