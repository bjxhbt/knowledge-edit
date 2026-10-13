/**
 * 公文表格扩展的共享属性定义（GovTiptapEditor 本地/协同两模式共用）。
 *
 * 官方 Table 扩展默认没有这些属性；两端各自 extend 时展开同一份定义，
 * 「同名同序列化（style / data-pagination-* 属性）、HTML 两端互通」由构造保证，
 * 不再靠人工对齐两份拷贝。属性名与输出格式是落库/导入导出契约，勿随意改动。
 */
import type { Attribute } from '@tiptap/core'

/** 单元格样式四件套 + 四边独立框线：垂直对齐/底纹/框线颜色/框线宽度，与 Word 语义对应 */
export const CELL_STYLE_ATTRS: Record<string, Attribute> = {
  verticalAlign: {
    default: 'top',
    parseHTML: (element: HTMLElement) => element.style.verticalAlign || 'top',
    renderHTML: (attributes: Record<string, unknown>) => ({ style: `vertical-align: ${attributes.verticalAlign || 'top'}` }),
  },
  backgroundColor: {
    default: null,
    parseHTML: (element: HTMLElement) => element.style.backgroundColor || null,
    renderHTML: (attributes: Record<string, unknown>) => (attributes.backgroundColor ? { style: `background-color: ${attributes.backgroundColor}` } : {}),
  },
  borderColor: {
    default: null,
    parseHTML: (element: HTMLElement) => element.style.borderColor || null,
    renderHTML: (attributes: Record<string, unknown>) => (attributes.borderColor ? { style: `border-color: ${attributes.borderColor}` } : {}),
  },
  borderWidth: {
    default: null,
    parseHTML: (element: HTMLElement) => element.style.borderWidth || null,
    renderHTML: (attributes: Record<string, unknown>) => (attributes.borderWidth ? { style: `border-width: ${attributes.borderWidth}` } : {}),
  },
  /** 四边独立框线（CSS 简写值），供三线表等按边预设；null 时走全局表格网格样式 */
  borderSides: {
    default: null,
    parseHTML: (element: HTMLElement) => {
      const top = element.style.borderTop
      const right = element.style.borderRight
      const bottom = element.style.borderBottom
      const left = element.style.borderLeft
      if (!top && !right && !bottom && !left) return null
      return { top: top || null, right: right || null, bottom: bottom || null, left: left || null }
    },
    renderHTML: (attributes: Record<string, unknown>) => {
      const sides = attributes.borderSides as { top: string | null; right: string | null; bottom: string | null; left: string | null } | null
      if (!sides) return {}
      const style = [sides.top ? `border-top: ${sides.top}` : '', sides.right ? `border-right: ${sides.right}` : '', sides.bottom ? `border-bottom: ${sides.bottom}` : '', sides.left ? `border-left: ${sides.left}` : ''].filter(Boolean).join('; ')
      return style ? { style } : {}
    },
  },
}

/**
 * 跨页续表单元格标记（GovTiptapEditor 分页专用；协同编辑器不分页，不展开这组）。
 * 超高表格按行跨页时 paginationEngine 会把一个 table 拆成两个 table 节点（分属两页）。
 * 布局节点不落库，但扁平化时必须把前后两段合并回一个表格，否则保存后的文档表格被拆成
 * 两个。占位格属性让 flatten / 回流 rejoin 能识别并逐段合并、恢复正确 rowspan。
 */
