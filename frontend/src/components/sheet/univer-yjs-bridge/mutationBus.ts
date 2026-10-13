import type * as Y from 'yjs'
import type { BridgeMutation } from './types'
import { MUTATIONS_ARRAY_NAME } from './types'

// 下游（测试/Task 5-8）从本模块拿数据结构名；定义在 types.ts，此处转发导出
export { MUTATIONS_ARRAY_NAME, SNAPSHOT_MAP_NAME } from './types'
export type { BridgeMutation } from './types'

/** Univer CommandType.MUTATION 的枚举值（@univerjs/core 0.25.x 为 2），避免引包只为一个常量 */
const UNIVER_MUTATION_TYPE = 2

/**
 * mutation 条目 id 生成：承担远端回放幂等去重（replayer.markPlayed 按 id 跳过），
 * 必须全局唯一。安全上下文用 crypto.randomUUID；非安全上下文（HTTP 明文/内网 IP 访问等
 * randomUUID 不存在）回退到时间戳+随机串（同 blockPermissionUtils.generateBlockId 的守卫模式）。
 */
function generateMutationId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID()
  return `m-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
}

export interface ExecutedCommandInfo {
  id: string
  type?: number
  params?: Record<string, unknown>
}

export interface ExecutionOptionsLike {
  onlyLocal?: boolean
  fromCollab?: boolean
  [key: string]: unknown
}

export type ExecutedCommandHandler = (info: ExecutedCommandInfo, options?: ExecutionOptionsLike) => void

export function createMutationBus(
  ydoc: Y.Doc,
  opts: {
    /** arr.push 之前触发：仅供回流前预标记（markPlayed）等必须赶在 observe 回流前的动作 */
    onLocalMutation?: (m: BridgeMutation) => void
    /** arr.push 完成之后触发：条目已在数组中，供派发对外回调（emit change 等）——
     *  若消费者在回调里同步做 compactIfDue 等压缩，快照与数组清空的长度口径一致，条目不会残留 */
    onLocalMutationCommitted?: (m: BridgeMutation) => void
  } = {},
) {
  const arr = ydoc.getArray<BridgeMutation>(MUTATIONS_ARRAY_NAME)
  let disposed = false

  function push(mutationId: string, params: Record<string, unknown>): BridgeMutation | null {
    if (disposed) return null
    // 序列化白名单校验：不可 JSON 化的 params 宁可丢一条也不上链脏数据
    try {
      JSON.stringify(params)
    } catch (e) {
      console.warn('[univer-bridge] mutation params 不可序列化，已拦截', mutationId, e)
      return null
    }
    const entry: BridgeMutation = {
      id: generateMutationId(),
      mutationId,
      params,
      ts: Date.now(),
    }
    // 先通知再上链：arr.push 会同步触发 observe 回流重扫，onLocalMutation 的消费方（桥装配）
    // 必须赶在回流前完成 replayer.markPlayed 预标记，否则本地 echo 仍会被重放一次（双执行分歧）。
    // 该回调严禁派发对外回调（如组件 emit('change')）：压缩等下游逻辑若在 push 前介入，
    // 会以「不含本条」的长度清空数组而快照却已含本条效果，条目残留导致远端双重应用——
    // 对外通知一律走 onLocalMutationCommitted（arr.push 之后）。
    opts.onLocalMutation?.(entry)
    arr.push([entry])
    opts.onLocalMutationCommitted?.(entry)
    return entry
  }

  /**
   * 包装 onCommandExecuted 回调（装饰器）：返回的包装函数由调用方接到 univerAPI.onCommandExecuted。
   * 包装逻辑：先透传给原回调（调用方自身的事件处理不因包装而丢失），再对本地 type=MUTATION(2)
   * 且非 onlyLocal 的命令捕获进 Y.Array；onlyLocal=true 是远端回放/快照装载的执行，不能再回写
   * Yjs（防回环）。缺 params 的 mutation 仍上链（params 归一为 {}，保证 BridgeMutation 形状）。
   * dispose 后包装函数整体静默（既不透传也不捕获）。
   */
  function attachCapture(onExecuted: ExecutedCommandHandler): ExecutedCommandHandler {
    const wrapped: ExecutedCommandHandler = (info, options) => {
      if (disposed) return
      onExecuted(info, options)
      if (info.type !== UNIVER_MUTATION_TYPE) return
      if (options?.onlyLocal) return
      push(info.id, (info.params ?? {}) as Record<string, unknown>)
    }
    return wrapped
  }

  function dispose() {
    disposed = true
  }

  return { attachCapture, push, dispose }
}
