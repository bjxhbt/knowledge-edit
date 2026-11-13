import { TableMap } from '@tiptap/pm/tables'
import type { Node as ProseMirrorNode } from '@tiptap/pm/model'

/**
 * 逻辑表清单（通用能力）：遍历文档识别全部表格，跨页续表（paginationContinuation
 * 链接的分段）合并为一个逻辑表。供表格属性对话框等多表格目标选择场景复用——
 * 调用方拿 segments 即可对整链写属性，拿 headPos/label 做清单展示与定位。
 */

export interface TableSegment {
  pos: number
  node: ProseMirrorNode
}

export interface LogicalTableEntry {
  /** 1-based 文档出现顺序（清单展示用） */
  index: number
  /** 清单展示名，如「表格 1」 */
  label: string
  /** 首段位置（定位/读取列宽用） */
  headPos: number
  /** 跨页整链全部分段（写属性的目标集合） */
  segments: TableSegment[]
  /** 逻辑行数：各段行数之和，剔除跨页克隆表头行 */
  rows: number
  /** 列数（首段 TableMap.width；跨页续表各段列数一致） */
  cols: number
  /** 起始页码（1-based，按分页文档页序；平铺文档恒为 1） */
  startPage: number
  /** 跨页数 */
  pageCount: number
}

interface RawSegment extends TableSegment {
  page: number
  firstInPage: boolean
  lastInPage: boolean
}

/** 遍历文档收集全部表格分段：分页文档按 paginationPage 下的 table（记录页序），
 *  平铺文档（无分页结构）把顶层 table 记为第 1 页。 */
function collectSegments(doc: ProseMirrorNode): RawSegment[] {
  const segs: RawSegment[] = []
  const pushTable = (node: ProseMirrorNode, pos: number, page: number, offset: number, pageSize: number) => {
    if (node.type.name !== 'table') return
    segs.push({
      pos,
      node,
      page,
      firstInPage: offset === 0,
      lastInPage: offset + node.nodeSize === pageSize,
    })
  }
  let pageNo = 0
  doc.forEach((child, pagePos) => {
    if (child.type.name === 'paginationPage') {
      pageNo += 1
      child.forEach((node, offset) => pushTable(node, pagePos + 1 + offset, pageNo, offset, child.content.size))
    } else {
      pushTable(child, pagePos, 1, 0, doc.content.size)
    }
  })
  return segs
}

/** 相邻分段是否属于同一逻辑表（与分页引擎的拆分链接规则一致）。 */
function linked(a: RawSegment, b: RawSegment): boolean {
  return a.lastInPage && b.firstInPage && b.node.attrs.paginationContinuation === true
}

/** 汇总文档中的全部逻辑表（按出现顺序）。 */
export function collectLogicalTables(doc: ProseMirrorNode): LogicalTableEntry[] {
  const segs = collectSegments(doc)
  const entries: LogicalTableEntry[] = []
  let i = 0
  while (i < segs.length) {
    const start = i
    let end = i
    while (end + 1 < segs.length && linked(segs[end], segs[end + 1])) end += 1
    const segments: TableSegment[] = segs.slice(start, end + 1).map(({ pos, node }) => ({ pos, node }))
    const head = segs[start]
    // 逻辑行数：分段行数求和；跨页克隆出的表头行（paginationHeaderClone）不计
    let rows = 0
    for (const seg of segments) {
      seg.node.forEach(row => {
        if (row.type.name !== 'tableRow') return
        if (row.attrs.paginationHeaderClone === true) return
        rows += 1
      })
    }
    const headMap = TableMap.get(head.node)
    const pages = new Set(segs.slice(start, end + 1).map(seg => seg.page))
    entries.push({
      index: entries.length + 1,
      label: `表格 ${entries.length + 1}`,
      headPos: head.pos,
      segments,
      rows,
      cols: headMap.width,
      startPage: head.page,
      pageCount: pages.size,
    })
    i = end + 1
  }
  return entries
}

/** 找到包含给定绝对位置的逻辑表（光标定位当前表用），无命中返回 undefined。 */
export function findLogicalTableAt(tables: LogicalTableEntry[], pos: number): LogicalTableEntry | undefined {
  return tables.find(table => table.segments.some(seg => pos >= seg.pos && pos <= seg.pos + seg.node.nodeSize))
}
