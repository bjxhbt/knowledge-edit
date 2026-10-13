import type { Node as ProseMirrorNode } from '@tiptap/pm/model'
import type { Transaction } from '@tiptap/pm/state'
import { TableMap } from '@tiptap/pm/tables'

/**
 * 表格网格遍历写入（通用能力）：colwidth 同构循环的唯一实现。
 *
 * 三类调用共享同一骨架——TableMap 双循环 + 跨列合并格只在首个列位处理一次：
 * 分页列宽同步（applySignature）、属性对话框/自动调整（writeChainColwidths）、
 * 加载版心归一化（normalizeTableColwidths）。差异只在「每格写什么」，由
 * write 回调决定：返回新 colwidth 数组表示写入，返回 null 表示本格不动。
 */

export interface TableGridSegment {
  pos: number
  node: ProseMirrorNode
}

/** 遍历逻辑表所有唯一格（跨列格只回调首个列位），按回调结果写 colwidth。
 *  返回是否有任何写入。 */
export function forEachTableCell(tr: Transaction, table: TableGridSegment, write: (cell: ProseMirrorNode, col: number) => Array<number | null> | null | undefined): boolean {
  const map = TableMap.get(table.node)
  let touched = false
  for (let row = 0; row < map.height; row += 1) {
    for (let col = 0; col < map.width; col += 1) {
      const idx = row * map.width + col
      const cellPos = map.map[idx]
      if (col > 0 && map.map[idx - 1] === cellPos) continue // 跨列格只处理首个列位
      const cell = table.node.nodeAt(cellPos)
      if (!cell) continue
      const next = write(cell, col)
      if (next) {
        tr.setNodeMarkup(table.pos + 1 + cellPos, null, { ...cell.attrs, colwidth: next })
        touched = true
      }
    }
  }
  return touched
}

/** 把目标列宽（px，按逻辑列）写入一组分段（跨页整链）的每一行每一格：
 *  colspan 格按槽位展开写入；wantedPx 未覆盖的槽位保留原值。
 *  表格属性对话框、窗口/内容自动调整共用。 */
export function writeChainColwidths(tr: Transaction, targets: Array<{ pos: number; node: ProseMirrorNode }>, wantedPx: number[]): void {
  for (const segment of targets) {
    forEachTableCell(tr, segment, (cell, col) => {
      if (col >= wantedPx.length) return null
      const span = Math.max(1, Number(cell.attrs.colspan) || 1)
      const next: Array<number | null> = Array.isArray(cell.attrs.colwidth) ? [...(cell.attrs.colwidth as number[])] : Array.from({ length: span }, () => null)
      let dirty = false
      for (let j = 0; j < span; j += 1) {
        const target = wantedPx[col + j]
        if (target !== undefined && next[j] !== target) {
          next[j] = target
          dirty = true
        }
      }
      return dirty ? next : null
    })
  }
}

/** 逻辑表列宽 px（取首行各格 colwidth；无值时按 DOM 首行实测宽度兜底）。
 *  属性对话框读当前值、窗口/内容自动调整读基线共用。 */
export function readTableColumnWidthsPx(info: { pos: number; node: ProseMirrorNode; el: HTMLTableElement }): number[] | null {
  const map = TableMap.get(info.node)
  const widths: number[] = []
  const seen = new Set<number>()
  for (let col = 0; col < map.width; col += 1) {
    const rel = map.positionAt(0, col, info.node)
    if (seen.has(rel)) continue
    seen.add(rel)
    const cell = info.node.nodeAt(rel)
    if (!cell) return null
    const colspan = Math.max(1, Number(cell.attrs.colspan) || 1)
    const stored = Array.isArray(cell.attrs.colwidth) && cell.attrs.colwidth.length === colspan ? (cell.attrs.colwidth as number[]) : null
    if (stored) {
      widths.push(...stored.map(w => Math.max(1, Math.round(Number(w) || 1))))
    } else {
      // 未拖过列宽的表没有 colwidth：用 DOM 首行格子实测宽近似（colspan 均分）
      const tableEl = info.el
      const rowEl = tableEl.rows[0]
      const cells = rowEl ? Array.from(rowEl.cells) : []
      const cellEl = cells[Math.min(col, cells.length - 1)]
      const w = cellEl ? Math.round(cellEl.getBoundingClientRect().width) : Math.round(tableEl.getBoundingClientRect().width / map.width)
      for (let i = 0; i < colspan; i += 1) widths.push(Math.max(1, Math.round(w / colspan)))
    }
  }
  if (widths.length !== map.width) return null
  return widths
}