export const PAGINATION_CELL_ATTRS: Record<string, Attribute> = {
  paginationPlaceholder: {
    default: false,
    parseHTML: (element: HTMLElement) => element.getAttribute('data-pagination-cell-placeholder') === 'true',
    renderHTML: (attributes: Record<string, unknown>) => (attributes.paginationPlaceholder ? { 'data-pagination-cell-placeholder': 'true' } : {}),
  },
  paginationOriginSpan: {
    default: null,
    parseHTML: (element: HTMLElement) => Number(element.getAttribute('data-pagination-cell-origin-span')) || null,
    renderHTML: (attributes: Record<string, unknown>) => (attributes.paginationOriginSpan ? { 'data-pagination-cell-origin-span': attributes.paginationOriginSpan } : {}),
  },
  paginationCol: {
    default: null,
    parseHTML: (element: HTMLElement) => Number(element.getAttribute('data-pagination-cell-col')) || null,
    renderHTML: (attributes: Record<string, unknown>) => (attributes.paginationCol !== null && attributes.paginationCol !== undefined ? { 'data-pagination-cell-col': attributes.paginationCol } : {}),
  },
  paginationFromRow: {
    default: null,
    parseHTML: (element: HTMLElement) => Number(element.getAttribute('data-pagination-cell-from-row')) || null,
    renderHTML: (attributes: Record<string, unknown>) => (attributes.paginationFromRow !== null && attributes.paginationFromRow !== undefined ? { 'data-pagination-cell-from-row': attributes.paginationFromRow } : {}),
  },
}

/** 表格行扩展属性：跨页表头克隆标记 + 行高（px，行框拖拽手柄与「平均分布各行」写入）
 *  + 不允许跨页断行（Word w:cantSplit）。分页引擎行本为原子（从不行中截断），
 *  cantSplit 的价值在状态可表达并与 Word/WPS 双向往返；引擎超高行整行移页即其语义。 */
export const GOV_ROW_ATTRS: Record<string, Attribute> = {
  paginationHeaderClone: {
    default: false,
    parseHTML: (element: HTMLElement) => element.getAttribute('data-pagination-header-clone') === 'true',
    renderHTML: (attributes: Record<string, unknown>) => (attributes.paginationHeaderClone ? { 'data-pagination-header-clone': 'true' } : {}),
  },
  cantSplit: {
    default: false,
    parseHTML: (element: HTMLElement) => element.getAttribute('data-cant-split') === 'true',
    renderHTML: (attributes: Record<string, unknown>) => (attributes.cantSplit ? { 'data-cant-split': 'true' } : {}),
  },
  rowHeight: {
    default: null,
    parseHTML: (element: HTMLElement) => {
      const h = parseFloat(element.style.height || '')
      return Number.isFinite(h) && h > 0 ? Math.round(h) : null
    },
    renderHTML: (attributes: Record<string, unknown>) => (attributes.rowHeight ? { style: `height: ${attributes.rowHeight}px` } : {}),
  },
}

/** 逻辑表格级跨页标记：continuation（后段标记）、baseRow（后段首行绝对行号）、repeatHeader（续表顶部重复表头）。
 *  baseRow 供跨多段拆分时占位格 fromRow 按绝对行号定位截断格，flatten / 回流 rejoin
 *  逐段合并后才能恢复正确的 rowspan。 */
export const GOV_TABLE_ATTRS: Record<string, Attribute> = {
  paginationContinuation: {
    default: false,
    parseHTML: (element: HTMLElement) => element.getAttribute('data-pagination-table-continuation') === 'true',
    renderHTML: (attributes: Record<string, unknown>) => (attributes.paginationContinuation ? { 'data-pagination-table-continuation': 'true' } : {}),
  },
  paginationBaseRow: {
    default: 0,
    parseHTML: (element: HTMLElement) => Number(element.getAttribute('data-pagination-table-base-row')) || 0,
    renderHTML: (attributes: Record<string, unknown>) => (attributes.paginationBaseRow ? { 'data-pagination-table-base-row': attributes.paginationBaseRow } : {}),
  },
  repeatHeader: {
    default: false,
    parseHTML: (element: HTMLElement) => element.getAttribute('data-repeat-header') === 'true',
    renderHTML: (attributes: Record<string, unknown>) => (attributes.repeatHeader ? { 'data-repeat-header': 'true' } : {}),
  },
}
