import type * as Y from 'yjs'
import { MUTATIONS_ARRAY_NAME, SNAPSHOT_MAP_NAME } from './types'

/**
 * 确保房间有初始快照：首个进入者（initialized 未置位）写入 buildInitial() 的产物；
 * 已有快照直接返回（后进者不覆盖——并发首连时 Y.Map 语义天然保一）。
 * 返回当前应使用的快照对象。
 */
export function ensureSnapshot(ydoc: Y.Doc, buildInitial: () => unknown): unknown {
  const meta = ydoc.getMap(SNAPSHOT_MAP_NAME)
  if (!meta.get('initialized')) {
    meta.set('snapshot', buildInitial())
    meta.set('initialized', true)
  }
  return meta.get('snapshot')
}

/**
 * leader autosave 时调用：mutation 日志超阈值则用 getSnapshot() 全量重写快照并清空数组。
 * 各端 observe 到 meta 变化后以新快照重建（见规格 §8.2）。
 */
export function maybeCompact(ydoc: Y.Doc, getSnapshot: () => unknown, threshold = 500): boolean {
  const arr = ydoc.getArray(MUTATIONS_ARRAY_NAME)
  if (arr.length <= threshold) return false
  const meta = ydoc.getMap(SNAPSHOT_MAP_NAME)
  const length = arr.length
  // transact 原子化：快照重写与数组清空进同一个事务，接收端只产生一次合并 update，
  // 观察者不会看到「新快照 + 旧满数组」的中间态（该态会触发旧 replayer 对满数组重扫双重应用）
  ydoc.transact(() => {
    meta.set('snapshot', getSnapshot())
    // delete(0, length) 是 Y.Array 保序删除；清空同时各端回放（replayer 的 replayed 集合
    // 不受影响——被清掉的条目不再出现；新快照已包含其效果）
    arr.delete(0, length)
  })
  return true
}
