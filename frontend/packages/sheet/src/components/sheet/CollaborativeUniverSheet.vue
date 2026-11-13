<template>
  <div class="univer-shell">
    <!-- tb-ribbon（表格版工具栏）：仅可编辑态渲染，与文档编辑器工具栏同款；
         只读态不渲染，由页面级只读顶栏承接（同 word 规则） -->
    <SheetRibbon v-if="!readonly" :api="apiRef" :workbook-version="workbookVersion" :title="ribbonTitle" :title-disabled="ribbonTitleDisabled" :saving="ribbonSaving" :can-save="ribbonCanSave" :show-save="ribbonShowSave" :can-manage="ribbonCanManage" @update:title="value => emit('update:ribbonTitle', value)" @back-list="emit('back-list')" @save="emit('ribbon-save')" @file-command="command => emit('ribbon-file-command', command)" @manage-permissions="emit('ribbon-manage-permissions')">
      <template #actions>
        <slot name="ribbon-actions" />
      </template>
    </SheetRibbon>
    <div class="univer-grid-wrap">
      <div ref="containerRef" class="univer-container" />
      <!-- 网格扩容：滚到底继续滚自动加行、滚到最右继续滚自动加列（useGridExpand），无悬浮入口 -->
    </div>
  </div>
</template>

<script setup lang="ts">
// Univer 实例严禁经 Vue 响应式代理（官方警告，代理会破坏内部依赖注入与渲染）：
// univerAPI/bridge/workbookId 存普通变量，Univer 实例存 shallowRef（仅持有引用，不深代理）
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { Univer, IAuthzIoService, IPermissionService, UserManagerService, type IWorkbookData } from '@univerjs/core'
import { UnitAction, UnitObject } from '@univerjs/protocol'
import type { FUniver } from '@univerjs/core/facade'
import { IMarkSelectionService } from '@univerjs/sheets-ui'
import type { ISelectionWithStyle } from '@univerjs/sheets'
import type { WebsocketProvider } from 'y-websocket'
import type * as Y from 'yjs'
import { MUTATIONS_ARRAY_NAME, SNAPSHOT_MAP_NAME } from './univer-yjs-bridge'
import { createUniverYjsBridge, type RemoteSelectionStates, type UniverYjsBridge } from './univer-yjs-bridge'
import { createSystemAuthzIoService } from './authz/SystemAuthzIoService'
import { createCollaboratorsSource } from './authz/collaboratorsSource'
import { createSheetUniver, ensureMinGridSize } from './univerSetup'
import SheetRibbon from './SheetRibbon.vue'
import { useGridExpand } from './useGridExpand'

const props = defineProps<{
  ydoc: Y.Doc
  provider: WebsocketProvider
  readonly: boolean
  userName: string
  userColor: string
  /** 当前登录用户 id（Univer 保护权限判定用，随 setCurrentUser 写入 Univer） */
  currentUserId: string
  /** 文档 owner 用户 id（保护规则 onlyMe 判定与配置权限制） */
  ownerUserId: string
  /** 当前用户是否超管（与 owner 同权） */
  isSuperAdmin?: boolean
  /** 导入 xlsx 等场景的初始快照（仅首个进入者生效，后进者以房间已有快照为准） */
  initialSnapshot?: unknown
  /** 以下 4 项透传 SheetRibbon：标题（v-model:ribbon-title）与保存态（只读态工具栏不渲染） */
  ribbonTitle?: string
  ribbonTitleDisabled?: boolean
  ribbonSaving?: boolean
  ribbonCanSave?: boolean
  /** 创建者入口：透传 SheetRibbon 显示「协作权限管理」按钮 */
  ribbonCanManage?: boolean
  /** 保存入口开关（协同传 false——数据实时持久化，无保存概念） */
  ribbonShowSave?: boolean
}>()

