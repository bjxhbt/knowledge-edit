/** 修订留痕的交互编排（GovTiptapEditor 内部提炼）：
 *  留痕区间扫描、右键「接受/拒绝该修订」菜单、点中留痕浮现的审阅条、
 *  审阅页签的计数与上一处/下一处导航、整篇接受/拒绝（单事务保 undo）。
 *  编辑器实例与分页 HTML 展平函数由宿主注入；单处/整篇落定结果经
 *  onResolved 回传宿主（emit('track-resolved')，由宿主负责落库/同步）。 */
import { ref, type Ref } from 'vue'
import type { Editor } from '@tiptap/core'
import type { Node as ProseMirrorNode } from '@tiptap/pm/model'
import { applyTrackResolution, trackChangeKey, type TrackRange } from '../../../extensions/trackChanges'

export interface TrackResolvedPayload {
  action: 'accept' | 'reject'
  html: string
  changeId: string
}

interface UseTrackChangesDeps {
  /** useEditor 的 ShallowRef（Editor | undefined），空值守卫在各入口内做 */
  editor: Ref<Editor | null | undefined>
  /** 分页 HTML 展平（宿主的 flattenPagedHtml）：落定后回传宿主净稿 HTML */
  flattenHtml: (html: string) => string
  /** 修订计数是否生效（修订留痕开启或对比模式） */
  countEnabled: () => boolean
  /** 单处/整篇落定后回传宿主 */
  onResolved: (payload: TrackResolvedPayload) => void
}

