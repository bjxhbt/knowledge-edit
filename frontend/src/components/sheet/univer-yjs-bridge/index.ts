import type * as Y from 'yjs'
import { createMutationBus, type ExecutedCommandInfo, type ExecutionOptionsLike } from './mutationBus'
import { createRemoteReplayer } from './remoteReplayer'
import { ensureSnapshot, maybeCompact } from './snapshotSync'
import { createSelectionSync, SELECTION_LOCAL_KEY, type AwarenessLike, type UniverSelectionState } from './selectionSync'
import { SNAPSHOT_MAP_NAME } from './types'

// 桶导出：下游（组件/测试）从桥根模块拿结构名与类型
export { MUTATIONS_ARRAY_NAME, SNAPSHOT_MAP_NAME } from './types'
export type { BridgeMutation } from './types'

/** 远端选区状态快照（排除本地） */
export type RemoteSelectionStates = Map<number, {
  user?: { name?: string; color?: string }
  univerSelection?: UniverSelectionState
}>

export interface UniverYjsBridge {
  /** attachCapture 产出的 onCommandExecuted 包装函数：组件直接把它注册给 univerAPI.onCommandExecuted */
  handleCommandExecuted: (info: ExecutedCommandInfo, options?: ExecutionOptionsLike) => void
  /** 注入真实 executeCommand（onlyLocal 语义）并启动远端回放；组件在 createWorkbook 后调用 */
  bindReplayer: (execute: (mutationId: string, params: Record<string, unknown>) => Promise<unknown> | unknown) => void
  /** 快照初始化：返回应建工作簿的快照数据（首个进入者写入 buildInitial，后进者拿已有） */
  ensureSnapshotFor: (buildInitial: () => unknown) => unknown
  /** leader autosave 压缩钩子：超阈值用 getSnapshot() 全量重写并清空日志 */
  compactIfDue: (getSnapshot: () => unknown) => boolean
  /** 本地选区发布（awareness.univerSelection） */
  publishSelection: (range: UniverSelectionState['range'], sheetId: string) => void
  /** 远端选区注册（组件内绘制彩框） */
  onRemoteSelections: (cb: (states: RemoteSelectionStates) => void) => void
  /** 本地 mutation 被捕获上链时回调（组件 emit('change') → 页面 autosave 触发源） */
  onLocalCaptured: (cb: (entry: { id: string; mutationId: string; params: Record<string, unknown>; ts: number }) => void) => void
  /**
   * 快照被远端压缩重写时通知（组件做整套重建：stop/dispose 旧桥 → disposeUnit → createWorkbook → 新桥）。
   * 桥只负责通知，不自行重建——重建涉及 Univer 实例生命周期，由持有实例的组件层统一处理最可靠。
   */
  onSnapshotReplaced: (cb: () => void) => void
  dispose: () => void
}

/**
 * Univer Yjs 协同桥装配：mutationBus（本地捕获上链）+ remoteReplayer（远端回放）
 * + snapshotSync（初始快照/压缩）+ selectionSync（awareness 选区）。
 *
 * 本地 echo 防护（关键设计）：本地 push 的 mutation 会经 Y.Array observe 同步回流一次重扫；
 * onLocalMutation 回调里立刻 replayer.markPlayed(entry.id) 预标记，重扫时集合命中直接跳过，
 * 根治「本地已执行 + echo 再重放一次」的双执行分歧（insert-row 等结构命令尤其致命）。
 */