const emit = defineEmits<{
  /** 本地 mutation 被捕获上链时触发（Task 9 页面 autosave 的触发源；payload 为当前工作簿快照） */
  (e: 'change', snapshot: IWorkbookData | null): void
  (e: 'unmounted'): void
  (e: 'update:ribbonTitle', value: string): void
  (e: 'back-list'): void
  (e: 'ribbon-save'): void
  (e: 'ribbon-file-command', command: 'save' | 'export'): void
  (e: 'ribbon-manage-permissions'): void
}>()

const containerRef = ref<HTMLDivElement | null>(null)
// shallowRef：Univer 实例不进深响应（官方警告）
const univerRef = shallowRef<Univer | null>(null)
// SheetRibbon 的 api 入参：onMounted 装配完成后才有值（shallowRef 传递，不深代理）
const apiRef = shallowRef<FUniver | null>(null)
// 网格动态扩容：滚到底继续滚自动加行、滚到最右继续滚自动加列（只读态关闭）
const { attachWheel } = useGridExpand({
  getUniver: () => univerRef.value,
  getApi: () => apiRef.value,
  enabled: () => !props.readonly,
})
// 工作簿重建代数：SheetRibbon 的选区钩子按 unitId 判重（unitId 重建后不变），
// 重建时递增此值作为外部重挂信号
const workbookVersion = ref(0)
// 以下均为普通变量，严禁进 Vue 响应式
let univerAPI: FUniver | null = null
let bridge: UniverYjsBridge | null = null
let workbookId: string | null = null
let commandDisposable: { dispose: () => void } | null = null
let selectionDisposable: { dispose: () => void } | null = null
let disposed = false
// 远端协作者选区彩框：clientId → MarkSelectionService 返回的 shape id。
// addShape 内部自产随机 id（不可指定），须自存映射才能按 client 更新/移除。
const remoteShapeIds = new Map<number, string>()
// 远端彩框 shape id 固定前缀（MarkSelectionRenderController 遍历 shapeMap 时便于识别本组件来源）
const REMOTE_SHAPE_PREFIX = 'collab-remote-selection'
// 页面注册的远端选区回调：存组件层而非桥上——快照压缩重建会换新桥，存桥上会随旧桥一起丢失
let remoteSelectionCb: ((states: RemoteSelectionStates) => void) | null = null

function buildBlankSnapshot(): IWorkbookData {
  return {
    id: 'collab-sheet',
    sheetOrder: ['sheet-1'],
    name: '工作簿1',
    sheets: {
      'sheet-1': {
        id: 'sheet-1',
        name: 'Sheet1',
        // 默认小网格（对标腾讯文档 200 行 × A–Z）：滚到边缘继续滚即自动追加，
        // 或用网格右下角「＋ 行 / ＋ 列」入口自选数量；xlsx 导入按文件实际尺寸不走这里
        rowCount: 200,
        columnCount: 26,
        cellData: {},
        status: 1,
      },
    },
  } as unknown as IWorkbookData
}

function getSnapshot(): IWorkbookData | null {
  return univerAPI?.getActiveWorkbook()?.getSnapshot() ?? null
}

/** 创建桥并接线（首次挂载与快照压缩重建共用） */
function createBridge(): UniverYjsBridge {
  const b = createUniverYjsBridge(props.ydoc, props.provider.awareness)
  // 本地 mutation 被捕获上链 → emit('change')（页面 autosave 触发源）
  b.onLocalCaptured(() => emit('change', getSnapshot()))
  // 远端压缩重写快照 → 整套重建（见 rebuildAfterCompact）
  b.onSnapshotReplaced(() => {
    if (!disposed) rebuildAfterCompact()
  })
  // 重建换新桥时把页面注册的远端选区回调带到新桥（回调存组件层，不随旧桥丢失）
  if (remoteSelectionCb) b.onRemoteSelections(remoteSelectionCb)
  return b
}

