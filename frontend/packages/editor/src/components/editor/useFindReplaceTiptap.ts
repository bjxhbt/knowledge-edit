/**
 * 查找替换（ProseMirror/Tiptap 版）。从 useFindReplace（Slate 版）迁移：
 * - performSearch：文本块聚合纯文本扫描（含行内位置映射），跨行内格式
 *   （加粗/颜色等 mark 切断）的词可命中；支持正则（$1 捕获组替换）、
 *   全字匹配、查找范围（整篇/选区）
 * - highlightMatches：DOM 叠加层（纯 DOM，与内核无关），选择器可经第三参 options
 *   参数化（默认 .gov-tiptap-content / .gov-tiptap-pages，保持 GovTiptapEditor 两参调用行为不变）
 * - replaceCurrent/replaceAll：区间替换；全部替换为单事务（Word 语义=整体
 *   一步 undo，协同侧单 origin，不再每匹配一个事务）
 * FindReplacePanel（纯 UI）直接复用。
 */
import { ref } from 'vue'

export interface PmMatchRange {
  from: number
  to: number
  /** 正则捕获组内容（$1~$9 替换用；非正则模式为空） */
  groups?: string[]
}

/** 聚合后的文本块：text 为行内纯文本，map[i] = 第 i 个 UTF-16 单元的文档位置 */
interface BlockScanText {
  text: string
  map: number[]
}

