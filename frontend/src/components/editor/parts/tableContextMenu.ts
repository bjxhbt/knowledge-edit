import type { Component } from 'vue'
import type { ContextMenuItem } from '../ContextMenu.vue'

/**
 * 表格右键菜单装配（通用能力）：菜单项构建与命令分发表的唯一实现。
 *
 * GovTiptapEditor（并阶段2并入后的协同）传入各自的图标组件与命令处理器，
 * 菜单结构/文案/分组在此统一维护——工具栏与右键菜单功能对齐的落点。
 */

/** 表格右键菜单所需的全部命令处理器（宿主从 useTableCommands/本地实现注入）。 */
export interface TableMenuHandlers {
  addRowBefore(): void
  addRowAfter(): void
  addColumnBefore(): void
  addColumnAfter(): void
  deleteRow(): void
  deleteColumn(): void
  mergeCells(): void
  splitCell(): void
  setCellVerticalAlign(value: 'top' | 'middle' | 'bottom'): void
  setAlign(align: 'left' | 'center' | 'right' | 'justify'): void
  autofitTableWindow(): void
  autofitTableContent(): void
  transposeTable(): void
  distributeRows(): void
  distributeColumns(): void
  toggleHeaderRow(): void
  toggleHeaderColumn(): void
  toggleHeaderCell(): void
  setRepeatHeader(on: boolean): void
  setRowCantSplit(on: boolean): void
  selectTableRow(): void
  selectTableColumn(): void
  selectWholeTable(): void
  applyStylePreset(kind: 'default' | 'none' | 'threeline'): void
  setCellShading(color: string | null): void
  openProps(): void
  deleteWholeTable(): void
}

/** 菜单用图标组件（宿主注入：Element Plus 图标 + 自绘 svg 图标）。 */
export interface TableMenuIcons {
  insert: Component
  merge: Component
  split: Component
  valign: Component
  valignTop: Component
  valignMiddle: Component
  valignBottom: Component
  halign: Component
  autofit: Component
  transpose: Component
  header: Component
  select: Component
  stylePreset: Component
  shading: Component
  props: Component
  deleteRow: Component
  deleteColumn: Component
  deleteTable: Component
}

/** 菜单构建时的动态状态（当前节是否跨页重复表头、当前行是否锁定不跨页、底纹色板）。 */
export interface TableMenuState {
  repeatHeader: boolean
  rowCantSplit: boolean
  shadeColors: string[]
}

/** 表格操作下拉（插入网格选择器 footer）的命令分发表。 */
export function buildTableCommandMap(h: Pick<TableMenuHandlers, 'addRowBefore' | 'addRowAfter' | 'addColumnBefore' | 'addColumnAfter' | 'deleteRow' | 'deleteColumn' | 'toggleHeaderCell' | 'mergeCells' | 'splitCell' | 'setCellVerticalAlign' | 'distributeRows' | 'distributeColumns' | 'autofitTableWindow' | 'autofitTableContent' | 'transposeTable'>, insertTable: () => void): Record<string, () => void> {
  return {
    insert: insertTable,
    addRowBefore: h.addRowBefore,
    addRow: h.addRowAfter,
    addColBefore: h.addColumnBefore,
    addCol: h.addColumnAfter,
    delRow: h.deleteRow,
    delCol: h.deleteColumn,
    header: h.toggleHeaderCell,
    merge: h.mergeCells,
    split: h.splitCell,
    valignTop: () => h.setCellVerticalAlign('top'),
    valignMiddle: () => h.setCellVerticalAlign('middle'),
    valignBottom: () => h.setCellVerticalAlign('bottom'),
    distRows: h.distributeRows,
    distCols: h.distributeColumns,
    fitWindow: h.autofitTableWindow,
    fitContent: h.autofitTableContent,
    transpose: h.transposeTable,
  }
}