/** 把桥接到 univerAPI：命令捕获（readonly 不接）+ 本地选区发布 + 远端回放 execute + 远端选区彩框 */
function wireBridge(b: UniverYjsBridge) {
  if (!univerAPI) return
  const fWorkbook = univerAPI.getActiveWorkbook()
  // 只读权限（规格 §8.3）双重保险之一：readonly 时不接 attachCapture，桥不捕获本地 mutation
  if (!props.readonly) {
    commandDisposable = univerAPI.onCommandExecuted((info, options) => {
      b.handleCommandExecuted(info as never, options as never)
    })
  }
  // 本地选区发布（awareness 彩框）：selectionSync 已按 awareness change 节流，此处不需 debounce。
  // readonly 用户不发布（远端不应看到只读访客的选区）；首次挂载 selections 可能为空数组，跳过。
  if (!props.readonly && fWorkbook) {
    selectionDisposable = fWorkbook.onSelectionChange(selections => {
      const range = selections[0]
      const sheetId = fWorkbook.getActiveSheet()?.getSheetId()
      if (!range || !sheetId) return
      b.publishSelection({ startRow: range.startRow, startColumn: range.startColumn, endRow: range.endRow, endColumn: range.endColumn }, sheetId)
    })
  }
  // 远端回放：executeCommand(onlyLocal)——回放执行不会再被捕获上链（mutationBus 过滤 onlyLocal）
  b.bindReplayer((mutationId, params) => univerAPI!.executeCommand(mutationId, params as never, { onlyLocal: true }))
  // 远端选区彩框（IMarkSelectionService）：每个 client 一个 shape，更新先删旧再画新，离开即删
  b.onRemoteSelections(states => renderRemoteSelections(states))
}

/** 远端协作者彩框绘制：state 带 univerSelection 的画/更新彩框，state 消失（离开/清空）的移除。
 *  颜色优先 awareness 的 state.user.color，兜底 props.userColor（props 随 I-1 消费）。 */
function renderRemoteSelections(states: RemoteSelectionStates) {
  if (!univerRef.value) return
  // 经依赖注入取 MarkSelectionService（FUniver/FWorkbook 无公开暴露；Univer.__getInjector 是官方内部入口）
  const markSelection = univerRef.value.__getInjector().get(IMarkSelectionService)
  if (!markSelection) return
  // 1. 本轮 state 里没有的 client：用户离开或清空选区 → 移除彩框
  for (const [clientId, shapeId] of remoteShapeIds) {
    if (!states.has(clientId)) {
      markSelection.removeShape(shapeId)
      remoteShapeIds.delete(clientId)
    }
  }
  // 2. 带 univerSelection 的 client：先删旧 shape 再画新（addShape 每次生成新随机 id）
  for (const [clientId, state] of states) {
    const oldShapeId = remoteShapeIds.get(clientId)
    if (oldShapeId) {
      markSelection.removeShape(oldShapeId)
      remoteShapeIds.delete(clientId)
    }
    const sel = state.univerSelection
    if (!sel) continue // 选区已清空但人还在：只移除不重画
    const color = state.user?.color || props.userColor
    const shape: ISelectionWithStyle = {
      range: sel.range,
      primary: null,
      style: {
        strokeWidth: 2,
        stroke: color,
        fill: 'rgba(0, 0, 0, 0)', // 协作者彩框只描边不填充，避免遮盖内容
        widgets: {},
        strokeDash: 6,
      },
    }
    const newShapeId = markSelection.addShape(shape, [REMOTE_SHAPE_PREFIX])
    if (newShapeId) remoteShapeIds.set(clientId, newShapeId)
  }
}

/** 拆掉桥的接线（保留 Univer 实例与插件，供重建复用） */
function unwireBridge(b: UniverYjsBridge) {
  commandDisposable?.dispose()
  commandDisposable = null
  selectionDisposable?.dispose()
  selectionDisposable = null
  // 远端彩框清空：shape id 映射组件级持有，重建后由新的 onRemoteSelections 通知重画
  if (univerRef.value) {
    univerRef.value.__getInjector().get(IMarkSelectionService)?.removeAllShapes()
  }
  remoteShapeIds.clear()
  b.dispose()
}