export function createUniverYjsBridge(ydoc: Y.Doc, awareness: AwarenessLike): UniverYjsBridge {
  // replayer 需在 bus 之前声明（onLocalMutation 闭包引用）；execute 由 bindReplayer 延迟注入
  let executeRef: ((mutationId: string, params: Record<string, unknown>) => Promise<unknown> | unknown) | null = null
  const replayer = createRemoteReplayer(ydoc, {
    execute: (mutationId, params) => {
      if (!executeRef) throw new Error('[univer-bridge] replayer 未绑定 executeCommand（先调 bindReplayer）')
      return executeRef(mutationId, params)
    },
  })

  const bus = createMutationBus(ydoc, {
    // 本地条目上链前立刻预标记，observe 回流重扫时跳过（见函数头注释）。
    // 此回调只做预标记——对外回调（onLocalCaptured → 组件 emit('change')）若在此派发，
    // Task 9 页面在 change 里同步调 compactIfDue() 时压缩的 getSnapshot() 已含该条效果
    // 而 arr.delete 清的是 push 前长度，条目残留数组 → 远端双重应用（审查 Important）。
    onLocalMutation: entry => {
      replayer.markPlayed(entry.id)
    },
    // 条目已在数组中（arr.push 之后）才派发 onLocalCaptured：压缩口径与数组长度一致
    onLocalMutationCommitted: entry => {
      localCapturedCbs.forEach(cb => cb(entry))
    },
  })

  const remoteSelectionCbs: Array<(states: RemoteSelectionStates) => void> = []
  const localCapturedCbs: Array<(entry: { id: string; mutationId: string; params: Record<string, unknown>; ts: number }) => void> = []
  const selection = createSelectionSync(awareness, {
    onRemoteSelection: states => remoteSelectionCbs.forEach(cb => cb(states)),
  })
  selection.setLocalClientId(ydoc.clientID)

  // 快照压缩通知：observe meta 的 snapshot 键被重写时回调（各端 disposeUnit 后以新快照重建）。
  // initializing 抑制窗：首个进入者 ensureSnapshot 的初始写入本身就会触发 observe，若不抑制，
  // 组件会在 mountWorkbook 中途收到 onSnapshotReplaced → 重建流程再建一个工作簿 → 外层
  // mountWorkbook 继续又建一个（双重渲染 + 单元泄漏）。初始写入只更新 lastSnapshot 不通知。
  const snapshotReplacedCbs: Array<() => void> = []
  const meta = ydoc.getMap(SNAPSHOT_MAP_NAME)
  let lastSnapshot: unknown = meta.get('snapshot')
  let initializing = false
  const onMetaChange = () => {
    const snap: unknown = meta.get('snapshot')
    if (snap && snap !== lastSnapshot) {
      lastSnapshot = snap
      if (!initializing) snapshotReplacedCbs.forEach(cb => cb())
    }
  }
  meta.observe(onMetaChange)

  // attachCapture 的包装函数（一次性）：组件把它注册给 univerAPI.onCommandExecuted；
  // 过滤（type=MUTATION/非 onlyLocal/序列化白名单）已在 mutationBus 内置
  const wrappedCommandExecuted = bus.attachCapture(() => {})
  return {
    handleCommandExecuted: (info, options) => wrappedCommandExecuted(info, options),
    bindReplayer: execute => {
      executeRef = execute
      replayer.start()
    },
    ensureSnapshotFor: buildInitial => {
      initializing = true
      try {
        return ensureSnapshot(ydoc, buildInitial)
      } finally {
        initializing = false
      }
    },
    compactIfDue: getSnapshot => maybeCompact(ydoc, getSnapshot),
    publishSelection: (range, sheetId) => selection.publishLocal(range, sheetId),
    onRemoteSelections: cb => remoteSelectionCbs.push(cb),
    onLocalCaptured: cb => localCapturedCbs.push(cb),
    onSnapshotReplaced: cb => snapshotReplacedCbs.push(cb),
    dispose() {
      // selection：先清 awareness 本地选区（让远端彩框立即消失）再解绑监听。
      // 字段名复用 selectionSync 导出的 SELECTION_LOCAL_KEY，消除字面量重复
      awareness.setLocalStateField(SELECTION_LOCAL_KEY, null)
      selection.dispose()
      replayer.dispose()
      bus.dispose()
      meta.unobserve(onMetaChange)
    },
  }
}
