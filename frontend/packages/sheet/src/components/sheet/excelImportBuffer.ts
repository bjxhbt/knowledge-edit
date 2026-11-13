/**
 * xlsx 导入快照的一次性内存中转：协同列表「导入 xlsx」创建文档后把解析出的
 * 初始快照暂存于此（docId → snapshot），CollabPage.loadDocument 取走（take 即删）。
 *
 * 为什么不用 sessionStorage：面板 → CollabPage 是 SPA 内路由跳转，模块内存天然
 * 存活；sessionStorage 反而要处理清理时机。代价是「创建后不跳转、先刷新再打开」
 * 会丢失暂存快照——房间将按空白表格初始化，属可接受边界（创建+导入是同一动作）。
 *
 * 竞态说明：若他人抢先打开新文档完成房间初始化（ensureSnapshotFor 已写空白快照），
 * 导入者到达时快照会被静默丢弃。窗口极短（创建到跳转约 1 秒），不做拦截 UI。
 */
const pending = new Map<string, unknown>()

/** 暂存初始快照（同 docId 重复导入覆盖旧值） */
export function setPendingExcelSnapshot(docId: string, snapshot: unknown): void {
  pending.set(docId, snapshot)
}

/** 取走暂存快照（一次性；无暂存返回 null） */
export function takePendingExcelSnapshot(docId: string): unknown | null {
  const snap = pending.get(docId)
  if (snap === undefined) return null
  pending.delete(docId)
  return snap
}
