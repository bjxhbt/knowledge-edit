/**
 * useCollaboration — Yjs 协同编辑连接 composable
 *
 * 职责：
 *  - 建立与 y-websocket 服务的 WebSocket 连接（短期房间票据 + 到期刷新）
 *  - 管理 Awareness 感知协议（在线协作者与用户颜色）
 *  - 暴露 ydoc / provider 供编辑器以原生 Yjs 绑定（Y.XmlFragment）同步内容
 *
 * 历史说明：早期 WangEditor 无官方 Yjs 绑定，此 composable 曾实现
 * 「Y.Array 块级 HTML 快照 + 三方合并」的伪协同；全站统一 Tiptap 后
 * 内容同步走编辑器原生绑定，该路径已删除。
 */

import { ref, onBeforeUnmount, type Ref } from 'vue'
import * as Y from 'yjs'
import { WebsocketProvider } from 'y-websocket'

// ---- 类型定义 ----

/** 单个协同者的公开信息 */
export interface Collaborator {
  /** 客户端唯一 ID（Yjs clientID） */
  clientId: number
  /** 用户名称 */
  name: string
  /** 分配的颜色（用于光标/标签） */
  color: string
  /** 是否可写（edit 票据 true / view 票据 false），在线名单展示「编辑中/只读」标记 */
  write: boolean
  /** 系统用户 id（awareness 透传；老客户端无此字段为 undefined） */
  userId?: string
}

/** useCollaboration 配置项 */
export interface CollaborationOptions {
  /** 文档唯一 ID（对应后端的 document.id） */
  docId: string
  /** 当前用户名 */
  userName: string
  /** y-websocket 服务地址，默认为开发环境地址 */
  wsUrl?: string
  /** 绑定具体文档的短期 WebSocket 房间票据 */
  authToken?: string
  /** 票据过期时间（毫秒时间戳），用于在断线重连前刷新 */
  authExpiresAt?: number
  /** 刷新 WebSocket 房间票据，避免长时间协同断线后无法重连 */
  refreshAuthToken?: () => Promise<{ token: string; expiresIn: number }>
  /** 权限被撤销/变更后由服务端主动断开时通知上层刷新界面 */
  onAccessRevoked?: (reason: string, provider: WebsocketProvider) => void
  /** 本端是否只读（view 票据）。awareness 的 user.write 置 !readonly：只读端不参与 leader 选举 */
  readonly?: boolean
  /** 当前系统用户 id（透传 awareness user.user_id，供身份识别；缺省不上链） */
  userId?: string
}

/** useCollaboration 返回值 */
export interface CollaborationInstance {
  /** 当前 Yjs 文档实例，供原生协同编辑器绑定 */
  ydoc: Y.Doc
  /** 当前 y-websocket provider，供原生协同编辑器同步内容和光标 */
  provider: WebsocketProvider
  /** Awareness 实例，供在线状态和远程光标使用 */
  awareness: WebsocketProvider['awareness']
  /** 当前用户协同颜色 */
  userColor: string
  /** 在线协作者（不含自己） */
  collaborators: Ref<Collaborator[]>
  /** 连接是否已建立 */
  isConnected: Ref<boolean>
  /** provider 首次 sync 完成（单向置真）——编辑器延迟挂载防空快照写回 */
  isSynced: Ref<boolean>
  /** 本端是否 leader（awareness 中 write=true 的最小 clientID）——leader 负责持久化 */
  isLeader: Ref<boolean>
  /** 断开连接并销毁 Yjs 文档 */
  destroy: () => void
}

// ---- 辅助工具 ----

/** 为用户名生成稳定的蓝色系颜色 */
function generateUserColor(name: string): string {
  const PALETTE = ['#E65100', '#2E7D32', '#1565C0', '#6A1B9A', '#00838F', '#C62828', '#F9A825', '#00695C', '#4527A0', '#AD1457', '#1B5E20', '#BF360C']
  let hash = 0
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash)
  }
  return PALETTE[Math.abs(hash) % PALETTE.length]
}

/** 构建 y-websocket room name：将文档 ID 作为房间名 */
function buildRoomName(docId: string): string {
  return `document-${docId}`
}

// ---- composable 主函数 ----

