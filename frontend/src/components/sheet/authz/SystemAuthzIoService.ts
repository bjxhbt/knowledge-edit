/**
 * SystemAuthzIoService — Univer 保护行列授权体系的系统用户实现
 *
 * 覆盖官方 mock（AuthzIoLocalService，官方注明仅测试用）：
 *  - 授权数据存 ydoc 的 Y.Map 'univer-protections'，随协同链路实时同步与持久化
 *  - allowed() 按当前系统用户判定；listCollaborators() 接系统协作者
 *  - 配置权（设置/删除/改协作者）仅文档 owner（创建者）；super_admin 仅保留编辑权
 *  - onlyMe 语义 = 文档 owner / super_admin；someCollaborator = 名单内用户
 *  - read scope：noOneElseCanView → 仅名单内/owner 可见（Univer 据此跳过单元格渲染）
 *
 * 注意：本服务各方法在调用时实时读 currentUser 等入参（deps），不做构造期快照——
 * AuthzIoLocalService 构造即 _initDefaultUser，DI 初始化早于组件 setCurrentUser。
 */
import type * as Y from 'yjs'
import type { IAuthzIoService } from '@univerjs/core'
import { ObjectScope, UnitObject, UnitRole, UnitAction } from '@univerjs/protocol'

export const PROTECTIONS_MAP_NAME = 'univer-protections'

/** Y.Map 条目：permissionId → AuthzEntry */
export interface AuthzEntry {
  /** ObjectScope 数值：OneSelf=2 仅 owner/超管；SomeCollaborator=0 名单内 */
  scopeEdit: number
  /** ObjectScope 数值：AllCollaborator=1 全员可见（默认）；SomeCollaborator=0 仅名单内可见 */
  scopeRead: number
  /** 指定可编辑用户（someCollaborator 时非空；read=SomeCollaborator 时同时是可见名单） */
  collaborators: { userID: string; name: string }[]
}

export interface SystemAuthzDeps {
  ydoc: Y.Doc
  currentUserId: string
  ownerUserId: string
  isSuperAdmin: boolean
  getCollaborators: () => Promise<{ userID: string; name: string }[]>
  /** 远端保护授权变更通知（pid 列表）：owner 改名单后 Y.Map update 同步到本端但不会产生
   *  mutation，Univer 权限点不会重判——组件借此回调按 pid 重刷权限点（I-1）。
   *  本端自己写入的 pid 不通知（本端写路径已自带刷新链路） */
  onProtectionsChanged?: (pids: string[]) => void
}

/** UnitAction.View=0：可见性动作，走 read scope 独立判定链（见 judge） */
const ACT_VIEW = UnitAction.View

function generatePermissionId(): string {
  let id = ''
  for (let i = 0; i < 8; i++) id += Math.random().toString(36).charAt(2)
  return id
}

/** Y.Map 条目形状防御：脏数据按未知条目处理（返回 null）。旧条目无 scopeRead（read 恒放行时代）按 AllCollaborator 兜底 */
function asEntry(v: unknown): AuthzEntry | null {
  if (!v || typeof v !== 'object') return null
  const e = v as Partial<AuthzEntry>
  if (typeof e.scopeEdit !== 'number' || !Array.isArray(e.collaborators)) return null
  return {
    scopeEdit: e.scopeEdit,
    scopeRead: typeof e.scopeRead === 'number' ? e.scopeRead : ObjectScope.AllCollaborator,
    collaborators: e.collaborators.filter(c => c && typeof c.userID === 'string'),
  }
}

function toIUser(c: { userID: string; name: string }) {
  return { userID: c.userID, name: c.name, avatar: '' }
}

