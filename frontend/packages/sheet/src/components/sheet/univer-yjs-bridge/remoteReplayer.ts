import type * as Y from 'yjs'
import type { BridgeMutation } from './types'
import { MUTATIONS_ARRAY_NAME } from './types'

export function createRemoteReplayer(
  ydoc: Y.Doc,
  opts: {
    execute: (mutationId: string, params: Record<string, unknown>) => Promise<unknown> | unknown
  },
) {
  const arr = ydoc.getArray<BridgeMutation>(MUTATIONS_ARRAY_NAME)
  /** 已回放条目 uuid 集合：幂等去重（本地 echo、断线重连重复事件） */
  const replayed = new Set<string>()
  let observer: (() => void) | null = null
  let stopped = false

  /**
   * 预标记条目为已回放（只入 replayed 集合，不执行）。
   * 用途：本地 push 的 mutation 会经 Y.Array observe 同步回流成一次重扫（本地 echo），
   * 若在 push 后、observe 重扫前先 markPlayed(entry.id)，重扫会因集合命中而跳过——
   * 根治 insert-row 等命令「本地执行一次 + echo 重放一次」的双执行分歧。
   */
  function markPlayed(id: string): void {
    replayed.add(id)
  }

  async function replayEntry(m: BridgeMutation): Promise<void> {
    if (replayed.has(m.id)) return
    replayed.add(m.id)
    try {
      await opts.execute(m.mutationId, m.params)
    } catch (e) {
      // 未知 mutationId（Univer 升级新增）等：跳过该条，不炸 observe 循环
      console.warn('[univer-bridge] 远端 mutation 回放失败，跳过', m.mutationId, e)
    }
  }

  function onArrayEvent() {
    if (stopped) return
    // 事件到达时重扫数组增量（replayed 集合保证幂等），不依赖 event.delta 解析
    for (const m of arr.toArray()) {
      void replayEntry(m)
    }
  }

  function start() {
    if (observer) return
    observer = () => onArrayEvent()
    arr.observe(observer)
    // start 时既有条目（快照后增量、重连补放）也回放
    onArrayEvent()
  }

  function stop() {
    stopped = true
    if (observer) {
      arr.unobserve(observer)
      observer = null
    }
  }

  function dispose() {
    stop()
    replayed.clear()
  }

  return { markPlayed, replayEntry, start, stop, dispose }
}