export function useCollaboration(options: CollaborationOptions): CollaborationInstance {
  const { docId, userName, wsUrl, authToken, authExpiresAt, refreshAuthToken } = options

  // 创建 Yjs 文档实例并连接 WebSocket 提供者
  const ydoc = new Y.Doc()
  const configuredWsUrl = import.meta.env.VITE_WEBSOCKET_URL
  // 开发环境按当前访问的主机名直连协同服务（监听 0.0.0.0）：owner 用 localhost、
  // 局域网同事用 owner 的 IP，都能连上。不能写死 ws://localhost:端口——
  // 同事浏览器里的 localhost 指向他自己的机器，连不上协同服务，sync 永不
  // 触发、正文空白。生产走同源 /ws 反代。
  const effectiveUrl = wsUrl || configuredWsUrl || (import.meta.env.DEV ? `ws://${location.hostname}:48034` : `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${import.meta.env.BASE_URL}ws`)
  const provider = new WebsocketProvider(effectiveUrl, buildRoomName(docId), ydoc, {
    connect: true,
    params: authToken ? { token: authToken } : {},
  })

  // ---- 房间票据刷新 ----

  let authRefreshTimer: ReturnType<typeof setTimeout> | null = null
  let destroyed = false

  async function refreshAuth() {
    if (!refreshAuthToken || destroyed) return
    try {
      const refreshed = await refreshAuthToken()
      if (destroyed) return
      provider.params.token = refreshed.token
      scheduleAuthRefresh(Date.now() + refreshed.expiresIn * 1000)
      // Refreshing an active socket is enough for the next reconnect; only
      // reconnect immediately when the ticket was rejected or the socket is down.
      if (!isConnected.value) provider.connect()
    } catch {
      if (destroyed) return
      authRefreshTimer = setTimeout(() => {
        void refreshAuth()
      }, 30_000)
    }
  }

  function scheduleAuthRefresh(expiresAt: number | undefined) {
    if (authRefreshTimer) clearTimeout(authRefreshTimer)
    if (!refreshAuthToken || !expiresAt) return
    const delay = Math.max(1000, expiresAt - Date.now() - 60_000)
    authRefreshTimer = setTimeout(() => {
      void refreshAuth()
    }, delay)
  }

  scheduleAuthRefresh(authExpiresAt)

  // ---- 响应式状态 ----

  const collaborators = ref<Collaborator[]>([])
  const isConnected = ref(false)
  // provider 首次 sync 完成（单向置真）：编辑器据此延迟挂载，避免在 Yjs 还为空时
  // 渲染空快照并把空段落写回（首尾空行累积坑，见 editor-mount-before-sync 记忆）。
  const isSynced = ref(false)
  // leader 选举：awareness 中 user.write=true 的最小 clientID 负责中性持久化；
  // 只读端（view 票据）write=false，永不当 leader（其保存会被服务端 403）。
  const isLeader = ref(false)

  // ---- 连接状态监听 ----

  provider.on('status', (event: { status: string }) => {
    isConnected.value = event.status === 'connected'
  })

  provider.on('connection-close', (event: CloseEvent | null) => {
    if (event?.code === 4003) {
      options.onAccessRevoked?.(event.reason || '协同权限已变更', provider)
    }
  })

  /** 首次 Yjs sync 完成时置真（命名函数便于 destroy 时 off） */
  function handleProviderSync(synced: boolean) {
    if (synced) isSynced.value = true
  }

  provider.on('sync', handleProviderSync)

  // ---- Awareness 感知协议（在线协作者） ----

  const awareness = provider.awareness
  const userColor = generateUserColor(userName)

  awareness.setLocalState({
    user: {
      name: userName,
      color: userColor,
      // 本端可写标记：leader 选举只取 write=true 的最小 clientID
      write: !options.readonly,
      // 系统用户 id：身份打通（表格保护、后续在线名单身份功能用）；undefined 字段不上链
      user_id: options.userId,
    },
  })

  /**
   * leader 选举：awareness 中 user.write=true 的客户端里 clientID 最小者为 leader。
   * （历史坑：CollaborationCursor 扩展挂载时会以 {name, color} 整体覆盖 user 字段，
   * 编辑器的 awareness 写入必须带回 write 标记，否则挂载后所有端都选不出 leader。）
   */
  function electLeader() {
    let minWriteClientId = Number.POSITIVE_INFINITY
    awareness.getStates().forEach((state, clientId) => {
      if (state.user?.write === true) minWriteClientId = Math.min(minWriteClientId, clientId)
    })
    isLeader.value = minWriteClientId !== Number.POSITIVE_INFINITY && ydoc.clientID === minWriteClientId
  }

  /** 监听其他客户端 Awareness 变化，更新协同者列表并重选 leader */
  function handleAwarenessChange() {
    const states: Collaborator[] = []
    awareness.getStates().forEach((state, clientId) => {
      // 排除自己
      if (clientId !== ydoc.clientID && state.user) {
        states.push({
          clientId,
          name: state.user.name,
          color: state.user.color,
          write: state.user.write === true,
          userId: typeof state.user.user_id === 'string' ? state.user.user_id : undefined,
        })
      }
    })
    collaborators.value = states
    electLeader()
  }

  awareness.on('change', handleAwarenessChange)
  handleAwarenessChange()

  // ---- 生命周期 ----

  function destroy() {
    destroyed = true
    if (authRefreshTimer) clearTimeout(authRefreshTimer)
    awareness.off('change', handleAwarenessChange)
    provider.off('sync', handleProviderSync)
    provider.disconnect()
    ydoc.destroy()
  }

  // 确保组件卸载时清理
  onBeforeUnmount(() => {
    destroy()
  })

  return {
    ydoc,
    provider,
    awareness,
    userColor,
    collaborators,
    isConnected,
    isSynced,
    isLeader,
    destroy,
  }
}