/** 构建表格右键菜单项（顺序即展示顺序）。 */
export function buildTableContextMenuItems(icons: TableMenuIcons, h: TableMenuHandlers, state: TableMenuState): ContextMenuItem[] {
  return [
    {
      key: 'insert',
      label: '插入',
      icon: icons.insert,
      children: [
        { key: 'row-before', label: '上方插入行', icon: icons.insert, action: () => h.addRowBefore() },
        { key: 'row-after', label: '下方插入行', icon: icons.insert, action: () => h.addRowAfter() },
        { key: 'col-before', label: '左侧插入列', icon: icons.insert, action: () => h.addColumnBefore() },
        { key: 'col-after', label: '右侧插入列', icon: icons.insert, action: () => h.addColumnAfter() },
      ],
    },
    { key: 'merge', label: '合并单元格', icon: icons.merge, action: () => h.mergeCells() },
    { key: 'split', label: '拆分单元格', icon: icons.split, action: () => h.splitCell() },
    {
      key: 'valign',
      label: '垂直对齐',
      icon: icons.valign,
      children: [
        { key: 'valign-top', label: '顶端对齐', icon: icons.valignTop, action: () => h.setCellVerticalAlign('top') },
        { key: 'valign-middle', label: '垂直居中', icon: icons.valignMiddle, action: () => h.setCellVerticalAlign('middle') },
        { key: 'valign-bottom', label: '底端对齐', icon: icons.valignBottom, action: () => h.setCellVerticalAlign('bottom') },
      ],
    },
    {
      key: 'halign',
      label: '水平对齐',
      icon: icons.halign,
      children: [
        { key: 'halign-left', label: '左对齐', action: () => h.setAlign('left') },
        { key: 'halign-center', label: '居中', action: () => h.setAlign('center') },
        { key: 'halign-right', label: '右对齐', action: () => h.setAlign('right') },
        { key: 'halign-justify', label: '两端对齐', action: () => h.setAlign('justify') },
      ],
    },
    {
      key: 'autofit',
      label: '自动调整',
      icon: icons.autofit,
      children: [
        { key: 'fit-window', label: '根据窗口自动调整表格', icon: icons.autofit, action: () => h.autofitTableWindow() },
        { key: 'fit-content', label: '根据内容自动调整表格', icon: icons.autofit, action: () => h.autofitTableContent() },
        { key: 'transpose', label: '行列互换', icon: icons.transpose, action: () => h.transposeTable() },
        { key: 'dist-rows', label: '平均分布各行', action: () => h.distributeRows() },
        { key: 'dist-cols', label: '平均分布各列', action: () => h.distributeColumns() },
      ],
    },
    {
      key: 'header',
      label: '表头',
      icon: icons.header,
      children: [
        { key: 'header-row', label: '表头行（首行）', icon: icons.header, action: () => h.toggleHeaderRow() },
        { key: 'header-col', label: '首列表头', icon: icons.header, action: () => h.toggleHeaderColumn() },
        { key: 'header-cell', label: '当前格表头', icon: icons.header, action: () => h.toggleHeaderCell() },
        { key: 'header-repeat', label: '跨页重复表头', icon: icons.header, action: () => h.setRepeatHeader(!state.repeatHeader) },
        { key: 'row-cant-split', label: state.rowCantSplit ? '允许跨页断行' : '不允许跨页断行', icon: icons.header, action: () => h.setRowCantSplit(!state.rowCantSplit) },
      ],
    },
    {
      key: 'select',
      label: '选择',
      icon: icons.select,
      children: [
        { key: 'select-row', label: '选中当前行', icon: icons.select, action: () => h.selectTableRow() },
        { key: 'select-col', label: '选中当前列', icon: icons.select, action: () => h.selectTableColumn() },
        { key: 'select-table', label: '选中整表（跨页全选）', icon: icons.select, action: () => h.selectWholeTable() },
      ],
    },
    {
      key: 'style-preset',
      label: '表格样式',
      icon: icons.stylePreset,
      children: [
        { key: 'preset-default', label: '全框线（默认网格）', action: () => h.applyStylePreset('default') },
        { key: 'preset-none', label: '无框线（保留底纹）', action: () => h.applyStylePreset('none') },
        { key: 'preset-threeline', label: '公文三线表', action: () => h.applyStylePreset('threeline') },
      ],
    },
    {
      key: 'shading',
      label: '单元格底纹',
      icon: icons.shading,
      children: [{ key: 'shading-none', label: '无底纹', action: () => h.setCellShading(null) }, ...state.shadeColors.map((color, i) => ({ key: `shading-${i}`, label: `底纹 ${color}`, action: () => h.setCellShading(color) }))],
    },
    { key: 'props', label: '表格属性（列宽/行高/多选）', icon: icons.props, action: () => h.openProps() },
    { key: 'del-row', label: '删除行', icon: icons.deleteRow, danger: true, action: () => h.deleteRow() },
    { key: 'del-col', label: '删除列', icon: icons.deleteColumn, danger: true, action: () => h.deleteColumn() },
    { key: 'del-table', label: '删除表格（跨页全删）', icon: icons.deleteTable, danger: true, action: () => h.deleteWholeTable() },
  ]
}