/** 从 Yjs 快照建工作簿（ensureSnapshot 首人写入/后进者取已有）并应用只读权限 */
function mountWorkbook(b: UniverYjsBridge) {
  if (!univerAPI) return
  const snapshot = b.ensureSnapshotFor(() => props.initialSnapshot ?? buildBlankSnapshot())
  const fWorkbook = univerAPI.createWorkbook(ensureMinGridSize(snapshot as IWorkbookData) as Partial<IWorkbookData>)
  workbookId = fWorkbook.getId()
  // 只读权限（规格 §8.3）双重保险之二：setEditable(false) 挂 WorkbookEditablePermission 拦 UI 编辑。
  // 0.25.1 FWorkbook.setEditable 已确认存在（permission point 方案，非幂等 UI 开关）
  if (props.readonly) fWorkbook.setEditable(false)
}

onMounted(() => {
  if (!containerRef.value) return
  /** 远端保护授权变更 → 重判受影响 permissionId 的权限点（IPermissionService 直写）
   *  range 类权限点 id 形如 `${SelectRange}.${UnitAction}.${pid}`（不含 unitId/subUnitId，见
   *  RangeProtectionPermissionEditPoint 构造），可直构字符串刷新；权限点更新会经
   *  permissionPointUpdate$ 触发 RangeProtectionCache 清缓存重算，编辑拦截即时生效。
   *  updatePermissionPoint 对未注册的点为 no-op（规则尚未建立时安全）。 */
  const refreshProtectionPoints = (pids: string[]) => {
    if (!univerRef.value) return
    const permissionService = univerRef.value.__getInjector().get(IPermissionService)
    const actions = [UnitAction.Edit, UnitAction.View, UnitAction.ManageCollaborator, UnitAction.Delete]
    pids.forEach(pid => {
      void authzService!.allowed({ objectID: pid, unitID: workbookId ?? '', objectType: UnitObject.SelectRange, actions }).then(list => {
        list.forEach(a => {
          if (a.action !== undefined && a.allowed !== undefined) {
            permissionService.updatePermissionPoint(`${UnitObject.SelectRange}.${a.action}.${pid}`, a.allowed)
          }
        })
      })
    })
  }
  // 授权服务（普通变量，严禁进 Vue 响应式；Y.Map 随 ydoc 生命周期，无需 dispose）：
  // 覆盖官方 mock AuthzIoLocalService（官方注明仅测试用），保护规则存 Y.Map 随协同同步
  const authzService = createSystemAuthzIoService({
    ydoc: props.ydoc,
    currentUserId: props.currentUserId,
    ownerUserId: props.ownerUserId,
    isSuperAdmin: props.isSuperAdmin === true,
    getCollaborators: createCollaboratorsSource(/* docId 从房间名反解（y-websocket 属性名全小写 roomname） */ props.provider.roomname.replace(/^document-/, ''), () => props.ownerUserId),
    // owner 端改名单同步过来时重刷权限点（I-1：update 不产生 mutation，ruleChange$ 不会触发）
    onProtectionsChanged: pids => refreshProtectionPoints(pids),
  })

  // Univer 装配（locale/preset 全家桶/CSS）收口在 univerSetup.ts，本组件只管协同与权限。
  // 时序说明：旧实现「先 setCurrentUser 再注册插件」防御的官方 mock AuthzIoLocalService
  // 已被本服务的 useValue 覆盖排除（永不实例化），故新时序 createUniver → setCurrentUser
  // → mountWorkbook 安全（SystemAuthzIoService 调用时实时读入参，无构造期快照问题）。
  const { univer, univerAPI: api } = createSheetUniver(containerRef.value, {
    override: [[IAuthzIoService, { useValue: authzService }]],
  })
  univerRef.value = univer
  univerAPI = api
  apiRef.value = api

  // Univer 当前用户 = 系统用户（保护权限判定、批注面板「自己」过滤的依据）
  univer.__getInjector().get(UserManagerService).setCurrentUser({ userID: props.currentUserId, name: props.userName, avatar: '' })

  // 顺序固定：先建工作簿（快照数据先行落地）再接桥启动回放——
  // bindReplayer 会 start 并重放既有 mutation 日志（后进者追赶），若工作簿尚不存在，
  // executeCommand 会静默失败，后进者将永久错过这些增量
  bridge = createBridge()
  mountWorkbook(bridge)
  wireBridge(bridge)
  // 网格滚边自动扩容：canvas 的 wheel 事件冒泡到容器（监听用闭包实时取实例，重建免疫）
  if (containerRef.value) attachWheel(containerRef.value)
})