export function useFindReplaceTiptap() {
  const searchTerm = ref('')
  const replaceTerm = ref('')
  const caseSensitive = ref(false)
  const useRegex = ref(false)
  const wholeWord = ref(false)
  const searchScope = ref<'all' | 'selection'>('all')
  const matches = ref<PmMatchRange[]>([])
  const currentMatchIndex = ref(-1)
  const isActive = ref(false)
  const showReplace = ref(false)
  let highlightNodes: HTMLElement[] = []

  function clearHighlights() {
    for (const node of highlightNodes) node.remove()
    highlightNodes = []
  }

  /** 构造匹配器：正则模式原样编译（非法正则返回 null，表现为零命中）；
   *  普通模式转义字面量，全字匹配加「非字母数字下划线」边界（\p{L}\p{N} 覆盖 CJK） */
  function buildMatcher(): RegExp | null {
    const flags = `g${caseSensitive.value ? '' : 'i'}`
    try {
      if (useRegex.value) return new RegExp(searchTerm.value, flags)
      const escaped = searchTerm.value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      if (!wholeWord.value) return new RegExp(escaped, flags)
      return new RegExp(`(?<![\\p{L}\\p{N}_])${escaped}(?![\\p{L}\\p{N}_])`, flags + 'u')
    } catch {
      return null
    }
  }

  /** 文本块聚合扫描：此前按单个 text node indexOf，被行内格式切断的词永远
   *  搜不到；这里把每个文本块（段落/标题/单元格段落）的行内内容拼成整串，
   *  非文本行内叶子（硬换行/行内图）以占位符保距、不参与匹配。 */
  function collectBlockTexts(editor: any): BlockScanText[] {
    const blocks: BlockScanText[] = []
    try {
      editor.state.doc.descendants((node: any, pos: number) => {
        if (!node.isTextblock || node.isLeaf) return
        let text = ''
        const map: number[] = []
        node.forEach((child: any, offset: number) => {
          if (child.isText) {
            const t = child.text || ''
            for (let i = 0; i < t.length; i++) map.push(pos + 1 + offset + i)
            text += t
          } else {
            const slots = Math.max(1, child.nodeSize)
            for (let i = 0; i < slots; i++) {
              map.push(-1)
              text += '\uFFFC'
            }
          }
        })
        if (text) blocks.push({ text, map })
      })
    } catch {
      /* editor not ready */
    }
    return blocks
  }

  function performSearch(editor: any) {
    if (!editor) return
    const term = searchTerm.value
    const matcher = term ? buildMatcher() : null
    if (!term || !matcher) {
      matches.value = []
      currentMatchIndex.value = -1
      return
    }
    const scopeSel = searchScope.value === 'selection' ? editor.state.selection : null
    const found: PmMatchRange[] = []
    for (const block of collectBlockTexts(editor)) {
      matcher.lastIndex = 0
      let m: RegExpExecArray | null
      while ((m = matcher.exec(block.text))) {
        if (m[0].length === 0) {
          matcher.lastIndex++
          continue
        }
        const from = block.map[m.index]
        const to = block.map[m.index + m[0].length - 1]
        if (from < 0 || to < 0) continue
        const range: PmMatchRange = { from, to: to + 1 }
        if (scopeSel && (range.from < scopeSel.from || range.to > scopeSel.to)) continue
        if (useRegex.value && m.length > 1) range.groups = m.slice(1)
        found.push(range)
      }
    }
    matches.value = found
    currentMatchIndex.value = found.length > 0 ? Math.min(currentMatchIndex.value, found.length - 1) : -1
    if (currentMatchIndex.value < 0 && found.length > 0) currentMatchIndex.value = 0
  }

  function highlightMatches(_editor: any, containerEl: HTMLElement | null, options?: { contentSelector?: string; overlaySelector?: string }) {
    clearHighlights()
    if (!containerEl || !searchTerm.value || matches.value.length === 0) return
    const editorEl = containerEl.querySelector(options?.contentSelector || '.gov-tiptap-content') as HTMLElement | null
    if (!editorEl) return
    const overlayParent = (editorEl.closest(options?.overlaySelector || '.gov-tiptap-pages') as HTMLElement | null) || editorEl.parentElement || editorEl
    if (getComputedStyle(overlayParent).position === 'static') overlayParent.style.position = 'relative'
    const containerRect = overlayParent.getBoundingClientRect()
    const matcher = buildMatcher()
    if (!matcher) return
    const walker = document.createTreeWalker(editorEl, NodeFilter.SHOW_TEXT)
    const textNodes: Text[] = []
    let n: Text | null
    while ((n = walker.nextNode() as Text | null)) textNodes.push(n)
    let matchIdx = 0
    for (const textNode of textNodes) {
      const text = textNode.textContent || ''
      matcher.lastIndex = 0
      let m: RegExpExecArray | null
      while ((m = matcher.exec(text))) {
        if (m[0].length === 0) {
          matcher.lastIndex++
          continue
        }
        const idx = m.index
        try {
          const range = document.createRange()
          range.setStart(textNode, idx)
          range.setEnd(textNode, idx + m[0].length)
          Array.from(range.getClientRects()).forEach(r => {
            if (r.width < 1 || r.height < 1) return
            const mark = document.createElement('div')
            mark.className = matchIdx === currentMatchIndex.value ? 'find-match-highlight current' : 'find-match-highlight'
            mark.style.cssText = `position:absolute;top:${r.top - containerRect.top - 2}px;left:${r.left - containerRect.left}px;width:${r.width}px;height:${r.height + 4}px;pointer-events:none;`
            overlayParent.appendChild(mark)
            highlightNodes.push(mark)
          })
        } catch {
          /* range failed */
        }
        matchIdx++
      }
    }
  }

  /** 命中导航：落选区并滚入视野。不抢焦点——面板保持键盘流（Enter 跳下一处），
   *  就地编辑点进文档即聚焦，选区已就位。 */
  function navigateMatch(editor: any, direction: 'prev' | 'next') {
    if (matches.value.length === 0) return
    currentMatchIndex.value = direction === 'next' ? (currentMatchIndex.value + 1) % matches.value.length : currentMatchIndex.value <= 0 ? matches.value.length - 1 : currentMatchIndex.value - 1
    const m = matches.value[currentMatchIndex.value]
    if (m && editor) {
      try {
        editor.commands.setTextSelection({ from: m.from, to: m.to })
        editor.commands.scrollIntoView()
      } catch {
        /* 位置失效（内容刚被协同改写） */
      }
    }
  }

  function scrollToCurrentHighlight(containerEl: HTMLElement | null) {
    if (!containerEl) return
    containerEl.querySelector('.find-match-highlight.current')?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }

  /** 替换文本：正则模式下展开 $1~$9 捕获组（未命中的组展开为空串） */
  function replacementFor(m: PmMatchRange): string {
    if (!useRegex.value || !m.groups?.length) return replaceTerm.value
    return replaceTerm.value.replace(/\$(\d)/g, (_, d: string) => m.groups?.[Number(d) - 1] ?? '')
  }

  function replaceCurrent(editor: any) {
    if (!editor || currentMatchIndex.value < 0) return
    const m = matches.value[currentMatchIndex.value]
    if (!m) return
    editor.chain().focus().insertContentAt({ from: m.from, to: m.to }, replacementFor(m)).run()
    performSearch(editor)
  }

  /** 全部替换：单事务从后往前替换（位置不漂移）。本地=整体一步 undo；
   *  协同=一次 dispatch 单 origin，不再 N 连发事务被 yjs 合并出不可控粒度 */
  function replaceAll(editor: any) {
    if (!editor || matches.value.length === 0) return
    const state = editor.state
    const tr = state.tr
    for (const m of [...matches.value].sort((a, b) => b.from - a.from)) {
      const text = replacementFor(m)
      if (text) tr.replaceWith(m.from, m.to, state.schema.text(text))
      else tr.delete(m.from, m.to)
    }
    editor.view.dispatch(tr)
    performSearch(editor)
  }

  function toggle() {
    isActive.value = !isActive.value
    if (!isActive.value) {
      clearHighlights()
      matches.value = []
      currentMatchIndex.value = -1
      searchTerm.value = ''
      replaceTerm.value = ''
      showReplace.value = false
    }
  }

  function onContentChange(editor: any, containerEl: HTMLElement | null) {
    if (!isActive.value || !searchTerm.value) return
    performSearch(editor)
    highlightMatches(editor, containerEl)
  }

  function onScroll(editor: any, containerEl: HTMLElement | null) {
    if (!isActive.value || matches.value.length === 0) return
    highlightMatches(editor, containerEl)
  }

  return {
    searchTerm,
    replaceTerm,
    caseSensitive,
    useRegex,
    wholeWord,
    searchScope,
    matches,
    currentMatchIndex,
    isActive,
    showReplace,
    performSearch,
    highlightMatches,
    clearHighlights,
    navigateMatch,
    scrollToCurrentHighlight,
    replaceCurrent,
    replaceAll,
    toggle,
    onContentChange,
    onScroll,
    cleanup: clearHighlights,
  }
}
