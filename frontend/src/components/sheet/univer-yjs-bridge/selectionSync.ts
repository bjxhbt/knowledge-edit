export interface UniverSelectionState {
  range: { startRow: number; startColumn: number; endRow: number; endColumn: number }
  sheetId: string
}

/** y-protocols awareness 的最小结构（y-websocket provider.awareness 满足之） */
export interface AwarenessLike {
  setLocalStateField(key: string, value: unknown): void
  getStates(): Map<number, { user?: { name?: string; color?: string }; univerSelection?: UniverSelectionState }>
  on(event: string, cb: () => void): void
  off(event: string, cb: () => void): void
}

/** awareness 本地选区字段名（publishLocal 写入 / dispose 清空 / 桥装配 dispose 复用，勿改） */
export const SELECTION_LOCAL_KEY = 'univerSelection'

export function createSelectionSync(
  awareness: AwarenessLike,
  opts: {
    onRemoteSelection: (
      states: Map<number, { user?: { name?: string; color?: string }; univerSelection?: UniverSelectionState }>,
    ) => void
  },
) {
  let disposed = false
  // 真实 awareness 的 local clientID 从 ydoc.clientID 来；桥装配时 setLocalClientId 注入。
  // 声明上提到使用之前（简报原稿靠 let hoisting，此处显式前置避免 TDZ/lint 风险）
  let localClientId = -1
  const onChange = () => {
    if (disposed) return
    const all = awareness.getStates()
    const others = new Map<number, { user?: { name?: string; color?: string }; univerSelection?: UniverSelectionState }>()
    for (const [clientId, state] of all) {
      // 本地 clientID=1 是 mock 约定；真实接入时由调用方传入排除 id（见 index.ts）
      if (clientId === localClientId) continue
      others.set(clientId, state)
    }
    opts.onRemoteSelection(others)
  }
  awareness.on('change', onChange)

  return {
    setLocalClientId(id: number) { localClientId = id },
    publishLocal(range: UniverSelectionState['range'], sheetId: string) {
      if (disposed) return
      awareness.setLocalStateField(SELECTION_LOCAL_KEY, { range, sheetId })
    },
    dispose() {
      disposed = true
      awareness.off('change', onChange)
    },
  }
}