/**
 * 快照被远端 leader 压缩重写后的整套重建（组件层负责，桥只通知）：
 * 1. 停命令监听 + dispose 旧桥（防旧 replayer 对满数组重扫造成双重应用）
 * 2. disposeUnit 卸掉旧工作簿（旧 mutation 日志的效果已并入新快照）
 * 3. 以新快照重建工作簿 + 新桥（Univer 实例与插件不重建——preset 注册是一次性动作）。
 *    与 onMounted 同序：先 mountWorkbook 后 wireBridge（回放要等工作簿就绪）。
 */
function rebuildAfterCompact() {
  if (!bridge || !univerAPI) return
  unwireBridge(bridge)
  bridge = null
  if (workbookId) {
    univerAPI.disposeUnit(workbookId)
    workbookId = null
  }
  bridge = createBridge()
  mountWorkbook(bridge)
  wireBridge(bridge)
  // unitId 不变但工作簿实例已换：通知 SheetRibbon 强制重挂选区状态钩子
  workbookVersion.value++
}

onBeforeUnmount(() => {
  // 卸载顺序固定（规格 §8.1）：桥 dispose → disposeUnit → univer.dispose →（页面负责 collab.destroy）
  disposed = true
  if (bridge) unwireBridge(bridge)
  bridge = null
  if (univerAPI && workbookId) {
    univerAPI.disposeUnit(workbookId)
    workbookId = null
  }
  univerAPI = null
  univerRef.value?.dispose()
  univerRef.value = null
  emit('unmounted')
})

defineExpose({
  getSnapshot,
  /** SheetRibbon/协作权限对话框用：取 Univer Facade（普通变量，禁止进响应式） */
  getApi: () => univerAPI,
  /** leader autosave 入口：mutation 日志超阈值时压缩（重写快照+清日志），各端（含本端）触发重建 */
  compactIfDue: () => bridge?.compactIfDue(() => getSnapshot()) ?? false,
  /** 本地选区发布已内置于 wireBridge（fWorkbook.onSelectionChange），此处仅留桥直接入口（诊断用） */
  publishSelection: (range: { startRow: number; startColumn: number; endRow: number; endColumn: number }, sheetId: string) => bridge?.publishSelection(range, sheetId),
  /** 远端选区注册已内置于 wireBridge（彩框自绘），此处保留页面自定义消费入口（回调存组件层，压缩重建换新桥后自动重挂） */
  onRemoteSelections: (cb: (states: RemoteSelectionStates) => void) => {
    remoteSelectionCb = cb
    bridge?.onRemoteSelections(cb)
  },
  /** 诊断：当前 mutation 日志长度 */
  mutationLogLength: () => props.ydoc.getArray(MUTATIONS_ARRAY_NAME).length,
  /** 房间是否已有初始快照（ensureSnapshotFor 首个进入者写入并置位，Yjs 持久化后恒 true）。
   *  页面「导入 xlsx」据此拦截：已初始化的房间 ensureSnapshotFor 恒走「已有快照」分支，
   *  导入快照会被静默丢弃——须在写 sessionStorage/reload 前诚实提示（Task 12 审查 I-1）。 */
  isRoomInitialized: () => props.ydoc.getMap(SNAPSHOT_MAP_NAME).get('initialized') === true,
})
</script>

<style scoped>
/* 工具栏在上、网格在下：shell 独占宿主给到的整块高度（同 word 编辑器的 wrapper 规则） */
.univer-shell {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.univer-grid-wrap {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
}
.univer-container {
  flex: 1;
  min-height: 0;
  width: 100%;
}
</style>