export function useTrackChanges(deps: UseTrackChangesDeps) {
  const { editor, flattenHtml, countEnabled, onResolved } = deps

  // ── 修订右键菜单：逐个接受/拒绝 ──
  const trackMenu = ref<{ x: number; y: number; pos: number } | null>(null)
  const trackBar = ref<{ x: number; y: number; pos: number; from: number; to: number; index: number; total: number; type: string } | null>(null)
  function closeTrackMenu() {
    if (!trackMenu.value) return
    trackMenu.value = null
    window.removeEventListener('mousedown', closeTrackMenu)
    window.removeEventListener('scroll', closeTrackMenu, true)
  }
  function openTrackMenu(x: number, y: number, pos: number) {
    trackMenu.value = { x, y, pos }
    window.addEventListener('mousedown', closeTrackMenu)
    window.addEventListener('scroll', closeTrackMenu, true)
  }
  function closeTrackBar() {
    if (!trackBar.value) return
    trackBar.value = null
    window.removeEventListener('mousedown', closeTrackBar)
    window.removeEventListener('scroll', closeTrackBar, true)
  }
  function getTrackRanges() {
    const e = editor.value
    if (!e) return []
    const ranges: TrackRange[] = []
    const collect = (node: ProseMirrorNode, p: number) => {
      const mark = node.marks.find(item => item.type.name === 'trackChange')
      if (!mark) return
      const last = ranges[ranges.length - 1]
      if (last && last.to === p && last.type === mark.attrs.type) {
        last.to = p + node.nodeSize
        // 同类型相邻但旧格式不同（多次分段格式化）时保留最早的记录
        if (mark.attrs.oldMarks && !last.oldMarks) last.oldMarks = mark.attrs.oldMarks as string
      } else ranges.push({ from: p, to: p + node.nodeSize, type: mark.attrs.type, oldMarks: (mark.attrs.oldMarks as string) || null })
    }
    e.state.doc.descendants((node, p) => {
      // 文本节点与行内叶子（图片等）都纳入留痕扫描
      if (node.isText) collect(node, p)
      else if (node.isInline && node.isLeaf) collect(node, p)
      else if (node.type.name === 'image' && node.attrs.trackType) {
        // 块级图片留痕（attrs 挂 figure）
        ranges.push({ from: p, to: p + node.nodeSize, type: String(node.attrs.trackType), image: true })
      }
      return
    })
    return ranges
  }
  // 把相邻同类型的留痕文本区间合并为“一处修订”
  function findTrackRangeAt(pos: number) {
    return getTrackRanges().find(r => pos >= r.from && pos <= r.to) || null
  }
  function openTrackBarAt(pos: number) {
    const e = editor.value
    const hit = findTrackRangeAt(pos)
    if (!e || !hit) return
    const ranges = getTrackRanges()
    const index = ranges.findIndex(r => r.from === hit.from && r.to === hit.to && r.type === hit.type)
    const coords = e.view.coordsAtPos(hit.from)
    trackBar.value = {
      x: Math.max(8, coords.left),
      y: coords.bottom + 6,
      pos,
      from: hit.from,
      to: hit.to,
      index: Math.max(0, index),
      total: ranges.length,
      type: hit.type,
    }
    window.addEventListener('mousedown', closeTrackBar)
    window.addEventListener('scroll', closeTrackBar, true)
  }
  function navigateTrack(delta: number) {
    const bar = trackBar.value
    const e = editor.value
    if (!bar || !e) return
    const ranges = getTrackRanges()
    if (ranges.length < 2) return
    const nextIndex = (bar.index + delta + ranges.length) % ranges.length
    const next = ranges[nextIndex]
    e.commands.setTextSelection({ from: next.from, to: next.to })
    openTrackBarAt(next.from)
  }
  function applyTrackBar(action: 'accept' | 'reject') {
    const bar = trackBar.value
    closeTrackBar()
    const e = editor.value
    if (!bar || !e) return
    const hit = getTrackRanges().find(r => r.from === bar.from && r.to === bar.to && r.type === bar.type) || null
    if (!hit) return
    const tr = e.state.tr
    applyTrackResolution(tr, e.state.schema, expandWholeDeletedParagraph(e, hit, new Set()), action)
    tr.setMeta(trackChangeKey, 'skip')
    e.view.dispatch(tr)
    onResolved({
      action,
      html: flattenHtml(e.getHTML()),
      changeId: `range:${hit.from}-${hit.to}:${hit.type}`,
    })
  }
  function applyTrackMenu(action: 'accept' | 'reject') {
    const menu = trackMenu.value
    closeTrackMenu()
    const e = editor.value
    if (!menu || !e) return
    const hit = findTrackRangeAt(menu.pos)
    if (!hit) return
    const tr = e.state.tr
    applyTrackResolution(tr, e.state.schema, expandWholeDeletedParagraph(e, hit, new Set()), action)
    tr.setMeta(trackChangeKey, 'skip')
    e.view.dispatch(tr)
    onResolved({
      action,
      html: flattenHtml(e.getHTML()),
      changeId: `range:${hit.from}-${hit.to}:${hit.type}`,
    })
  }

  // 整段均为删除留痕时把区间扩展为整个段落节点：接受/拒绝后不留空段
  function expandWholeDeletedParagraph(e: Editor, range: { from: number; to: number; type: string }, handled: Set<number>) {
    if (range.type !== 'deleted') return range
    const $from = e.state.doc.resolve(range.from)
    const parent = $from.parent
    if (!parent.isTextblock || parent.content.size === 0) return range
    const contentStart = range.from - $from.parentOffset
    if (range.from !== contentStart || range.to !== contentStart + parent.content.size) return range
    let allDeleted = parent.childCount > 0
    parent.forEach(child => {
      if (!child.isText || !child.marks.some(m => m.type.name === 'trackChange' && m.attrs.type === 'deleted')) allDeleted = false
    })
    if (!allDeleted) return range
    const nodeStart = $from.before()
    if (handled.has(nodeStart)) return range
    handled.add(nodeStart)
    return { from: nodeStart, to: nodeStart + parent.nodeSize, type: range.type }
  }

  // 事务式处理全部留痕：单个事务内按区间逐段删除/去标记，保住 undo 历史（不再整篇 setContent）
  function resolveAllChanges(action: 'accept' | 'reject') {
    const e = editor.value
    if (!e) return ''
    const ranges = getTrackRanges()
    if (ranges.length) {
      const tr = e.state.tr
      const handledParagraphs = new Set<number>()
      // 从后往前处理，无需重新映射位置
      for (const range of ranges.reverse()) {
        const expanded = expandWholeDeletedParagraph(e, range, handledParagraphs)
        applyTrackResolution(tr, e.state.schema, expanded, action)
      }
      tr.setMeta(trackChangeKey, 'skip')
      e.view.dispatch(tr)
    }
    return flattenHtml(e.getHTML())
  }
  function acceptAllChanges() {
    return resolveAllChanges('accept')
  }
  function rejectAllChanges() {
    return resolveAllChanges('reject')
  }

  // ===== 修订计数与导航（审阅页签）=====
  const trackChangeCount = ref(0)
  function refreshTrackCount() {
    trackChangeCount.value = countEnabled() ? getTrackRanges().length : 0
  }
  const trackNavIndex = ref(-1)
  function resetTrackNav() {
    trackNavIndex.value = -1
  }
  function toolbarNavigateTrack(delta: 1 | -1) {
    const e = editor.value
    if (!e) return
    const ranges = getTrackRanges()
    if (!ranges.length) return
    trackNavIndex.value = (trackNavIndex.value + delta + ranges.length) % ranges.length
    const next = ranges[trackNavIndex.value]
    e.commands.setTextSelection({ from: next.from, to: next.to })
    openTrackBarAt(next.from)
  }

  /** 审阅页签逐条处理（WPS「接受/拒绝」本体语义）：落定当前导航所指的修订
   *  （未导航过则取第一处），随后自动定位到下一处，长文档审阅不必回正文浮动条。
   *  落定后剩余区间前移一位，原 index 即指向「下一处」。 */
  function resolveToolbarCurrent(action: 'accept' | 'reject') {
    const e = editor.value
    if (!e) return
    const ranges = getTrackRanges()
    if (!ranges.length) return
    let index = trackNavIndex.value
    if (index < 0 || index >= ranges.length) index = 0
    const hit = ranges[index]
    const tr = e.state.tr
    applyTrackResolution(tr, e.state.schema, expandWholeDeletedParagraph(e, hit, new Set()), action)
    tr.setMeta(trackChangeKey, 'skip')
    e.view.dispatch(tr)
    onResolved({
      action,
      html: flattenHtml(e.getHTML()),
      changeId: `range:${hit.from}-${hit.to}:${hit.type}`,
    })
    const rest = getTrackRanges()
    if (rest.length) {
      trackNavIndex.value = Math.min(index, rest.length - 1)
      const target = rest[trackNavIndex.value]
      e.commands.setTextSelection({ from: target.from, to: target.to })
      openTrackBarAt(target.from)
    } else {
      trackNavIndex.value = -1
    }
  }

  return {
    trackMenu,
    trackBar,
    trackChangeCount,
    openTrackMenu,
    closeTrackMenu,
    openTrackBarAt,
    closeTrackBar,
    findTrackRangeAt,
    getTrackRanges,
    navigateTrack,
    applyTrackBar,
    applyTrackMenu,
    refreshTrackCount,
    resetTrackNav,
    toolbarNavigateTrack,
    resolveToolbarCurrent,
    acceptAllChanges,
    rejectAllChanges,
  }
}
