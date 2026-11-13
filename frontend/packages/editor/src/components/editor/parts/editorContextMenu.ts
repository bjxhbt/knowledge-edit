import type { Component } from 'vue'
import type { ContextMenuItem } from '../ContextMenu.vue'

/**
 * 正文右键菜单装配（通用能力，与 tableContextMenu 同模式）：
 * 剪贴板三项在前，分隔后跟分页/分节与页眉页脚入口。分页/分节符是真实内容
 * 节点，本地与协同模式一致；页眉页脚由宿主页面承接（协同页接共享设置面板，
 * 嵌入模式无宿主不显示）。图标由宿主注入，菜单结构在此统一维护。
 */

export interface EditorContextMenuHandlers {
  undo(): void
  redo(): void
  cut(): void
  copy(): void
  paste(): void
  pasteText(): void
  clearFormat(): void
  openLinkPopover(): void
  openFontDialog(): void
  openParaDialog(): void
  insertPageBreak(): void
  insertSectionBreak(): void
  insertPageSectionBreak(): void
  requestPageLayout(): void
}

export interface EditorContextMenuIcons {
  undo: Component
  redo: Component
  cut: Component
  copy: Component
  clipboard: Component
  clearFormat: Component
  link: Component
  font: Component
  para: Component
}

export interface EditorContextMenuGates {
  hasSelection: boolean
  canUndo: boolean
  canRedo: boolean
  embedMode: boolean
}

export function buildEditorContextMenuItems(icons: EditorContextMenuIcons, handlers: EditorContextMenuHandlers, gates: EditorContextMenuGates): ContextMenuItem[] {
  const items: ContextMenuItem[] = [
    { key: 'undo', label: '撤销', icon: icons.undo, action: handlers.undo, disabled: !gates.canUndo },
    { key: 'redo', label: '重做', icon: icons.redo, action: handlers.redo, disabled: !gates.canRedo },
    { key: 'sep-0', label: '', separator: true },
    { key: 'cut', label: '剪切', icon: icons.cut, action: handlers.cut, disabled: !gates.hasSelection },
    { key: 'copy', label: '复制', icon: icons.copy, action: handlers.copy, disabled: !gates.hasSelection },
    { key: 'paste', label: '粘贴', icon: icons.clipboard, action: handlers.paste },
    { key: 'paste-text', label: '粘贴为纯文本', action: handlers.pasteText },
    { key: 'sep-1', label: '', separator: true },
    { key: 'clear-format', label: '清除格式', icon: icons.clearFormat, action: handlers.clearFormat, disabled: !gates.hasSelection },
    { key: 'link', label: '超链接…', icon: icons.link, action: handlers.openLinkPopover, disabled: !gates.hasSelection },
    { key: 'font', label: '字体设置…', icon: icons.font, action: handlers.openFontDialog },
    { key: 'para', label: '段落设置…', icon: icons.para, action: handlers.openParaDialog },
    { key: 'sep-2', label: '', separator: true },
  ]
  items.push({ key: 'page', label: '插入分页符', action: () => handlers.insertPageBreak() }, { key: 'section', label: '插入分节符（连续）', action: () => handlers.insertSectionBreak() }, { key: 'page-section', label: '插入分页分节符（下一页）', action: () => handlers.insertPageSectionBreak() })
  // 页眉页脚面板由宿主页面（EditorPage/CollabPage）承接，嵌入模式无宿主不显示
  if (!gates.embedMode) {
    items.push({ key: 'page-layout', label: '设置页眉页脚与页码', action: () => handlers.requestPageLayout() })
  }
  return items
}