export function createSystemAuthzIoService(deps: SystemAuthzDeps): IAuthzIoService {
  const map = deps.ydoc.getMap<AuthzEntry>(PROTECTIONS_MAP_NAME)
  // 本端写入标记：writeEntry 写前登记 pid，observe 据此区分本端 set 的同步回流与远端变更
  const localWritePids = new Set<string>()

  // 配置权限（仅文档 owner=创建者）：id 空串视为无效（规格：ownerUserId 取不到时按「无人可配置」处理，
  // 防止 owner 未传时全员被误判为 owner——空 === 空 的坑）。super_admin 不在配置权内（用户决策：
  // 仅创建者能设置保护规则），但 judge() 的编辑权放行仍含超管
  const isConfigAllowed = () => !!deps.ownerUserId && !!deps.currentUserId && deps.currentUserId === deps.ownerUserId

  /** 核心：permissionId + action → 是否放行 */
  function judge(pid: string, action: number): boolean {
    const entry = asEntry(map.get(pid))
    if (!entry) return true // 无授权对象 = 默认可编辑（与 mock 语义一致）
    // View（可见性）走独立链路：read=SomeCollaborator（noOneElseCanView）时仅名单内可见，
    // owner 恒可见；超管不在名单内则不可见（编辑权不等于查看隐藏内容的权利）。
    // View=false 会被 Univer SheetPermissionViewModelController 用于跳过单元格内容渲染（隐藏）
    if (action === ACT_VIEW) {
      if (entry.scopeRead === ObjectScope.SomeCollaborator) {
        return deps.currentUserId === deps.ownerUserId || entry.collaborators.some(c => c.userID === deps.currentUserId)
      }
      return true
    }
    // owner 对其余动作放行（设置保护者不受自身所设限制，两条 scope 规则均覆盖——见判定矩阵测试）
    if (!!deps.ownerUserId && deps.currentUserId === deps.ownerUserId) return true
    // 配置类动作（Delete/ManageCollaborator）仅 owner：超管编辑权不含配置权，名单内用户只有
    // 编辑权——否则被授权者右键即可移除保护范围使保护失效（I-2）
    if (action === UnitAction.Delete || action === UnitAction.ManageCollaborator) return false
    // 超管对编辑类动作放行（编辑权保留）
    if (deps.isSuperAdmin === true && !!deps.currentUserId) return true
    // 其余动作（Edit）与编辑同权判定
    if (entry.scopeEdit === ObjectScope.OneSelf) return false // OneSelf = 仅 owner/超管（已在上方放行）
    return entry.collaborators.some(c => c.userID === deps.currentUserId)
  }

  function writeEntry(pid: string, scopeEdit: number, scopeRead: number, collaborators: { userID: string; name: string }[]) {
    // 本端标记必须赶在 set 之前：Y.Map set 的同步回流中 observe 即触发（I-1）
    localWritePids.add(pid)
    map.set(pid, { scopeEdit, scopeRead, collaborators })
  }

  // 远端授权变更 → 通知组件重判权限点（I-1）。ruleChange$ 只由 mutation 触发，owner 改名单走
  // update() 不产生 mutation，其他在线端的权限点不会重判——被授权者要刷新页面才生效。
  // observe 对本端 set 的回流同样触发，靠 localWritePids 区分：全为本端写入则跳过
  map.observe(event => {
    const remote: string[] = []
    for (const [pid, change] of event.keys) {
      if (change.action !== 'update' && change.action !== 'add') continue // delete 的规则已随 mutation 链路清理
      // 本端写入的 pid：清掉标记，不计入远端通知
      if (localWritePids.has(pid)) localWritePids.delete(pid)
      else remote.push(pid)
    }
    if (remote.length) deps.onProtectionsChanged?.(remote)
  })

  /** 从 Univer 面板保存载荷提取 scope/collaborators（selectRangeObject 与 worksheetObject 同构） */
  function extractFromCreate(config: Record<string, unknown>): { scopeEdit: number; scopeRead: number; collaborators: { userID: string; name: string }[] } {
    const obj = (config.selectRangeObject ?? config.worksheetObject ?? {}) as {
      collaborators?: { role: number; subject?: { userID: string; name: string } }[]
      scope?: { edit?: number; read?: number }
    }
    const scopeEdit = obj.scope?.edit ?? ObjectScope.OneSelf
    // 面板 viewState=NoOneElseCanView → scope.read=SomeCollaborator（可见者=协作者名单）；缺省按全员可见
    const scopeRead = obj.scope?.read ?? ObjectScope.AllCollaborator
    // 只记 Editor 角色的用户（面板 designedUserCanEdit 时每人 role=Editor）
    const collaborators = (obj.collaborators ?? []).filter(c => c.role === UnitRole.Editor && c.subject?.userID).map(c => ({ userID: c.subject!.userID, name: c.subject!.name || c.subject!.userID }))
    return { scopeEdit, scopeRead, collaborators }
  }

  /** allowed 实现（独立局部函数，供 batchAllowed 复用，避免对象字面量 this 绑定歧义） */
  async function allowedImpl(config: Parameters<IAuthzIoService['allowed']>[0]) {
    return config.actions.map(action => ({ action, allowed: judge(config.objectID, action as number) }))
  }

  return {
    async create(config) {
      // 配置门禁（补丁 B）：非 owner/超管不写 Y.Map。抛错而非返回空串——Univer 面板保存流程
      // 拿到 pid 后会无条件执行 SetWorksheetPermissionPointsCommand / AddRangeProtectionMutation，
      // 空串 pid 的规则仍会被写入 rule model 并随快照同步，成为面板不可见、无法管理的幽灵规则；
      // 抛错使面板 await create(...) 的保存流程在此中止（async onClick 无 try/catch，错误停在
      // console），空 pid 永不进入下游命令
      if (!isConfigAllowed()) {
        console.warn('[sheet-authz] 非文档 owner/超管，禁止创建保护规则')
        throw new Error('[sheet-authz] 仅文档 owner/超管可配置保护规则')
      }
      const pid = generatePermissionId()
      const { scopeEdit, scopeRead, collaborators } = extractFromCreate(config as unknown as Record<string, unknown>)
      writeEntry(pid, scopeEdit, scopeRead, collaborators)
      return pid
    },
    allowed: allowedImpl,
    async batchAllowed(configs) {
      const results = await Promise.all(
        configs.map(async config => ({
          unitID: config.unitID,
          objectID: config.objectID,
          actions: await allowedImpl(config),
        })),
      )
      return results
    },
    async update(config) {
      // 配置门禁（补丁 B）：非 owner/超管静默不写 Y.Map
      if (!isConfigAllowed()) return
      const entry = asEntry(map.get(config.objectID))
      if (!entry) return
      const scope = (config.scope ?? {}) as { edit?: number; read?: number }
      const collabReq = config.collaborators as { collaborators?: { role: number; subject?: { userID: string; name: string } }[] } | undefined
      const nextScopeEdit = scope.edit ?? entry.scopeEdit
      const nextScopeRead = scope.read ?? entry.scopeRead
      const nextCollaborators = collabReq?.collaborators ? collabReq.collaborators.filter(c => c.role === UnitRole.Editor && c.subject?.userID).map(c => ({ userID: c.subject!.userID, name: c.subject!.name || c.subject!.userID })) : entry.collaborators
      writeEntry(config.objectID, nextScopeEdit, nextScopeRead, nextCollaborators)
    },
    async listCollaborators(config) {
      // permissionId → 已授权名单（面板回显，role=Editor）
      const entry = asEntry(map.get(config.objectID))
      if (entry) {
        return entry.collaborators.map(c => ({ id: c.userID, role: UnitRole.Editor, subject: toIUser(c) }))
      }
      // 工作簿 unitId → 全部协作者（面板「添加人员」候选），仅 owner/超管可见
      if (!isConfigAllowed()) return []
      try {
        const list = await deps.getCollaborators()
        return list.map(c => ({ id: c.userID, role: UnitRole.Editor, subject: toIUser(c) }))
      } catch (e) {
        console.warn('[sheet-authz] 协作者列表获取失败，返回空', e)
        return []
      }
    },
    // 「查看所有保护范围」面板渲染已设保护列表：objectIDs 为 Univer 全部保护规则
    // permissionId 列表，Y.Map 里存在的条目才返回（面板实际消费 objectID/actions/creator?.name）
    async list(config) {
      return config.objectIDs
        .filter(pid => asEntry(map.get(pid)))
        .map(pid => {
          const entry = asEntry(map.get(pid))!
          const actions = config.actions.map(action => ({ action, allowed: judge(pid, action as number) }))
          return {
            objectID: pid,
            unitID: config.unitID,
            objectType: UnitObject.SelectRange,
            name: '',
            // strategies 必须按 actions 回填（I-3）：面板（SheetPermissionDialog 等）对已有 pid 直接
            // `list(...)[0].strategies.reduce(...)` 消费，空数组的后果是权限项全部不渲染（checkbox 全空）；
            // 面板按 `role !== UnitRole.Owner` 推导 allowed——Editor=放行 / Owner=拒绝
            strategies: actions.map(a => ({ action: a.action, role: a.allowed ? UnitRole.Editor : UnitRole.Owner })),
            actions,
            shareOn: false,
            shareRole: UnitRole.Reader,
            shareScope: 0,
            creator: undefined,
            // IPermissionPoint 必填字段（面板不读，但类型契约要求）：回填本服务实际存储的双侧 scope
            scope: { edit: entry.scopeEdit, read: entry.scopeRead },
          }
        })
    },
    async listRoles() {
      return { roles: [], actions: [] }
    },
    async deleteCollaborator() {},
    async updateCollaborator() {},
    async createCollaborator() {},
    async putCollaborators() {},
  } as IAuthzIoService
}
