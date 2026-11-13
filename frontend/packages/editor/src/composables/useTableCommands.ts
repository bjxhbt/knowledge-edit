import { cellAround, CellSelection } from '@tiptap/pm/tables'
import type { Editor } from '@tiptap/vue-3'
import type { Node as ProseMirrorNode } from '@tiptap/pm/model'
import type { Ref } from 'vue'

/**
 * 表格命令层（GovTiptapEditor 本地/协同两模式共用）。
 *
 * 收敛两端逐字复制的「单元格选区获取 → 选区落盘 → 命令执行」包装与当前表格定位，
 * 以及 addRow/mergeCells 等薄命令。跨页续表整链逻辑（Gov 特有）与均分列宽行高
 * 仍留在各自编辑器内，经 currentTableInfo / getTableCellSelection 与本层衔接。
 */
export function useTableCommands(editor: Ref<Editor | null | undefined>) {
  function getTableCellSelection() {
    const e = editor.value
    if (!e) return null
    if (e.state.selection instanceof CellSelection) return e.state.selection
    const cell = cellAround(e.state.selection.$from)
    return cell ? CellSelection.create(e.state.doc, cell.pos) : null
  }

  /** 先把选区规范为 CellSelection 再执行命令：光标在单元格内时行/列/合并类命令才生效 */
  function runTableCommand(command: (instance: Editor) => boolean) {
    const e = editor.value
    const selection = getTableCellSelection()
    if (!e || !selection) return false
    e.view.dispatch(e.state.tr.setSelection(selection))
    return command(e)
  }

  /** 光标所在表格：PM 节点 + 位置 + 渲染 DOM（列宽实测需要 el.rows / getBoundingClientRect） */
  function currentTableInfo(): { pos: number; node: ProseMirrorNode; el: HTMLTableElement } | null {
    const e = editor.value
    const view = e?.view
    if (!e || !view) return null
    const { $from } = e.state.selection
    for (let d = $from.depth; d > 0; d -= 1) {
      if ($from.node(d).type.name !== 'table') continue
      const pos = $from.before(d)
      const node = e.state.doc.nodeAt(pos)
      if (!node) return null
      const dom = view.nodeDOM(pos)
      const tableEl = dom instanceof HTMLTableElement ? dom : ((dom as HTMLElement | null)?.querySelector('table') ?? null)
      return tableEl ? { pos, node, el: tableEl } : null
    }
    return null
  }

  const addRowBefore = () => runTableCommand(e => e.chain().focus().addRowBefore().run())
  const addRowAfter = () => runTableCommand(e => e.chain().focus().addRowAfter().run())
  const addColumnBefore = () => runTableCommand(e => e.chain().focus().addColumnBefore().run())
  const addColumnAfter = () => runTableCommand(e => e.chain().focus().addColumnAfter().run())
  const deleteRow = () => runTableCommand(e => e.chain().focus().deleteRow().run())
  const deleteColumn = () => runTableCommand(e => e.chain().focus().deleteColumn().run())
  const toggleHeaderCell = () => runTableCommand(e => e.chain().focus().toggleHeaderCell().run())
  const toggleHeaderRow = () => runTableCommand(e => e.chain().focus().toggleHeaderRow().run())
  const toggleHeaderColumn = () => runTableCommand(e => e.chain().focus().toggleHeaderColumn().run())
  const mergeCells = () => runTableCommand(e => e.chain().focus().mergeCells().run())
  const splitCell = () => runTableCommand(e => e.chain().focus().splitCell().run())
  const setCellVerticalAlign = (value: 'top' | 'middle' | 'bottom') => runTableCommand(e => e.chain().focus().setCellAttribute('verticalAlign', value).run())
  const setCellShading = (color: string | null) => runTableCommand(e => e.chain().focus().setCellAttribute('backgroundColor', color).run())

  return {
    getTableCellSelection,
    runTableCommand,
    currentTableInfo,
    addRowBefore,
    addRowAfter,
    addColumnBefore,
    addColumnAfter,
    deleteRow,
    deleteColumn,
    toggleHeaderCell,
    toggleHeaderRow,
    toggleHeaderColumn,
    mergeCells,
    splitCell,
    setCellVerticalAlign,
    setCellShading,
  }
}
