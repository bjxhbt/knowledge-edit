import { Fragment, Node as PMNode, ResolvedPos } from '@tiptap/pm/model'
import { NodeSelection, Plugin, TextSelection, type EditorState, type Transaction } from '@tiptap/pm/state'
import type { EditorView } from '@tiptap/pm/view'
import { ReplaceStep } from '@tiptap/pm/transform'
import { updateColumnsOnResize } from '@tiptap/pm/tables'
import { trackChangeKey } from './trackChanges'
import { createRafScheduler } from '@zhishu/editor/composables/useRafScheduler'

export interface PaginationStats {
  pageCount: number
  lineCount: number
  /** 光标所在页（引擎口径）；展示时优先用 visiblePage */
  currentPage: number
  currentLine: number
  /** 视口顶部可见页（滚动容器口径）：由宿主组件在滚动时填充。
     此前引擎与宿主双写 currentPage 互相覆盖，拆成两个字段各表其义。 */
  visiblePage?: number
}

export interface PaginationOptions {
  pageNodeName: string
  pageBreakNodeName?: string
  sectionBreakNodeName?: string
  defaultSectionId?: string
  enabled?: () => boolean
  /**
   * 拖拽期冻结：图片缩放/行高拖拽的实时预览只改内联样式，但 ResizeObserver
   * 仍会触发重排——拖拽中重排会跨页搬移内容、重建页面节点，拖拽会话随之中断
   * （图片瞬移下一页、松手尺寸漂移）。冻结期间跳过一切 layout 调度，松手提交
   * 事务时本标志已复位，自然恢复重排。
   */
  frozen?: () => boolean
  onStats?: (stats: PaginationStats) => void
  /**
   * 本编辑器实例专属的撤销/重做栈。不传时插件自建一份（键盘撤销可用），
   * 但组件侧工具栏/清理逻辑要与键盘共用同一栈时必须显式传入——
   * 同页挂载多个编辑器（如对比页）时各自持有，避免快照串扰。
   */
  history?: PaginationHistory
}

interface PageRef {
  index: number
  pos: number
  node: PMNode
  dom: HTMLElement
}

interface SelectionPoint {
  zone: 'current' | 'next' | 'outside'
  relative: number
}

interface LayoutBoundary {
  page: PageRef
  cutPos: number
}

interface BreakNodeOptions {
  pageBreakNodeName: string
  sectionBreakNodeName: string
  defaultSectionId: string
}

const EPSILON = 1.5

// ============================================================================
// 分页布局的撤销/重做栈。
//
// 为什么不用 PM history：layout 引擎的 addToHistory:false 事务在 undo 时会被
// prosemirror-history 作为"事件间的 rest"重放（保持其效果），而 layout 事务是
// 整页/整篇重建，重放会抵消用户操作的撤销（按一次撤销看起来没反应，要按多次）。
// 这里自行维护操作快照栈：每次用户操作（非分页布局事务）前压栈，Mod-z /
// Mod-y / 工具栏按钮走自定义 undo/redo，恢复后 layout 自动重排。
// ============================================================================
interface HistoryEntry {
  doc: PMNode
  head: number
}

/** 连续打字合并为一步撤销的时间窗（毫秒）。 */
const TYPING_COALESCE_MS = 600

export interface PaginationHistory {
  undoStack: HistoryEntry[]
  redoStack: HistoryEntry[]
  lastRecordAt: number
  lastWasTyping: boolean

  canUndo(): boolean
  canRedo(): boolean
  clear(): void
  /**
   * 用户操作前压栈（在 appendTransaction 中调用，state 为操作前状态）。
   * coalesce 为 true 且上一条目也是打字（时间窗内）时不重复压栈——栈顶保留的
   * 是这串输入开始前的文档，一次撤销退回整串输入（Word 语义）。任何非纯文本
   * 输入操作（格式、表格、删除等）都真实压栈，不会被合并。
   */
  record(state: EditorState, coalesce?: boolean): void
  undo(view: EditorView, pageNodeName: string): boolean
  redo(view: EditorView, pageNodeName: string): boolean
}

/** 每个编辑器实例一份撤销栈：模块级单例会让同页多编辑器（对比页）快照互串。 */
export function createPaginationHistory(): PaginationHistory {
  return {
    undoStack: [] as HistoryEntry[],
    redoStack: [] as HistoryEntry[],
    lastRecordAt: 0,
    lastWasTyping: false,

    canUndo() {
      return this.undoStack.length > 0
    },
    canRedo() {
      return this.redoStack.length > 0
    },
    clear() {
      this.undoStack = []
      this.redoStack = []
      this.lastRecordAt = 0
      this.lastWasTyping = false
    },
    record(state: EditorState, coalesce = false) {
      const now = Date.now()
      const merge = coalesce && this.lastWasTyping && this.undoStack.length > 0 && now - this.lastRecordAt < TYPING_COALESCE_MS
      this.lastRecordAt = now
      this.lastWasTyping = coalesce
      this.redoStack = []
      if (merge) return
      this.undoStack.push({ doc: state.doc, head: state.selection.head })
      // 栈上限，避免极端输入下内存无限增长
      if (this.undoStack.length > 200) this.undoStack.shift()
      if (typeof document !== 'undefined') {
        let cw: unknown = 'no-table'
        state.doc.descendants(n => {
          if (n.type.name === 'table') {
            cw = n.firstChild?.firstChild?.attrs.colwidth ?? null
            return false
          }
          return true
        })
        document.body.setAttribute('data-hist-probe', `record:stack=${this.undoStack.length}:colwidth=${JSON.stringify(cw)}`)
      }
    },
    undo(view: EditorView, pageNodeName: string): boolean {
      const entry = this.undoStack.pop()
      if (typeof document !== 'undefined') {
        let cw: unknown = entry ? 'no-table' : 'empty'
        entry?.doc.descendants(n => {
          if (n.type.name === 'table') {
            cw = n.firstChild?.firstChild?.attrs.colwidth ?? null
            return false
          }
          return true
        })
        document.body.setAttribute('data-hist-probe', `undo:rest=${this.undoStack.length}:colwidth=${JSON.stringify(cw)}`)
      }
      if (!entry) return false
      this.redoStack.push({ doc: view.state.doc, head: view.state.selection.head })
      applyHistoryDoc(view, entry.doc, entry.head, pageNodeName)
      return true
    },
    redo(view: EditorView, pageNodeName: string) {
      const entry = this.redoStack.pop()
      if (!entry) return false
      this.undoStack.push({ doc: view.state.doc, head: view.state.selection.head })
      applyHistoryDoc(view, entry.doc, entry.head, pageNodeName)
      return true
    },
  }
}

function applyHistoryDoc(view: EditorView, doc: PMNode, head: number, pageNodeName: string) {
  void pageNodeName
  const tr = view.state.tr
  tr.replaceWith(0, tr.doc.content.size, doc.content)
  tr.setMeta('pagination', true).setMeta('addToHistory', false)
  // 撤销恢复是整篇重建：修订留痕插件若把它当作用户插入，整篇会被打上“新增”标记
  tr.setMeta(trackChangeKey, 'skip')
  // 恢复光标（clamp + 容错）
  const max = tr.doc.content.size
  const safe = Math.max(1, Math.min(max - 1, head))
  try {
    tr.setSelection(TextSelection.create(tr.doc, safe, safe))
  } catch {
    tr.setSelection(TextSelection.near(tr.doc.resolve(safe)))
  }
  view.dispatch(tr)
  syncTableColgroups(view)
}

/** 自定义撤销/重做整篇重建后，columnResizing 的 TableView 存在 colgroup 不随
 *  节点重算的残态（单元格已按新节点重渲染，列宽样式却停留在拖拽后的值），
 *  这里按文档节点把每张表的 colgroup/表宽强制再同步一次。36 与编辑器
 *  Table.configure({ cellMinWidth: 36 }) 保持一致。 */
function syncTableColgroups(view: EditorView) {
  view.dom.querySelectorAll('table').forEach(el => {
    if (!(el instanceof HTMLTableElement)) return
    const colgroup = el.querySelector('colgroup')
    if (!colgroup) return
    let tablePos: number
    try {
      tablePos = view.posAtDOM(el, 0) - 1
    } catch {
      return
    }
    const node = view.state.doc.nodeAt(tablePos)
    if (!node || node.type.name !== 'table') return
    updateColumnsOnResize(node, colgroup, el, 36)
  })
}

/**
 * 用户操作的 Mod-z / Mod-y 由分页插件统一处理，避免 PM history 的
 * rest 抵消（需同时停用 StarterKit 的 history，否则其 keymap 注册在前会抢先命中）。
 * 不拦截 Mod-Shift-z：浏览器环境里 Shift 组合键常与浏览器/输入法冲突，
 * 重做统一走 Mod-y。
 */
function handleUndoRedoKey(view: EditorView, event: KeyboardEvent, pageNodeName: string, history: PaginationHistory): boolean {
  if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return false
  const key = event.key.toLowerCase()
  const isUndo = key === 'z'
  const isRedo = key === 'y'
  if (!isUndo && !isRedo) return false
  // 只读/对比视图不允许撤销恢复
  if (!view.editable) return false
  event.preventDefault()
  if (isRedo) history.redo(view, pageNodeName)
  else history.undo(view, pageNodeName)
  return true
}

/** 批次内全部为“光标处插入纯文本”的事务（连续打字/输入法），用于撤销合并。 */
function isTypingBatch(transactions: readonly Transaction[]) {
  return transactions.every(tr =>
    tr.steps.every(step => {
      if (!(step instanceof ReplaceStep)) return false
      if (step.from !== step.to) return false
      // slice.content 是 Fragment，没有 every/数组方法：手动遍历判断全部为文本节点
      let allText = true
      step.slice.content.forEach(node => {
        if (!node.isText) allText = false
      })
      return allText
    }),
  )
}

/**
 * Paginate using the DOM that ProseMirror actually renders.
 *
 * The browser remains the source of truth for glyph widths, font fallback,
 * inline marks and line wrapping. The plugin only turns the measured result
 * into page nodes; it never estimates line count from character count.
 */
export function createPaginationPlugin(options: PaginationOptions) {
  const isEnabled = () => options.enabled?.() ?? true
  const isFrozen = () => options.frozen?.() ?? false
  const breakOptions: BreakNodeOptions = {
    pageBreakNodeName: options.pageBreakNodeName || 'govPageBreak',
    sectionBreakNodeName: options.sectionBreakNodeName || 'govSectionBreak',
    defaultSectionId: options.defaultSectionId || 'section-1',
  }
  // 撤销栈按编辑器实例持有：组件传入（工具栏与键盘共用）或插件自建
  const history = options.history ?? createPaginationHistory()

  // ── 活锁熔断（闪屏保险丝）─────────────────────────────────────
  // 优化通道（defrag/merge/flow）与 overflow 之间可能在像素临界处成环
  // （flow 搬上去 / split 推下来），布局事务每帧重派、表格 DOM 反复重建，
  // 表现为疯狂闪现且表格无法选中删除。以结构签名检测环：同一签名在近 16
  // 次布局里第三次出现即判定成环，熔断三个优化通道（保留 forced-break /
  // overflow / normalize 基础通道，只下不上必然收敛），直到下一次真实用户
  // 编辑才恢复。宁可次优稳定，不可闪屏死循环。
  let layoutSignatures: string[] = []
  let layoutDamped = false

  // ── 滚动锚定（跨页粘贴的视口稳定）─────────────────────────────
  // 根因：PM 粘贴命令固定附带 scrollIntoView，大块粘贴后光标位于数页之外，
  // scrollToSelection 会把滚动容器整屏拽向新光标——原视口内容（粘贴点上方的
  // 文字）被顶出屏幕；随后的分页级联整页重建 DOM，对滚动位置也没有任何保持。
  // 这里在引擎层建立通用锚定，对「批量插入」类用户事务（粘贴/拖放/AI 插入等
  // 所有触发路径）自动生效：取消该次自动滚动 + 把视口钉在编辑起点，布局级联
  // 期间每帧校正漂移，级联静止或用户主动滚动即释放。后续新增任何会触发跨页
  // 重排的功能都自动继承视口稳定，无需各自处理滚动。
  interface ScrollAnchor {
    pos: number // 编辑起点（捕获时 selection.from），随布局事务 mapping 平移
    y: number // 捕获时锚点在视口中的 Y（client 坐标）
    bornAt: number
  }
  /** 插入内容规模门槛：达到才算「批量插入」（跨页粘贴的最小形态）。
   *  打字/输入法单次提交远低于此，保持默认的光标跟随滚动。 */
  const BULK_INSERT_MIN = 24
  /** 锚定最长存活时间：级联异常拖长时熔断，交还控制权。 */
  const ANCHOR_TIMEOUT_MS = 8000
  /** 连续多少帧锚点无漂移即视为级联静止，释放锚定。 */
  const ANCHOR_QUIET_FRAMES = 3
  let scrollAnchor: ScrollAnchor | null = null
  let suppressAutoScrollOnce = false
  // 本批次事务特征（appendTransaction 先于 updatePluginViews 执行，供 view.update
  // 的锚定捕获判定；布局事务带 pagination meta，用户事务按内容增量区分规模）
  let batchWasLayout = false
  let batchSizeDelta = 0

  return new Plugin({
    appendTransaction(transactions, oldState, newState) {
      // 批次特征先于所有早退计算；顺带作废上一批未被消费的滚动抑制标记
      // （该批次没有触发 scrollToSelection，标记已过期）。batchWasLayout 用
      // 「全部 docChanged 事务均为布局事务」判定：用户粘贴后引擎追加清理事务
      // 的混合批次仍算用户批次，锚定捕获不被误跳过。
      const docChangedTxs = transactions.filter(transaction => transaction.docChanged)
      batchWasLayout = docChangedTxs.length > 0 && docChangedTxs.every(transaction => transaction.getMeta('pagination') === true)
      batchSizeDelta = docChangedTxs.length > 0 ? newState.doc.content.size - oldState.doc.content.size : 0
      suppressAutoScrollOnce = false
      // 滚动锚点位置随本批次 mapping 平移：布局重建/用户在锚点前方再插入都会
      // 整体移动其后内容；锚点所在区域被替换删除（如整篇撤销重建）则放弃
      // 锚定，退回默认行为。
      if (scrollAnchor && docChangedTxs.length > 0) {
        let pos = scrollAnchor.pos
        let deleted = false
        for (const transaction of transactions) {
          const result = transaction.mapping.mapResult(pos)
          pos = result.pos
          deleted = deleted || result.deleted
        }
        scrollAnchor = deleted || pos < 0 || pos > newState.doc.content.size ? null : { ...scrollAnchor, pos }
      }
      if (!isEnabled() || docChangedTxs.length === 0) return null

      const tr = newState.tr
      let changed = false
      // 有序列表碎片缝合：对布局事务批次也生效——碎片正是在布局回流中落到
      // 同一页的（见 applyListFragmentDefrag）。放在段落续段清理之后执行，
      // 扫描 tr.doc 当前态，位置天然已含前面清理的偏移。
      if (applyListFragmentDefrag(tr, options.pageNodeName)) changed = true

      // 分页布局事务（含自定义 undo/redo 恢复）不压栈、不清理
      if (transactions.some(transaction => transaction.getMeta('pagination') === true)) {
        if (changed) return tr.setMeta('pagination', true).setMeta('addToHistory', false)
        return null
      }

      // 用户操作（非布局事务）：把操作前的 doc 压入撤销栈。
      // 注意 layout 的 rAF 重排事务带 pagination meta，不会走到这里。
      const userOps = transactions.filter(t => t.docChanged && t.getMeta('addToHistory') !== false)
      if (userOps.length > 0) {
        history.record(oldState, isTypingBatch(transactions))
        // 真实用户编辑：清除活锁熔断状态，恢复全部优化通道
        layoutSignatures = []
        layoutDamped = false
      }

      // The head of a continuation paragraph can live on a previous page with
      // empty lines (user-created blank paragraphs) after it. Track the last
      // *non-empty* paragraph across page boundaries instead of the literal
      // previous sibling, so a continuation whose head still exists is never
      // stripped — stripping it would permanently split one logical paragraph
      // into two once the flattened HTML is persisted and reloaded.
      let previousNonEmptyParagraph: PMNode | null = null

      const visit = (container: PMNode, containerPos: number) => {
        let offset = 0
        container.forEach((node, _childOffset) => {
          const pos = containerPos + 1 + offset
          if (node.type.name === 'paragraph') {
            if (node.attrs.paginationContinuation === true) {
              const keep = previousNonEmptyParagraph !== null && node.content.size > 0
              if (!keep) {
                tr.setNodeMarkup(pos, node.type, { ...node.attrs, paginationContinuation: false }, node.marks)
                changed = true
              }
            }
            if (node.content.size > 0) previousNonEmptyParagraph = node
          } else if (!node.isTextblock) {
            visit(node, pos)
          }
          offset += node.nodeSize
        })
      }

      newState.doc.forEach((page, pagePos) => {
        if (page.type.name !== options.pageNodeName) return
        visit(page, pagePos)
      })

      if (!changed) return null
      return tr.setMeta('pagination', true).setMeta('addToHistory', false)
    },
    props: {
      // 批量插入（跨页粘贴等）触发的 PM 默认 scrollToSelection 会把视口整屏
      // 拽向新光标，原视口内容被顶出屏幕。锚定激活时取消这一次自动滚动
      // （一次性消费），视口由滚动锚定钉在编辑起点；打字等小编辑不激活锚定，
      // 保持光标跟随不受影响。执行时序：updatePluginViews 先于
      // scrollToSelection，标记在 view.update 捕获时置位、在此消费，同批可靠。
      handleScrollToSelection() {
        if (suppressAutoScrollOnce) {
          suppressAutoScrollOnce = false
          return true
        }
        return false
      },
      // 跨页 Backspace/Delete：页尾段末按 Delete（或页首段首按 Backspace）在 Word
      // 中会合并前后两段并整体重排。但 paginationPage 是 isolating 节点，PM 的
      // joinBackward/joinForward 不会跨越页面边界，导致按键"无效"。这里手动完成
      // 等价操作：把目标段内容并入当前段、删除空出的段落（页面只剩一段时删除
      // 整页），随后 layout 自动重新分页。仅处理页面直接子段落（depth 2）的
      // 段首/段末边界；页内 join、非空选区、图片/表格块仍走默认行为。
      handleKeyDown(view, event) {
        // 拦截 Mod-z / Mod-y：走自定义撤销栈，避免 PM history 重放
        // layout 的 addToHistory:false 事务抵消用户操作。
        if (handleUndoRedoKey(view, event, options.pageNodeName, history)) return true
        if (!isEnabled() || (event.key !== 'Delete' && event.key !== 'Backspace')) return false
        const { state } = view
        const pages = collectPages(view, options.pageNodeName)
        const tr = state.tr

        // 合并/删除后把光标设到指定位置，避免落入图片等原子节点内部。
        const setCaret = (pos: number) => {
          const max = tr.doc.content.size
          const safe = Math.max(1, Math.min(max - 1, pos))
          try {
            tr.setSelection(TextSelection.create(tr.doc, safe, safe))
          } catch {
            tr.setSelection(TextSelection.near(tr.doc.resolve(safe)))
          }
        }

        // 图片位于下一页首块时，浏览器可能给出 GapCursor，也可能给出位于页面
        // 内容起点的空 TextSelection（取决于是否加载 gapcursor 插件）。两种选区
        // 的视觉效果都是“图片上方的横向光标”，因此不能只判断 selection JSON 类型。
        if (event.key === 'Backspace' && state.selection.empty) {
          const boundaryPage = pages.find(item => state.selection.from === item.pos + 1 && item.node.firstChild?.type.name === 'image')
          if (boundaryPage) {
            const pageIndex = pages.findIndex(item => item.pos === boundaryPage.pos)
            const prevPage = pages[pageIndex - 1]
            const prevLast = prevPage?.node.lastChild
            if (!prevPage || !prevLast) return false

            const prevLastStart = prevPage.pos + 1 + prevPage.node.content.size - prevLast.nodeSize
            if (prevLast.isTextblock && prevLast.content.size > 0) {
              const deleteTo = prevLastStart + 1 + prevLast.content.size
              const deleteFrom = previousCharacterPos(state.doc, prevLastStart + 1, deleteTo)
              if (deleteFrom >= deleteTo) return false
              tr.delete(deleteFrom, deleteTo)
              const mappedSelection = state.selection.map(tr.doc, tr.mapping)
              try {
                tr.setSelection(mappedSelection)
              } catch {
                setCaret(tr.mapping.map(state.selection.from))
              }
              event.preventDefault()
              view.dispatch(tr)
              return true
            }

            // 上一页末尾是空段落：删除空行后让图片按真实剩余空间决定是否回流。
            if (prevLast.type.name === 'paragraph' && prevLast.content.size === 0) {
              if (prevPage.node.childCount > 1) tr.delete(prevLastStart, prevLastStart + prevLast.nodeSize)
              else tr.delete(prevPage.pos, prevPage.pos + prevPage.node.nodeSize)
              const mappedSelection = state.selection.map(tr.doc, tr.mapping)
              try {
                tr.setSelection(mappedSelection)
              } catch {
                setCaret(tr.mapping.map(state.selection.from))
              }
              event.preventDefault()
              view.dispatch(tr)
              return true
            }
          }
        }

        // 第一次退格后，ProseMirror 可能把图片前的边界选区规范化为图片
        // NodeSelection。只要图片是下一页首块，Backspace 仍应删除上一页末尾字符，
        // 不能误删图片本身；Delete/直接点选图片的删除语义保持不变。
        if (event.key === 'Backspace' && state.selection instanceof NodeSelection && state.selection.node.type.name === 'image') {
          const imageSelection = state.selection
          const page = pages.find(item => imageSelection.from === item.pos + 1)
          const pageIndex = page ? pages.findIndex(item => item.pos === page.pos) : -1
          const prevPage = pageIndex > 0 ? pages[pageIndex - 1] : null
          const prevLast = prevPage?.node.lastChild
          if (page?.node.firstChild?.type.name === 'image' && prevPage && prevLast?.isTextblock && prevLast.content.size > 0) {
            const prevLastStart = prevPage.pos + 1 + prevPage.node.content.size - prevLast.nodeSize
            const deleteTo = prevLastStart + 1 + prevLast.content.size
            const deleteFrom = previousCharacterPos(state.doc, prevLastStart + 1, deleteTo)
            if (deleteFrom < deleteTo) {
              tr.delete(deleteFrom, deleteTo)
              const mapped = tr.mapping.map(imageSelection.from)
              try {
                tr.setSelection(TextSelection.create(tr.doc, mapped, mapped))
              } catch {
                setCaret(mapped)
              }
              event.preventDefault()
              view.dispatch(tr)
              return true
            }
          }
        }

        // 点选图片/表格（NodeSelection）时 Backspace/Delete 删除该块。
        // 直接子块的 NodeSelection 位于 page 深度（而不是段落深度），不能用固定
        // depth===2 判断，否则跨页图片被选中后按 Backspace 会直接落到默认处理。
        if (state.selection instanceof NodeSelection) {
          const selection = state.selection
          const $from = selection.$from
          const parent = $from.parent
          const childIndex = $from.index($from.depth)
          if (parent.type.name === options.pageNodeName && selection.node.type.name !== 'paragraph') {
            const pagePos = $from.before($from.depth)
            const page = pages.find(item => item.pos === pagePos)
            if (!page || childIndex < 0 || page.node.childCount <= childIndex) return false

            const nodeStart = selection.from
            const nodeEnd = selection.to
            if (page.node.childCount > 1) {
              tr.delete(nodeStart, nodeEnd)
              setCaret(tr.mapping.map(nodeStart))
            } else if (pages.length > 1) {
              // 页面必须保持 block+；删除唯一块时一并删除整页。
              tr.delete(page.pos, page.pos + page.node.nodeSize)
              setCaret(tr.mapping.map(page.pos))
            } else {
              // 文档至少保留一个可编辑页面，唯一页面的图片替换为空段落。
              const paragraph = state.schema.nodes.paragraph.create()
              tr.replaceWith(nodeStart, nodeEnd, paragraph)
              setCaret(tr.mapping.map(nodeStart + 1))
            }
            view.dispatch(tr)
            return true
          }
        }
        // 列表后的空行（页面直接子空段落、前一块是列表）：Backspace 删除空行
        // 本身，光标落到列表末条目末尾。交给 PM 默认会把空段 join 进列表末条目
        // 变成"内嵌空行"——行删不掉，前缀还多挂一行。
        if (event.key === 'Backspace' && state.selection.empty) {
          const $h = state.selection.$head
          if ($h.depth === 2 && $h.node(1).type.name === options.pageNodeName && $h.node(2).type.name === 'paragraph' && $h.node(2).content.size === 0 && $h.pos === $h.before(2) + 1 && $h.index(1) > 0) {
            const prevSibling = $h.node(1).child($h.index(1) - 1)
            if (prevSibling.type.name === 'bulletList' || prevSibling.type.name === 'orderedList') {
              const pageAt = $h.before(1)
              const pageRef = pages.find(item => item.pos === pageAt)
              if (pageRef) {
                const paraStart = $h.before(2)
                if (pageRef.node.childCount > 1) tr.delete(paraStart, paraStart + $h.node(2).nodeSize)
                else tr.delete(pageAt, pageAt + pageRef.node.nodeSize)
                // 光标必须落在列表末条目末段落内部（越过 ul/li/p 三层闭合 token）：
                // 用 paraStart-1 会被 near() 兜到 ul 边界的深度 2 位置（GapCursor 态），
                // 下一次回车在列表守卫处静默失效（「按一下没反应，再按一下才正常」）
                setCaret(paraStart - 3)
                event.preventDefault()
                view.dispatch(tr)
                return true
              }
            }
          }
        }

        if (!state.selection.empty) return false
        const $head = state.selection.$head
        // 光标必须位于「页面直接子段落」内（含段内 text，depth≥3 也接受）。
        if ($head.depth < 2) return false
        if ($head.node(1).type.name !== options.pageNodeName) return false
        // 光标位于「页首列表首条目首段行首」按 Backspace：镜像跨页合并——条目
        // 壳删除、文字接进上一页末块（末段或同型列表的末条目），与 Delete 分支
        // 的下一页首列表互为镜像；图片/表格/分页符场景仍走各自既有分支。
        if (event.key === 'Backspace' && $head.depth >= 4 && ($head.node(2).type.name === 'orderedList' || $head.node(2).type.name === 'bulletList') && $head.node(3).type.name === 'listItem' && $head.node(4).type.name === 'paragraph' && $head.index(1) === 0 && $head.node(2) === $head.node(1).firstChild && $head.node(3) === $head.node(2).firstChild && $head.node(4) === $head.node(3).firstChild && $head.pos === $head.before(4) + 1) {
          const listPagePos = $head.before(1)
          const listPageIndex = pages.findIndex(p => p.pos === listPagePos)
          const listPage = listPageIndex >= 0 ? pages[listPageIndex] : null
          const prevPage = listPageIndex > 0 ? pages[listPageIndex - 1] : null
          const prevLast = prevPage?.node.lastChild
          if (listPage && prevPage && prevLast && (prevLast.type.name === 'paragraph' || prevLast.type.name === $head.node(2).type.name)) {
            const listNode = $head.node(2)
            const liNode = $head.node(3)
            const paraNode = $head.node(4)
            const listStart = listPagePos + 1
            const liStart = listStart + 1
            const singleLi = listNode.childCount === 1
            const singlePara = liNode.childCount === 1
            if (listPage.node.childCount === 1 && singleLi) {
              tr.delete(listPagePos, listPagePos + listPage.node.nodeSize)
            } else if (singleLi) {
              tr.delete(listStart, listStart + listNode.nodeSize)
            } else if (singlePara) {
              tr.delete(liStart - 1, liStart - 1 + liNode.nodeSize)
            } else {
              tr.delete(liStart, liStart + paraNode.nodeSize)
            }
            // 删除范围全在本页，上一页位置不受影响
            if (prevLast.type.name === 'paragraph') {
              // 文字并入上页末段
              const prevLastStart = prevPage.pos + 1 + prevPage.node.content.size - prevLast.nodeSize
              const prevLastEnd = prevLastStart + 1 + prevLast.content.size
              if (paraNode.content.size > 0) {
                tr.insert(prevLastEnd, paraNode.content)
                setCaret(prevLastEnd + paraNode.content.size)
              } else {
                setCaret(prevLastEnd)
              }
            } else {
              // 上页末是同型列表：首条目文字接进末条目末段（前缀语义延续，
              // 而不是落给默认 lift 把条目拽出列表丢前缀）
              const listContentEnd = prevPage.pos + 1 + prevPage.node.content.size
              if (paraNode.content.size > 0) {
                tr.insert(listContentEnd - 2, paraNode.content)
                setCaret(listContentEnd - 2 + paraNode.content.size)
              } else {
                setCaret(listContentEnd - 2)
              }
            }
            event.preventDefault()
            view.dispatch(tr)
            return true
          }
        }
        if ($head.node(2).type.name !== 'paragraph') return false
        const paraStart = $head.before(2) // 段落起点
        const paraEnd = $head.after(2) // 段落之后
        const paraContentStart = paraStart + 1 // 段内容起点
        const paraContentEnd = paraEnd - 1 // 段内容末尾（段闭合前）
        // 段落在页面中的索引 = $head.index(1)
        const paraIndex = $head.index(1)
        const pageChildCount = $head.node(1).childCount
        // 页面在 doc 中的索引
        const pagePos = $head.before(1)
        const pageIndex = pages.findIndex(p => p.pos === pagePos)
        if (pageIndex < 0) return false
        const page = pages[pageIndex]

        // 删除页面内/跨页相邻的原子块（仅图片/表格），返回 true 表示已处理。
        // 必须白名单：此前只排除 paragraph，列表 ul/ol 等容器块会被当成"原子块"
        // 整体删除——正文段末按一次 Delete 就把后面的整个列表吞掉（内容丢失）。
        // 表格是跨页拆分的：删除按整条逻辑链（头段+续段）一次删完。
        const deleteAdjacentAtomic = (block: PMNode, blockInPage: PageRef, blockParaIndex: number, afterPos: number): boolean => {
          if (block.type.name !== 'image' && block.type.name !== 'table') return false
          const blockStart = blockInPage.pos + 1 + childOffset(blockInPage.node, blockParaIndex)
          let delFrom = blockStart
          let delTo = blockStart + block.nodeSize
          if (block.type.name === 'table') {
            const linked = (a: { last: boolean }, b: { first: boolean; cont: boolean }) => a.last && b.first && b.cont
            const segs: Array<{ pos: number; end: number; first: boolean; last: boolean; cont: boolean }> = []
            pages.forEach(pg => {
              pg.node.forEach((child, offset) => {
                if (child.type.name !== 'table') return
                const pos = pg.pos + 1 + offset
                segs.push({
                  pos,
                  end: pos + child.nodeSize,
                  first: offset === 0,
                  last: offset + child.nodeSize === pg.node.content.size,
                  cont: child.attrs.paginationContinuation === true,
                })
              })
            })
            const idx = segs.findIndex(s => s.pos === blockStart)
            if (idx >= 0) {
              let s = idx
              let t = idx
              while (s > 0 && linked(segs[s - 1], segs[s])) s -= 1
              while (t < segs.length - 1 && linked(segs[t], segs[t + 1])) t += 1
              delFrom = segs[s].pos
              delTo = segs[t].end
            }
          }
          tr.delete(delFrom, delTo)
          setCaret(tr.mapping.map(afterPos))
          view.dispatch(tr)
          return true
        }

        if (event.key === 'Delete') {
          // 光标在段尾：删除后一块（图片/表格），否则合并段落。
          if ($head.pos !== paraContentEnd) return false
          if (paraIndex < pageChildCount - 1) {
            // 同页后一块
            if (deleteAdjacentAtomic($head.node(1).child(paraIndex + 1), page, paraIndex + 1, $head.pos)) return true
            return false // 同页段落合并交给 PM 默认
          }
          // 页尾段 → 下一页首块
          const nextPage = pages[pageIndex + 1]
          if (!nextPage) return false
          const nextFirst = nextPage.node.firstChild
          if (!nextFirst) return false
          if (deleteAdjacentAtomic(nextFirst, nextPage, 0, $head.pos)) return true
          // 下一页首块是列表：Word 语义——首条目文字并入当前段末、条目原点随壳
          // 消失（列表只剩该条目时连列表壳删、页面只剩该列表时连整页删），其余
          // 条目保持列表态留在原页。此前这里直接 return false（按键"无效"）。
          if (nextFirst.type.name === 'orderedList' || nextFirst.type.name === 'bulletList') {
            const firstLi = nextFirst.firstChild
            const firstPara = firstLi?.firstChild
            if (firstLi && firstPara && firstPara.type.name === 'paragraph') {
              const listStart = nextPage.pos + 1
              const liStart = listStart + 1
              const singleLi = nextFirst.childCount === 1
              const singlePara = firstLi.childCount === 1
              if (nextPage.node.childCount === 1 && singleLi) {
                tr.delete(nextPage.pos, nextPage.pos + nextPage.node.nodeSize)
              } else if (singleLi) {
                tr.delete(listStart, listStart + nextFirst.nodeSize)
              } else if (singlePara) {
                tr.delete(liStart - 1, liStart - 1 + firstLi.nodeSize)
              } else {
                tr.delete(liStart, liStart + firstPara.nodeSize)
              }
              if (firstPara.content.size > 0) {
                // 删除范围在光标之后，$head.pos 不受映射影响
                tr.insert($head.pos, firstPara.content)
                setCaret($head.pos + firstPara.content.size)
              } else {
                setCaret($head.pos)
              }
              event.preventDefault()
              view.dispatch(tr)
              return true
            }
          }
          // 下一页首块不是段落（标题/引用等容器块）：走"内容裸插"会毁掉
          // 块级结构（标题降级成正文），按键无效交给默认更安全。
          if (nextFirst.type.name !== 'paragraph') return false
          // 下一页首段：内容并入当前段（空行则只删段）
          const nextStart = nextPage.pos + 1
          if (nextPage.node.childCount > 1) tr.delete(nextStart, nextStart + nextFirst.nodeSize)
          else tr.delete(nextPage.pos, nextPage.pos + nextPage.node.nodeSize)
          if (nextFirst.content.size > 0) {
            const insertPos = tr.mapping.map($head.pos)
            tr.insert(insertPos, nextFirst.content)
            setCaret(insertPos + nextFirst.content.size)
          } else {
            setCaret(tr.mapping.map($head.pos))
          }
        } else {
          // Backspace：光标在段首 → 删除前一块（图片/表格），否则合并段落。
          if ($head.pos !== paraContentStart) return false
          if (paraIndex > 0) {
            // 同页前一块（如：同页内图片后的段落）
            if (deleteAdjacentAtomic($head.node(1).child(paraIndex - 1), page, paraIndex - 1, $head.pos)) return true
            return false // 同页段落合并交给 PM 默认
          }
          // 页首段 → 上一页末块
          const prevPage = pages[pageIndex - 1]
          if (!prevPage) return false
          const prevLast = prevPage.node.lastChild
          if (!prevLast) return false
          if (isPageBreakNode(prevLast, breakOptions.pageBreakNodeName) || isSectionBreakNode(prevLast, breakOptions.sectionBreakNodeName)) {
            // 上一页末块是手动分页/分节符：删除分隔符本身，当前段保留在原页。
            // 交给 PM 默认会被页面 isolating 阻断（joinBackward 不跨页），按键失效。
            const prevLastStart = prevPage.pos + 1 + (prevPage.node.content.size - prevLast.nodeSize)
            tr.delete(prevLastStart, prevLastStart + prevLast.nodeSize)
            setCaret(tr.mapping.map(paraContentStart))
            view.dispatch(tr)
            return true
          }
          if (prevLast.type.name !== 'paragraph') {
            // 上一页末块是图片/表格 → 删除它（图片在下一页第一行时光标在图片后
            // Backspace = 删除图片），当前段保留
            if (deleteAdjacentAtomic(prevLast, prevPage, prevPage.node.childCount - 1, $head.pos)) return true
            return false
          }
          // 上一页末段：当前段内容并入（空行则只删段）
          const curContent = $head.node(2).content
          const curStart = page.pos + 1
          if (page.node.childCount > 1) tr.delete(curStart, curStart + $head.node(2).nodeSize)
          else tr.delete(page.pos, page.pos + page.node.nodeSize)
          const prevLastStart = prevPage.pos + 1 + (prevPage.node.content.size - prevLast.nodeSize)
          const prevLastEnd = tr.mapping.map(prevLastStart + 1 + prevLast.content.size)
          if (curContent.size > 0) {
            tr.insert(prevLastEnd, curContent)
            setCaret(prevLastEnd + curContent.size)
          } else {
            // 当前段为空（空行）：只删段，光标停上一页末段末尾
            setCaret(prevLastEnd)
          }
        }

        try {
          view.dispatch(tr)
        } catch {
          return false
        }
        return true
      },
    },
    view(view) {
      const raf = createRafScheduler()
      let disposed = false
      let layingOut = false
      // 已绑定 ResizeObserver 的页面 DOM 与页面内图片。layout 会重建页面节点
      // （replaceWith），旧节点上的 observer 自动失效，需要在节点替换后同步重新绑定。
      // 图片是唯一不产生 doc 变化、也不改变页面尺寸的"格式调整"：图片在加载完成
      // 或上传后按比例撑高时（img 无固定 height），页面内容高度变化但页面节点尺寸
      // 不变，ResizeObserver 观察 img 才能触发重排，避免内容被裁剪或页面留空。
      const observedPageDoms = new Set<Element>()
      const observedImgs = new Set<Element>()

      const schedule = () => {
        if (disposed || !isEnabled() || isFrozen()) return
        raf.run(() => {
          if (disposed || layingOut || !isEnabled() || isFrozen()) return
          layout(view)
        })
      }

      // 观察 view.dom 之外的每个物理页：页边距 / 页宽等 CSS 变量变化会改变页面
      // 的 content-box（padding 变化），ResizeObserver 据此触发重排，让内容在
      // 页间重新流动（缩小边距 → 下页内容回退上页；增大边距 → 本页内容顶到下页）。
      const resizeObserver = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(schedule) : null
      resizeObserver?.observe(view.dom)

      const syncPageObservation = (pages: PageRef[]) => {
        if (!resizeObserver) return
        // page.dom 是 HTMLElement，但与 Element 集合互查需要统一类型
        const current = new Set<Element>(pages.map(page => page.dom))
        for (const el of observedPageDoms) {
          if (!current.has(el)) {
            resizeObserver.unobserve(el)
            observedPageDoms.delete(el)
          }
        }
        for (const el of current) {
          if (!observedPageDoms.has(el)) {
            resizeObserver.observe(el)
            observedPageDoms.add(el)
          }
        }
        // 同步观察页面内图片（含续行跨页的图片），图片加载/尺寸变化触发重排
        const currentImgs = new Set<Element>()
        for (const pageDom of current) {
          pageDom.querySelectorAll('img').forEach(img => currentImgs.add(img))
        }
        for (const el of observedImgs) {
          if (!currentImgs.has(el) || !el.isConnected) {
            resizeObserver.unobserve(el)
            observedImgs.delete(el)
          }
        }
        for (const el of currentImgs) {
          if (!observedImgs.has(el)) {
            resizeObserver.observe(el)
            observedImgs.add(el)
          }
        }
      }

      const fontsReady = document.fonts?.ready
      fontsReady?.then(schedule).catch(() => undefined)

      const layout = (currentView: EditorView) => {
        if (layingOut || disposed || !isEnabled()) return
        layingOut = true
        let changed = false

        try {
          const pages = collectPages(currentView, options.pageNodeName)
          syncPageObservation(pages)
          // 活锁检测：本 pass 结构签名与上次不同才记账；同一签名在环上反复
          // 出现（16 次窗口内第 3 次）即判定成环，熔断优化通道。
          if (!layoutDamped) {
            let tableCount = 0
            let rowCount = 0
            currentView.state.doc.descendants(node => {
              if (node.type.name === 'table') {
                tableCount += 1
                rowCount += node.childCount
              }
              return true
            })
            const sig = `${pages.length}|${tableCount}|${rowCount}|${currentView.state.doc.content.size}`
            if (layoutSignatures[layoutSignatures.length - 1] !== sig) {
              const seen = layoutSignatures.reduce((acc, item) => acc + (item === sig ? 1 : 0), 0)
              layoutSignatures.push(sig)
              if (layoutSignatures.length > 16) layoutSignatures.shift()
              if (seen >= 2) {
                layoutDamped = true
                console.warn('[pagination] layout oscillation detected, damping optimization passes until next user edit')
              }
            }
          }
          const forcedBreak = findFirstForcedBreak(pages, breakOptions.pageBreakNodeName)
          if (forcedBreak && applyOverflow(currentView, forcedBreak, options.pageNodeName, breakOptions)) {
            changed = true
            return
          }
          const sectionUpdate = normalizePageSectionAttrs(currentView, pages, options.pageNodeName, breakOptions)
          if (sectionUpdate) {
            changed = true
            return
          }
          const listStarts = normalizeListContinuationStarts(currentView, pages)
          if (listStarts) {
            changed = true
            return
          }
          // 同页表格碎片整理：先于溢出/合并，剔除级联拆分残留的克隆表头冗余
          if (!layoutDamped && applySamePageTableDefrag(currentView, pages, options.pageNodeName)) {
            changed = true
            return
          }
          const overflow = findFirstOverflow(currentView, pages)
          if (overflow && applyOverflow(currentView, overflow, options.pageNodeName, breakOptions)) {
            changed = true
            return
          }

          const underflow = layoutDamped ? null : findFirstMergeCandidate(pages, breakOptions)
          if (underflow) {
            try {
              if (applyMerge(currentView, underflow, options.pageNodeName, breakOptions)) {
                changed = true
                return
              }
            } catch (mergeError) {
              console.error('[pagination] merge failed', mergeError)
            }
          }

          // 表格行回流：整块 merge 不适用（下页续表整体放不下）时，把续表并回
          // 上页末表再按行重切，行级向上流动填满页面（WPS 表格分页语义）
          const tableFlow = layoutDamped ? null : findTableFlowCandidate(pages, breakOptions)
          if (tableFlow) {
            try {
              if (applyTableFlow(currentView, tableFlow, options.pageNodeName, breakOptions)) {
                changed = true
                return
              }
            } catch (flowError) {
              console.error('[pagination] table flow failed', flowError)
            }
          }

          // 列表条目回流：整块 merge 不适用（下页列表整体放不下）时，把放得下
          // 的条目逐条搬回上页（与表格行回流同构的 WPS 分页语义；修复"删空行
          // 腾出空间但列表整体滞留下页留白"）
          const listFlow = layoutDamped ? null : findListFlowCandidate(pages, breakOptions)
          if (listFlow) {
            try {
              if (applyListFlow(currentView, listFlow, options.pageNodeName, breakOptions)) {
                changed = true
                return
              }
            } catch (listFlowError) {
              console.error('[pagination] list flow failed', listFlowError)
            }
          }

          emitStats(currentView, pages)
        } finally {
          layingOut = false
          if (changed) schedule()
        }
      }

      // ── 滚动锚定运行时 ──────────────────────────────────────────
      let pinFrame: number | null = null
      let anchorContainer: HTMLElement | null = null
      let anchorQuietFrames = 0

      function releaseScrollAnchor() {
        scrollAnchor = null
        suppressAutoScrollOnce = false
        if (pinFrame !== null) {
          window.cancelAnimationFrame(pinFrame)
          pinFrame = null
        }
        unbindAnchorListeners()
      }

      // 用户滚动意图（滚轮/触摸/按下）：立即解除锚定，把视口控制权还给用户
      function onUserScrollIntent() {
        releaseScrollAnchor()
      }

      function unbindAnchorListeners() {
        if (!anchorContainer) return
        anchorContainer.removeEventListener('wheel', onUserScrollIntent, true)
        anchorContainer.removeEventListener('touchmove', onUserScrollIntent, true)
        anchorContainer.removeEventListener('mousedown', onUserScrollIntent, true)
        anchorContainer = null
      }

      function scheduleAnchorPin() {
        if (disposed || pinFrame !== null || !scrollAnchor) return
        pinFrame = window.requestAnimationFrame(() => {
          pinFrame = null
          if (disposed || !scrollAnchor) return
          runAnchorPinFrame()
          if (scrollAnchor) scheduleAnchorPin()
        })
      }

      function runAnchorPinFrame() {
        const anchor = scrollAnchor
        if (!anchor) return
        if (performance.now() - anchor.bornAt > ANCHOR_TIMEOUT_MS) {
          releaseScrollAnchor()
          return
        }
        const container = findScrollContainer(view.dom)
        if (!container) {
          releaseScrollAnchor()
          return
        }
        if (container !== anchorContainer) {
          unbindAnchorListeners()
          anchorContainer = container
          container.addEventListener('wheel', onUserScrollIntent, { capture: true, passive: true })
          container.addEventListener('touchmove', onUserScrollIntent, { capture: true, passive: true })
          container.addEventListener('mousedown', onUserScrollIntent, true)
        }
        let y: number
        try {
          y = view.coordsAtPos(anchor.pos).top
        } catch {
          // 页面 DOM 重建间隙锚点暂不可测：留待下一帧
          return
        }
        const drift = y - anchor.y
        if (Math.abs(drift) >= 1) {
          // 根级 zoom / transform 缩放下 client 坐标与 scrollTop 单位不一致，按
          // 容器渲染缩放比换算，保证校正量不多不少。
          const scale = container.getBoundingClientRect().height / container.offsetHeight
          container.scrollTop += drift / (Number.isFinite(scale) && scale > 0 ? scale : 1)
          anchorQuietFrames = 0
        } else {
          anchorQuietFrames += 1
          // 连续静止帧：级联已收敛（或锚点本就无漂移），释放锚定
          if (anchorQuietFrames >= ANCHOR_QUIET_FRAMES) releaseScrollAnchor()
        }
      }

      function captureScrollAnchor(currentView: EditorView, previousState: EditorState) {
        if (!isEnabled() || !currentView.editable) return
        if (batchWasLayout) return
        if (batchSizeDelta < BULK_INSERT_MIN) return
        const pos = previousState.selection.from
        let y: number
        try {
          // updatePluginViews 在 DOM 同步后、PM 自动滚动前执行：此刻测得的
          // 编辑起点 Y 即粘贴前的原位（其上方内容尚未被任何重排移动）。
          y = currentView.coordsAtPos(pos).top
        } catch {
          return
        }
        if (!Number.isFinite(y)) return
        const bornAt = performance.now()
        if (scrollAnchor) {
          // 级联未结束时又一批插入：保留首锚点（视口稳定优先），仅续期
          scrollAnchor = { ...scrollAnchor, bornAt }
        } else {
          scrollAnchor = { pos, y, bornAt }
        }
        anchorQuietFrames = 0
        // 取消本事务 PM 的 scrollToSelection（见 props.handleScrollToSelection）
        suppressAutoScrollOnce = true
        scheduleAnchorPin()
      }

      // Initial content may already be present before the plugin view exists.
      schedule()

      return {
        update(currentView, previousState) {
          if (!currentView.state.doc.eq(previousState.doc)) {
            captureScrollAnchor(currentView, previousState)
            schedule()
          } else if (currentView.state.selection !== previousState.selection) {
            // 纯选区更新 = 用户点击/键盘移动光标：主动接管视口，解除锚定
            if (scrollAnchor) releaseScrollAnchor()
            emitStats(currentView, collectPages(currentView, options.pageNodeName))
          }
        },
        destroy() {
          disposed = true
          releaseScrollAnchor()
          resizeObserver?.disconnect()
          raf.dispose()
        },
      }

      function emitStats(currentView: EditorView, pages: PageRef[]) {
        options.onStats?.(measureStats(currentView, pages))
      }
    },
  })
}

function collectPages(view: EditorView, pageNodeName: string): PageRef[] {
  const pages: PageRef[] = []
  view.state.doc.forEach((node, pos) => {
    if (node.type.name !== pageNodeName) return
    const dom = view.nodeDOM(pos)
    if (dom instanceof HTMLElement) pages.push({ index: pages.length, pos, node, dom })
  })
  return pages
}

/** 编辑器 DOM 向上找滚动容器（overflow-y 为 auto/scroll 的最近祖先；都没有
 *  时回落页面滚动元素）。滚动锚定的所有 scrollTop 读写都作用于它。 */
function findScrollContainer(el: HTMLElement): HTMLElement | null {
  if (typeof document === 'undefined') return null
  let node: HTMLElement | null = el.parentElement
  while (node) {
    if (node instanceof HTMLElement) {
      const { overflowY } = getComputedStyle(node)
      if (overflowY === 'auto' || overflowY === 'scroll') return node
    }
    node = node.parentElement
  }
  return document.scrollingElement instanceof HTMLElement ? document.scrollingElement : null
}

function getPageContentBottom(dom: HTMLElement) {
  const rect = dom.getBoundingClientRect()
  const style = getComputedStyle(dom)
  return rect.bottom - parseFloat(style.borderBottomWidth || '0') - parseFloat(style.paddingBottom || '0')
}

function getPageContentTop(dom: HTMLElement) {
  const rect = dom.getBoundingClientRect()
  const style = getComputedStyle(dom)
  return rect.top + parseFloat(style.borderTopWidth || '0') + parseFloat(style.paddingTop || '0')
}

/** 块元素包含上下 margin 的完整占位高度（getBoundingClientRect 不含 margin）。 */
function getMarginBoxHeight(el: HTMLElement) {
  const rect = el.getBoundingClientRect()
  const style = getComputedStyle(el)
  return rect.height + parseFloat(style.marginTop || '0') + parseFloat(style.marginBottom || '0')
}

/** 块元素包含下 margin 的底部位置。 */
function getMarginBoxBottom(el: HTMLElement) {
  const rect = el.getBoundingClientRect()
  const style = getComputedStyle(el)
  return rect.bottom + parseFloat(style.marginBottom || '0')
}

/** 块元素包含左 margin 的左缘位置（竖排溢出判定用）。 */
function getMarginBoxLeft(el: HTMLElement) {
  const rect = el.getBoundingClientRect()
  const style = getComputedStyle(el)
  return rect.left - parseFloat(style.marginLeft || '0')
}

/** 块元素包含右 margin 的右缘位置（分栏溢出判定用）。 */
function getMarginBoxRight(el: HTMLElement) {
  const rect = el.getBoundingClientRect()
  const style = getComputedStyle(el)
  return rect.right + parseFloat(style.marginRight || '0')
}

/**
 * 节版面度量与溢出判定：
 * - 横排单栏（默认）：内容底界，rect.bottom 超界即溢出；
 * - 多栏（column-count>1）：内容按栏向右排布，溢出产生新栏——rect 左缘
 *   超出版心右界即溢出（底界检查保留兜底）；
 * - 竖排（writing-mode vertical-*）：行自右向左推进，rect 左缘小于版心
 *   左界即溢出。
 * 页面尺寸/边距/分栏由组件层按节（data-gov-section-id）注入 CSS，引擎
 * 通过 computedStyle 读取实际生效值，天然适配每节不同版面。
 */
interface PageFlowMetrics {
  contentTop: number
  contentBottom: number
  contentLeft: number
  contentRight: number
  columns: number
  vertical: boolean
  isOverflowing(rect: DOMRect): boolean
  isMarginBoxOverflowing(el: HTMLElement): boolean
}

function getFlowMetrics(dom: HTMLElement): PageFlowMetrics {
  const rect = dom.getBoundingClientRect()
  const style = getComputedStyle(dom)
  const contentTop = rect.top + parseFloat(style.borderTopWidth || '0') + parseFloat(style.paddingTop || '0')
  const contentBottom = rect.bottom - parseFloat(style.borderBottomWidth || '0') - parseFloat(style.paddingBottom || '0')
  const contentLeft = rect.left + parseFloat(style.borderLeftWidth || '0') + parseFloat(style.paddingLeft || '0')
  const contentRight = rect.right - parseFloat(style.borderRightWidth || '0') - parseFloat(style.paddingRight || '0')
  const columns = Math.max(1, parseInt(style.columnCount || '1', 10) || 1)
  const vertical = style.writingMode.startsWith('vertical')
  return {
    contentTop,
    contentBottom,
    contentLeft,
    contentRight,
    columns,
    vertical,
    isOverflowing(rect: DOMRect) {
      if (vertical) return rect.left < contentLeft - EPSILON
      if (columns > 1) return rect.left > contentRight + EPSILON || rect.bottom > contentBottom + EPSILON
      return rect.bottom > contentBottom + EPSILON
    },
    isMarginBoxOverflowing(el: HTMLElement) {
      if (vertical) return getMarginBoxLeft(el) < contentLeft - EPSILON
      if (columns > 1) return getMarginBoxRight(el) > contentRight + EPSILON
      return getMarginBoxBottom(el) > contentBottom + EPSILON
    },
  }
}

function isPageBreakNode(node: PMNode | null | undefined, pageBreakNodeName: string) {
  return !!node && node.type.name === pageBreakNodeName
}

function isSectionBreakNode(node: PMNode | null | undefined, sectionBreakNodeName: string) {
  return !!node && node.type.name === sectionBreakNodeName
}

function nodeSectionId(node: PMNode | null | undefined, fallback: string, options: BreakNodeOptions) {
  if (!node) return fallback
  if (isSectionBreakNode(node, options.sectionBreakNodeName)) return String(node.attrs.sectionId || fallback)
  if (isPageBreakNode(node, options.pageBreakNodeName) && node.attrs.kind === 'page-section') return String(node.attrs.sectionId || fallback)
  return fallback
}

/** Section active on a page. A next-page break at the very end affects the next page, not this one. */
function sectionIdForPageNodes(nodes: PMNode[], fallback: string, options: BreakNodeOptions) {
  let sectionId = fallback
  nodes.forEach((node, index) => {
    if (isSectionBreakNode(node, options.sectionBreakNodeName)) {
      sectionId = nodeSectionId(node, sectionId, options)
      return
    }
    if (isPageBreakNode(node, options.pageBreakNodeName) && node.attrs.kind === 'page-section' && index < nodes.length - 1) {
      sectionId = nodeSectionId(node, sectionId, options)
    }
  })
  return sectionId
}

function sectionIdForFlowNodes(nodes: PMNode[], fallback: string, options: BreakNodeOptions) {
  let sectionId = fallback
  nodes.forEach(node => {
    sectionId = nodeSectionId(node, sectionId, options)
  })
  return sectionId
}

function pageAttrsWithSection(attrs: Record<string, unknown>, sectionId: string) {
  return { ...attrs, sectionId }
}

function findFirstForcedBreak(pages: PageRef[], pageBreakNodeName: string): LayoutBoundary | null {
  for (const page of pages) {
    let offset = 0
    const nodes = fragmentNodes(page.node.content)
    for (const node of nodes) {
      if (isPageBreakNode(node, pageBreakNodeName)) {
        const nodeEnd = offset + node.nodeSize
        // The marker is intentionally retained at the bottom of the current page;
        // only content after it must move to the next page.
        if (nodeEnd < page.node.content.size) return { page, cutPos: page.pos + 1 + nodeEnd }
      }
      offset += node.nodeSize
    }
  }
  return null
}

function normalizePageSectionAttrs(view: EditorView, pages: PageRef[], pageNodeName: string, options: BreakNodeOptions) {
  const tr = view.state.tr
  let changed = false
  // 逐页「延续推导」：每页的节 = 上一页延续下来的节 + 页内 break 的生效结果。
  // 不能用页面自身旧属性做比较基准——删除分节符后旧值会自我续命，
  // 后续页面永远回不到前面的节（页码/页眉不随删除回落）。
  let running = options.defaultSectionId
  for (const page of pages) {
    if (page.node.type.name !== pageNodeName) continue
    const nodes = fragmentNodes(page.node.content)
    let expected = running
    nodes.forEach((node, index) => {
      if (isSectionBreakNode(node, options.sectionBreakNodeName)) {
        expected = nodeSectionId(node, expected, options)
        return
      }
      // 页尾的“下一页分节符”只影响下一页，不改本页
      if (isPageBreakNode(node, options.pageBreakNodeName) && node.attrs.kind === 'page-section' && index < nodes.length - 1) {
        expected = nodeSectionId(node, expected, options)
      }
    })
    if (String(page.node.attrs.sectionId || '') !== expected) {
      tr.setNodeMarkup(page.pos, page.node.type, pageAttrsWithSection(page.node.attrs as Record<string, unknown>, expected), page.node.marks)
      changed = true
    }
    running = expected
    const last = nodes[nodes.length - 1]
    if (isPageBreakNode(last, options.pageBreakNodeName) && last.attrs.kind === 'page-section') {
      running = nodeSectionId(last, running, options)
    }
  }
  if (!changed) return false
  tr.setMeta('pagination', true).setMeta('addToHistory', false)
  view.dispatch(tr)
  return true
}

/** 跨页续段编号规整：上游编辑（回车/删除）改变条目数后，带 listContinuation
 *  标记的续段片段 start 会失准（出现相邻同号片段）——按前页末列表的
 *  start+条目数逐页重算。用户自建的重启列表（无标记）不受影响。 */
function normalizeListContinuationStarts(view: EditorView, pages: PageRef[]): boolean {
  const tr = view.state.tr
  let changed = false
  let prevIsOl = false
  let prevStart = 1
  let prevCount = 0
  for (const page of pages) {
    const first = page.node.firstChild
    const firstIsOl = !!first && first.type.name === 'orderedList'
    const firstStart = firstIsOl ? Number(first!.attrs.start) || 1 : 0
    if (prevIsOl && firstIsOl && first!.attrs.listContinuation === true && firstStart !== prevStart + prevCount) {
      tr.setNodeMarkup(page.pos + 1, null, { ...first!.attrs, start: prevStart + prevCount }, first!.marks)
      changed = true
    }
    const last = page.node.lastChild
    if (last && last.type.name === 'orderedList') {
      prevIsOl = true
      // 本页首尾同为列表（整页单列表）且首节点刚重算过：末列表取重算值链到下页
      prevStart = first === last && firstIsOl && first!.attrs.listContinuation === true ? firstStart : Number(last.attrs.start) || 1
      prevCount = last.childCount
    } else {
      prevIsOl = false
      prevStart = 1
      prevCount = 0
    }
  }
  if (!changed) return false
  tr.setMeta('pagination', true).setMeta('addToHistory', false)
  view.dispatch(tr)
  return true
}

function findFirstOverflow(view: EditorView, pages: PageRef[]): LayoutBoundary | null {
  for (const page of pages) {
    const flow = getFlowMetrics(page.dom)
    const walker = document.createTreeWalker(page.dom, NodeFilter.SHOW_TEXT)
    let textNode: Text | null = walker.nextNode() as Text | null

    while (textNode) {
      if (textNode.nodeValue?.length) {
        const range = document.createRange()
        range.selectNodeContents(textNode)
        const rects = Array.from(range.getClientRects())
        range.detach()

        if (rects.some(rect => flow.isOverflowing(rect))) {
          const child = getDirectPageChild(page.dom, textNode)
          const childIndex = child ? Array.from(page.dom.children).indexOf(child) : -1
          const childNode = childIndex >= 0 ? page.node.maybeChild(childIndex) : null
          const childStart = childIndex >= 0 ? page.pos + 1 + childOffset(page.node, childIndex) : page.pos + 1

          // Plain paragraphs and list-item paragraphs are split at a measured
          // text position. Tables, images, and other custom blocks remain
          // atomic in this first kernel version and move as a whole.
          if (childNode?.type.name === 'bulletList' || childNode?.type.name === 'orderedList') {
            const paragraphDom = textNode.parentElement?.closest('p')
            if (paragraphDom) {
              // 切点取 li 起点（p 的上一层 before）：此前用 posAtDOM(p,0)-1 落在
              // li 内部、p 之前——列表项整条放不下时会把「空壳 li」（有号无字）
              // 留在上页，续页列表 start 也随之差一。
              const $p = view.state.doc.resolve(view.posAtDOM(paragraphDom, 0))
              const liStart = $p.depth >= 2 ? $p.before($p.depth - 1) : $p.before($p.depth)
              const paragraphStart = Math.max(page.pos + 1, liStart)
              const paragraphCut = findParagraphCutPos(view, paragraphDom, page, paragraphStart, flow)
              if (paragraphCut != null) return { page, cutPos: paragraphCut }
            }
          }
          if (childNode && childNode.type.name !== 'paragraph') {
            // 原子块（图片/表格）处理：普通块整块移页；超高块（大表格）按行跨页；
            // 位于页面首/末块时同样允许移动（否则被 overflow:hidden 裁剪成"撕裂"状）。
            const atomicCut = atomicOverflowCut(page, child as HTMLElement, childNode, childStart, flow)
            if (atomicCut != null) return { page, cutPos: atomicCut }
            textNode = walker.nextNode() as Text | null
            continue
          }

          const cutOffset = findFirstOverflowOffset(textNode, flow)
          const cutPos = cutOffset === 0 ? childStart : view.posAtDOM(textNode, cutOffset)
          if (cutPos > page.pos + 1 && cutPos < page.pos + page.node.nodeSize - 1) {
            return { page, cutPos }
          }
        }
      }
      textNode = walker.nextNode() as Text | null
    }

    // Images and tables do not necessarily contain text. Move their owning
    // block as a unit rather than allowing the page to clip the object.
    const children = Array.from(page.dom.children)
    for (const child of children) {
      // 用 margin-box 按版面轴向判断溢出：figure 有默认 margin（1em 40px），
      // 只量 rect 会低估真实占位，导致 merge 判断"放得下"而吸回，
      // 实际渲染又溢出 → overflow 再推下去 → 循环闪现。多栏/竖排换轴。
      if (!flow.isMarginBoxOverflowing(child as HTMLElement)) continue
      const childIndex = Array.from(page.dom.children).indexOf(child)
      const childNode = childIndex >= 0 ? page.node.maybeChild(childIndex) : null
      if (childNode?.type.name === 'paragraph') {
        const childStart = childIndex >= 0 ? page.pos + 1 + childOffset(page.node, childIndex) : page.pos + 1
        const paragraphCut = findParagraphCutPos(view, child as HTMLElement, page, childStart, flow)
        if (paragraphCut != null) return { page, cutPos: paragraphCut }
        if (childStart > page.pos + 1 && childStart < page.pos + page.node.nodeSize - 1) {
          return { page, cutPos: childStart }
        }
      }
      const childStart = childIndex >= 0 ? page.pos + 1 + childOffset(page.node, childIndex) : page.pos + 1
      // 列表：Enter 产生的空条目/纯 margin 溢出没有文本 rect 可依（文本扫描
      // 漏检），整列表会被当原子块移页——改为切在首个溢出条目起点
      if (childNode?.type.name === 'bulletList' || childNode?.type.name === 'orderedList') {
        const listCut = findListLiCut(childNode, child as HTMLElement, childStart, flow, page)
        if (listCut != null) return { page, cutPos: listCut }
        continue
      }
      if (childNode && childNode.type.name !== 'paragraph') {
        const atomicCut = atomicOverflowCut(page, child as HTMLElement, childNode, childStart, flow)
        if (atomicCut != null) return { page, cutPos: atomicCut }
        continue
      }
      const cutPos = childStart
      // 原子块（图片/表格）整块移页：边界条件允许块位于页面首/末位置
      if (cutPos >= page.pos + 1 && cutPos <= page.pos + page.node.nodeSize - 1) return { page, cutPos }
    }
  }
  return null
}

/**
 * 计算原子块（图片/表格等非段落块）在页面溢出时的切分位置：
 * - 普通原子块（高度 ≤ 整页内容区）：整块移页，切点在块起点。
 * - 超高表格（高度 > 整页内容区）：按行跨页，切在第一个溢出行起点，
 *   使表格前后两段各占一页（Fragment.cut 对嵌套 table 有位置域偏差，
 *   拆分由 applyOverflow 特判处理）。
 * - 其他超高块（超高图片/表格首行即溢出）：无处安放，切在块之后，
 *   块留在本页被裁剪，后续内容移下一页，避免整块移页死循环（频闪）。
 * 返回 null 表示无有效切分位置（块是页面最后一个块且无处可切）。
 */
function atomicOverflowCut(page: PageRef, childDom: HTMLElement, childNode: PMNode, childStart: number, flow: PageFlowMetrics): number | null {
  const pageEnd = page.pos + page.node.nodeSize - 1
  const childEnd = childStart + childNode.nodeSize
  const blockHeight = getMarginBoxHeight(childDom)
  const pageContentHeight = flow.contentBottom - flow.contentTop

  // 多栏/竖排节：原子块整块移页（行级/底界切分逻辑按横排单栏设计，
  // 栏内行高与竖排轴向不同，v1 不做栏内/竖排切分）
  if (flow.columns > 1 || flow.vertical) {
    if (childStart >= page.pos + 1 && childStart <= pageEnd) return childStart
    if (childEnd < pageEnd) return childEnd
    return null
  }

  const bottom = flow.contentBottom

  // 表格按行跨页（WPS 语义）：只要本页还放得下 ≥2 行（表头+至少一行内容，
  // 防表头孤行）就切在首个溢出行。此前仅“高于整页”才按行切，其余整块移页
  // 会与行回流互相拉扯（flow 搬上来→overflow 整块推回去）造成每帧活锁。
  if (childNode.type.name === 'table') {
    const trs = Array.from(childDom.querySelectorAll('tr'))
    const overflowIndex = trs.findIndex(tr => tr.getBoundingClientRect().bottom > bottom + EPSILON)
    if (overflowIndex >= 2) {
      // 行起点 = 块内容起点（childStart + 1）+ 前 overflowIndex 行 nodeSize 之和。
      // 注意不能从 childStart 直接累加：块内容从块 pos + 1 开始，差 1 会把切点
      // 落进最后一行内部，导致该行被"截断"出空行（表格行重复/错位）。
      let cutPos = childStart + 1
      let rowIndex = 0
      childNode.forEach(row => {
        if (rowIndex < overflowIndex) cutPos += row.nodeSize
        rowIndex += 1
      })
      if (cutPos > childStart && cutPos < pageEnd) return cutPos
    }
    // 首行/次行即溢出：整块移页（块起点切，允许页面首/末块）；上页留白由
    // merge / 行回流在放得下时再回收。
    if (childStart >= page.pos + 1 && childStart <= pageEnd) return childStart
    if (childEnd < pageEnd) return childEnd
    return null
  }

  // 其他超高块：切在块后（块留在本页被裁剪）
  if (blockHeight > pageContentHeight + EPSILON) {
    if (childEnd < pageEnd) return childEnd
    return null
  }

  // 普通原子块：整块移页（允许页面首/末块）
  if (childStart >= page.pos + 1 && childStart <= pageEnd) return childStart
  return null
}

/**
 * 列表的条目级切分：切在首个 margin-box 超界的 li 起点（该 li 及其后内容
 * 移到下一页）。用于回车产生的空条目/纯 margin 溢出等没有文本 rect 可依的
 * 场景——此前落到原子块路径会把整列表移页。首条目即溢出（应走文本级切分）
 * 或无溢出条目时返回 null，交回调用方原逻辑。
 */
function findListLiCut(listNode: PMNode, listDom: HTMLElement, childStart: number, flow: PageFlowMetrics, page: PageRef): number | null {
  const lis = Array.from(listDom.querySelectorAll(':scope > li'))
  const pageEnd = page.pos + page.node.nodeSize - 1
  let cutIndex = -1
  for (let i = 0; i < lis.length; i += 1) {
    if (getMarginBoxBottom(lis[i] as HTMLElement) > flow.contentBottom + EPSILON) {
      cutIndex = i
      break
    }
  }
  if (cutIndex <= 0) return null
  let cutPos = childStart + 1
  let index = 0
  listNode.forEach(child => {
    if (index < cutIndex) cutPos += child.nodeSize
    index += 1
  })
  if (cutPos <= childStart + 1 || cutPos >= pageEnd) return null
  return cutPos
}

function getDirectPageChild(pageDom: HTMLElement, node: Node): HTMLElement | null {
  let element = node.parentElement
  while (element && element.parentElement !== pageDom) element = element.parentElement
  return element
}

function previousCharacterPos(doc: PMNode, contentStart: number, contentEnd: number) {
  const text = doc.textBetween(contentStart, contentEnd, '', '')
  if (!text) return contentEnd
  const lastUnit = text.charCodeAt(text.length - 1)
  const charSize = lastUnit >= 0xdc00 && lastUnit <= 0xdfff ? 2 : 1
  return Math.max(contentStart, contentEnd - charSize)
}

function childOffset(node: PMNode, index: number) {
  let offset = 0
  for (let childIndex = 0; childIndex < index; childIndex += 1) offset += node.child(childIndex).nodeSize
  return offset
}

function findFirstOverflowOffset(node: Text, flow: PageFlowMetrics) {
  const length = node.nodeValue?.length || 1
  const fullRange = document.createRange()
  fullRange.selectNodeContents(node)
  const fullRects = Array.from(fullRange.getClientRects())
  fullRange.detach()

  const overflowIndex = fullRects.findIndex(rect => flow.isOverflowing(rect))
  if (overflowIndex < 0) return length
  const target = fullRects[overflowIndex]
  // 多栏：同一 top 会出现在相邻栏（行跨栏续排），按左缘定位溢出栏首行；
  // 竖排同理（每"行"是独立竖列，按左缘分组）。横排保持按 top 分组。
  if (flow.columns > 1 || flow.vertical) return findLineStartOffsetByLeft(node, target.left)
  return findLineStartOffset(node, target.top)
}

function findLineStartOffset(node: Text, targetTop: number) {
  return findLineStartOffsetBy(node, rect => rect.top, targetTop)
}

function findLineStartOffsetByLeft(node: Text, targetLeft: number) {
  return findLineStartOffsetBy(node, rect => rect.left, targetLeft)
}

function findLineStartOffsetBy(node: Text, axis: (rect: DOMRect) => number, target: number) {
  const length = node.nodeValue?.length || 1
  let low = 1
  let high = length

  // Find the first offset that includes the overflowing line, then cut one
  // character earlier so the overflowing line moves to the next page instead
  // of creating an empty continuation paragraph at the end of the paragraph.
  while (low < high) {
    const mid = Math.floor((low + high) / 2)
    const range = document.createRange()
    range.setStart(node, 0)
    range.setEnd(node, mid)
    const rects = Array.from(range.getClientRects())
    range.detach()

    const includesTargetLine = rects.some(rect => Math.abs(axis(rect) - target) <= EPSILON)
    if (includesTargetLine) high = mid
    else low = mid + 1
  }

  return Math.max(0, low - 1)
}

function findParagraphCutPos(view: EditorView, dom: HTMLElement, page: PageRef, childStart: number, flow: PageFlowMetrics): number | null {
  const textNodes: Text[] = []
  const walker = document.createTreeWalker(dom, NodeFilter.SHOW_TEXT)
  let node: Text | null = walker.nextNode() as Text | null
  while (node) {
    if (node.nodeValue?.length) textNodes.push(node)
    node = walker.nextNode() as Text | null
  }
  if (!textNodes.length) return null

  for (const textNode of textNodes) {
    const range = document.createRange()
    range.selectNodeContents(textNode)
    const rects = Array.from(range.getClientRects())
    range.detach()
    if (!rects.some(rect => flow.isOverflowing(rect))) continue

    const offset = findFirstOverflowOffset(textNode, flow)
    const cutPos = offset === 0 ? childStart : view.posAtDOM(textNode, offset)
    const pageStart = page.pos + 1
    const pageEnd = page.pos + page.node.nodeSize - 1
    if (cutPos > pageStart && cutPos < pageEnd) return cutPos
  }

  // The paragraph box can stick out by a fraction of a line even when every
  // glyph rect is inside the page. In that case move the final rendered line
  // rather than moving the whole block and leaving an empty page behind.
  let lastNode: Text | null = null
  let lastTop = Number.NEGATIVE_INFINITY
  for (const textNode of textNodes) {
    const range = document.createRange()
    range.selectNodeContents(textNode)
    for (const rect of Array.from(range.getClientRects())) {
      if (rect.top > lastTop) {
        lastTop = rect.top
        lastNode = textNode
      }
    }
    range.detach()
  }
  if (!lastNode) return null

  const offset = findLineStartOffset(lastNode, lastTop)
  const cutPos = offset === 0 ? childStart : view.posAtDOM(lastNode, offset)
  const pageStart = page.pos + 1
  const pageEnd = page.pos + page.node.nodeSize - 1
  return cutPos > pageStart && cutPos < pageEnd ? cutPos : null
}

/** 多栏/竖排节：回流（merge/表格行流动）按横排单栏容量设计，v1 直接跳过，
 *  仅前向溢出推进——避免"放得下"误判与溢出检测互相拉扯产生振荡。 */
function isFlowExoticSection(dom: HTMLElement) {
  const style = getComputedStyle(dom)
  const columns = Math.max(1, parseInt(style.columnCount || '1', 10) || 1)
  return columns > 1 || style.writingMode.startsWith('vertical')
}

function findFirstMergeCandidate(pages: PageRef[], breakOptions: BreakNodeOptions) {
  for (let index = 0; index < pages.length - 1; index += 1) {
    const current = pages[index]
    const next = pages[index + 1]
    const nextFirst = next.dom.firstElementChild
    // The forced-break pass has already split a page-break followed by
    // content. A marker-only page is therefore safe to merge back when the
    // previous page gains room, just like any other atomic block.
    if (!nextFirst) continue
    // break 判断走文档模型（firstChild 是 PMNode）；nextFirst 是 DOM 元素，
    // 没有 .type，传进 isPageBreakNode 会抛 TypeError
    if (isPageBreakNode(next.node.firstChild, breakOptions.pageBreakNodeName) || isSectionBreakNode(next.node.firstChild, breakOptions.sectionBreakNodeName)) continue
    // 上一页以手动分页/分节符结尾：其后内容必须留在下一页。吸回会立刻
    // 被 forced-break 再拆开，页数在 3↔2 间抖动（连续分页符场景闪现）。
    // 追随 break 的占位空段同样保留（文档不能以不可编辑的 break 结尾）。
    if (isPageBreakNode(current.node.lastChild, breakOptions.pageBreakNodeName) || isSectionBreakNode(current.node.lastChild, breakOptions.sectionBreakNodeName)) continue
    // 多栏/竖排节不参与回流（见 isFlowExoticSection）
    if (isFlowExoticSection(current.dom) || isFlowExoticSection(next.dom)) continue
    const nextFirstTag = nextFirst.tagName.toLowerCase()
    // 图片必须在上一页具有足够的完整 margin-box 空间时才允许回流。
    // 加载未完成时高度不可信，继续留在下一页；加载完成后也要求留出 EPSILON
    // 安全余量，避免刚好贴边时因子像素取整在 overflow/merge 间反复移动。
    if (nextFirstTag === 'figure') {
      const img = nextFirst.querySelector('img')
      if (img && !img.complete) continue
    }
    const currentBottom = getPageContentBottom(current.dom)
    const currentChildren = Array.from(current.dom.children)
    const last = currentChildren[currentChildren.length - 1]
    // 上一页最后一块的占位底部（含下 margin），保证 free 反映真实可用空间
    const lastBottom = last ? getMarginBoxBottom(last as HTMLElement) : getPageContentTop(current.dom)
    const free = currentBottom - lastBottom
    // 下一页首块的占位高度（含上下 margin）：figure 默认 margin 1em 会让
    // rect.height 低估真实占位，merge 误判"放得下"吸回后实际溢出，overflow
    // 又推下去 → 循环闪现。两侧统一用 margin-box 口径后数学上互斥，收敛。
    const nextHeight = getMarginBoxHeight(nextFirst as HTMLElement)
    // Blank paragraphs are explicit layout intent — a trailing empty line is
    // how users push content onto the next page. But "intent" only holds while
    // the previous page is actually full: when the user deletes the previous
    // page's trailing blank line, the next page's blank line gains room and
    // must re-flow back (so the next page's content moves up). The height
    // check alone decides — a full previous page (free < line height) keeps
    // the blank line where it is; a page with room lets it flow back.
    // Note: a paragraph that only contains a <br> is blank; one holding an
    // image must still be eligible for re-flow.
    if (nextFirst.tagName.toLowerCase() === 'p' && isBlankParagraph(nextFirst)) {
      const rest = Array.from(next.dom.children).slice(1)
      const hasContent = rest.some(child => !(child.tagName.toLowerCase() === 'p' && isBlankParagraph(child)))
      // 空行放不下且页2 还有内容 → 空行是分页意图，留在页2（否则「回车后缩回」）。
      // 空行放得下（如删除页尾空行后页1 空出空间）→ 照常回流。
      // 整页只剩空行（跨页删除残留的空页）→ 不跳过，由高度判断回收。
      if (hasContent && nextHeight > free - EPSILON) continue
    }

    if (nextHeight <= free - EPSILON) return { current, next }
  }
  return null
}

/** 表格行回流候选：下一页以表格开头、上一页还有可观剩余空间，且整表放不下
 *  （整块 merge 不适用），但至少能容纳表头+首行（append 型）或首个内容行
 *  （rejoin 型，上页末表与下页续表相接）。这是 WPS 的表格分页语义——行逐行
 *  向上流动填满页面，而不是整表 all-or-nothing 留大空白。 */
function findTableFlowCandidate(pages: PageRef[], breakOptions: BreakNodeOptions): { current: PageRef; next: PageRef; kind: 'rejoin' | 'append' } | null {
  for (let index = 0; index < pages.length - 1; index += 1) {
    const current = pages[index]
    const next = pages[index + 1]
    const head = current.node.lastChild
    const tail = next.node.firstChild
    if (!tail || tail.type.name !== 'table') continue
    if (isPageBreakNode(tail, breakOptions.pageBreakNodeName) || isSectionBreakNode(tail, breakOptions.sectionBreakNodeName)) continue
    if (head && (isPageBreakNode(head, breakOptions.pageBreakNodeName) || isSectionBreakNode(head, breakOptions.sectionBreakNodeName))) continue
    // 多栏/竖排节不参与表格行回流（同 isFlowExoticSection 注记）
    if (isFlowExoticSection(current.dom) || isFlowExoticSection(next.dom)) continue
    const currentBottom = getPageContentBottom(current.dom)
    const currentChildren = Array.from(current.dom.children)
    const last = currentChildren[currentChildren.length - 1]
    const lastBottom = last ? getMarginBoxBottom(last as HTMLElement) : getPageContentTop(current.dom)
    const free = currentBottom - lastBottom
    if (free <= EPSILON) continue
    const nextFirstEl = next.dom.firstElementChild
    if (!nextFirstEl) continue
    const tableEl = nextFirstEl instanceof HTMLTableElement ? nextFirstEl : nextFirstEl.querySelector('table')
    if (!tableEl) continue
    const trs = Array.from(tableEl.querySelectorAll('tr')) as HTMLTableRowElement[]
    if (trs.length < 2) continue
    const isRejoin = !!head && head.type.name === 'table' && tail.attrs.paginationContinuation === true
    if (isRejoin) {
      // 上页末表与续表相接：并回后重切，只需首个内容行（跳过克隆表头）放得下
      const firstContentTr = trs.find(tr => tr.getAttribute('data-pagination-header-clone') !== 'true')
      if (firstContentTr && getMarginBoxHeight(firstContentTr) <= free - EPSILON) return { current, next, kind: 'rejoin' }
    } else {
      // 段落页接表格：整表搬上来再重切，需表头行+首个内容行连同样的上下
      // margin 都放得下——漏算 margin 会在像素临界处成环（搬上来→放不下
      // 又整块推回去），表现为概率性疯狂闪现且表格无法选中删除。
      const wrapStyle = getComputedStyle(nextFirstEl as HTMLElement)
      const wrapMargin = parseFloat(wrapStyle.marginTop || '0') + parseFloat(wrapStyle.marginBottom || '0')
      if (getMarginBoxHeight(trs[0]) + getMarginBoxHeight(trs[1] ?? trs[0]) + wrapMargin <= free - EPSILON) return { current, next, kind: 'append' }
    }
  }
  return null
}

/** 表格行回流：把下一页首表搬上上一页（续表则先 rejoinSplitTable 并回上页末表），
 *  随后由 overflow 通道按行在正确位置重切——复用 rowspan 占位、表头克隆、
 *  baseRow 的全部既有机制。行级流动让上一页被填满而不是留大空白。 */
/** 列表整并回流候选（Word 语义：列表是正文的一种，回来也走与下去相同的
 *  条目级切分）。下一页以列表开头、上一页放得下至少一个条目但放不下整列表
 *  时触发：把整列表并回上一页（同型续段并入上页末列表 = rejoin；否则独立
 *  列表壳追加 = append），随后 overflow 通道按条目在正确位置重切——与"下去"
 *  用的是同一套 findListLiCut/fixListContinuationStart 机制，量尺唯一，绝不
 *  出现"量出来放得下、排出来放不下"的往返抖动。整列表放得下的场景由通用
 *  findFirstMergeCandidate 先行处理，不会走到这里。 */
function findListFlowCandidate(pages: PageRef[], breakOptions: BreakNodeOptions): { current: PageRef; next: PageRef; kind: 'rejoin' | 'append'; itemCount: number } | null {
  for (let index = 0; index < pages.length - 1; index += 1) {
    const current = pages[index]
    const next = pages[index + 1]
    const tail = next.node.firstChild
    if (!tail || (tail.type.name !== 'orderedList' && tail.type.name !== 'bulletList')) continue
    if (tail.childCount < 2) continue
    if (isPageBreakNode(tail, breakOptions.pageBreakNodeName) || isSectionBreakNode(tail, breakOptions.sectionBreakNodeName)) continue
    const head = current.node.lastChild
    if (head && (isPageBreakNode(head, breakOptions.pageBreakNodeName) || isSectionBreakNode(head, breakOptions.sectionBreakNodeName))) continue
    if (isFlowExoticSection(current.dom) || isFlowExoticSection(next.dom)) continue
    const listEl = next.dom.firstElementChild
    if (!listEl) continue
    const currentBottom = getPageContentBottom(current.dom)
    const currentChildren = Array.from(current.dom.children)
    const last = currentChildren[currentChildren.length - 1]
    const lastBottom = last ? getMarginBoxBottom(last as HTMLElement) : getPageContentTop(current.dom)
    const free = currentBottom - lastBottom
    if (free <= EPSILON) continue
    // 触发条件：整列表放不下（否则通用 merge 已处理），但首条目放得下
    //（保证并回重切后至少回一个条目，不白做交易）
    const wholeH = getMarginBoxHeight(listEl as HTMLElement)
    if (wholeH <= free - EPSILON) continue
    const firstLi = listEl.children[0] as HTMLElement | undefined
    if (!firstLi) continue
    if (getMarginBoxHeight(firstLi) > free - EPSILON) continue
    const kind = head && head.type.name === tail.type.name && tail.attrs.listContinuation === true ? 'rejoin' : 'append'
    return { current, next, kind, itemCount: tail.childCount }
  }
  return null
}

function applyTableFlow(view: EditorView, candidate: { current: PageRef; next: PageRef; kind: 'rejoin' | 'append' }, pageNodeName: string, breakOptions: BreakNodeOptions) {
  const pageType = view.state.schema.nodes[pageNodeName]
  if (!pageType) return false
  const current = candidate.current
  const next = candidate.next
  const head = current.node.lastChild
  const tail = next.node.firstChild
  if (!tail || tail.type.name !== 'table') return false

  const currentNodes = fragmentNodes(current.node.content)
  const nextNodes = fragmentNodes(next.node.content)
  let joinedNodes: PMNode[]
  if (candidate.kind === 'rejoin' && head && head.type.name === 'table') {
    joinedNodes = [...currentNodes.slice(0, -1), rejoinSplitTable(head, tail)]
  } else {
    joinedNodes = [...currentNodes, tail]
  }
  const currentSectionId = String(current.node.attrs.sectionId || breakOptions.defaultSectionId)
  const mergedSectionId = sectionIdForPageNodes(joinedNodes, currentSectionId, breakOptions)
  const merged = createPage(pageType, pageAttrsWithSection(current.node.attrs as Record<string, unknown>, mergedSectionId), joinedNodes, view.state.schema)
  const remainder = nextNodes.slice(1)
  const remainderSectionId = sectionIdForFlowNodes(remainder, String(next.node.attrs.sectionId || mergedSectionId), breakOptions)
  const replacement = remainder.length ? [merged, createPage(pageType, pageAttrsWithSection(next.node.attrs as Record<string, unknown>, remainderSectionId), remainder, view.state.schema)] : [merged]

  // 选区保持：当前页位置不动；续表（tail）内位置按并回方式平移（rejoin
  // 再省去克隆表头行）；续表之后的位置不动；范围外走 mapping。整页 replaceWith
  // 会把范围内位置塌到边界、near() 兜底跳进别的单元格，必须精确换算。
  const tailStart = next.pos + 1
  const tailCloneRow = tail.firstChild
  const tailCloneSize = tailCloneRow && tailCloneRow.attrs.paginationHeaderClone === true ? tailCloneRow.nodeSize : 0
  const tr = view.state.tr.replaceWith(current.pos, next.pos + next.node.nodeSize, Fragment.fromArray(replacement))
  preserveSelectionThroughRebuild(tr, { from: view.state.selection.from, to: view.state.selection.to }, current.pos + 1, next.pos + next.node.nodeSize - 1, pos => {
    if (pos < tailStart) return pos
    if (pos < tailStart + tail.nodeSize) return candidate.kind === 'rejoin' ? pos - 2 - tailCloneSize : pos - 2
    return pos
  })
  tr.setMeta('pagination', true).setMeta('addToHistory', false)
  view.dispatch(tr)
  return true
}

/** 列表条目级回流的应用：把下页首列表的前 N 条搬到上页（rejoin 并入上页末
 *  列表 / append 新建列表壳），余下条目留在下页并按原号续算。布局事务，
 *  不入撤销栈；选区换算为近似值（自动回流时光标通常不在被搬条目内，
 *  TextSelection.between 自带就近合法化兜底）。 */
function applyListFlow(view: EditorView, candidate: { current: PageRef; next: PageRef; kind: 'rejoin' | 'append'; itemCount: number }, pageNodeName: string, breakOptions: BreakNodeOptions) {
  const pageType = view.state.schema.nodes[pageNodeName]
  if (!pageType) return false
  const current = candidate.current
  const next = candidate.next
  const head = current.node.lastChild
  const tail = next.node.firstChild
  if (!tail || (tail.type.name !== 'orderedList' && tail.type.name !== 'bulletList')) return false
  if (candidate.itemCount < 1 || candidate.itemCount > tail.childCount) return false

  const movedNodes: PMNode[] = []
  const remainderNodes: PMNode[] = []
  tail.forEach((li, _offset, liIndex) => {
    ;(liIndex < candidate.itemCount ? movedNodes : remainderNodes).push(li)
  })
  if (!movedNodes.length) return false

  const currentNodes = fragmentNodes(current.node.content)
  const nextNodes = fragmentNodes(next.node.content)
  const isOrdered = tail.type.name === 'orderedList'
  // 余下条目留在下页：有序列表按已搬条数顺延 start 并打续段标记
  const tailStart0 = Number(tail.attrs.start) || 1
  const restAttrs = isOrdered ? { ...tail.attrs, start: tailStart0 + candidate.itemCount, listContinuation: true } : { ...tail.attrs }
  const remainderList = tail.type.create(restAttrs, Fragment.fromArray(remainderNodes), tail.marks)

  let joinedNodes: PMNode[]
  if (candidate.kind === 'rejoin' && head && head.type.name === tail.type.name) {
    // 并入上页末列表：沿用 head 的 attrs（gov-ml/start 等），续号天然连续
    joinedNodes = [...currentNodes.slice(0, -1), tail.type.create(head.attrs, head.content.append(Fragment.fromArray(movedNodes)), head.marks)]
  } else {
    // 上页尾新建列表壳：attrs 沿用 tail，搬回条目保持原号
    joinedNodes = [...currentNodes, tail.type.create({ ...tail.attrs }, Fragment.fromArray(movedNodes), tail.marks)]
  }

  const currentSectionId = String(current.node.attrs.sectionId || breakOptions.defaultSectionId)
  const mergedSectionId = sectionIdForPageNodes(joinedNodes, currentSectionId, breakOptions)
  const merged = createPage(pageType, pageAttrsWithSection(current.node.attrs as Record<string, unknown>, mergedSectionId), joinedNodes, view.state.schema)
  // 整并（itemCount == childCount，余下为空）时下一页消失，单页替换；
  // 余下还有条目时保留下一页（overflow 通道随后按条目重切）
  const replacement = remainderNodes.length
    ? (() => {
        const restPageNodes = [remainderList, ...nextNodes.slice(1)]
        const restSectionId = sectionIdForFlowNodes(restPageNodes, String(next.node.attrs.sectionId || mergedSectionId), breakOptions)
        const restPage = createPage(pageType, pageAttrsWithSection(next.node.attrs as Record<string, unknown>, restSectionId), restPageNodes, view.state.schema)
        return [merged, restPage]
      })()
    : [merged]

  const tailStart = next.pos + 1
  let movedSize = 0
  movedNodes.forEach(node => {
    movedSize += node.nodeSize
  })
  const currentContentEnd = current.pos + 1 + current.node.content.size
  const movedBase = candidate.kind === 'rejoin' ? currentContentEnd - 1 : currentContentEnd + 2
  const newNextStart = current.pos + merged.nodeSize
  const tr = view.state.tr.replaceWith(current.pos, next.pos + next.node.nodeSize, Fragment.fromArray(replacement))
  preserveSelectionThroughRebuild(tr, { from: view.state.selection.from, to: view.state.selection.to }, current.pos + 1, next.pos + next.node.nodeSize - 1, pos => {
    if (pos < tailStart) return pos
    if (pos < tailStart + movedSize) return movedBase + (pos - tailStart)
    return newNextStart + 2 + (pos - tailStart - movedSize)
  })
  tr.setMeta('pagination', true).setMeta('addToHistory', false)
  view.dispatch(tr)
  return true
}

/**
 * 列表跨页续号：cut 落在列表节点内部时，Fragment.cut 把同一逻辑列表切成
 * head 末列表与 tail 首列表两半，tail 列表保留原 attrs（start 不变）——
 * 下一页从 1 重新编号。按 head 半段的顶层条目数给 tail 列表补 start：
 * - cut 在 li 边界（tail 首 li 是全新条目）：start = 原 start + head 条数
 * - cut 在 li 内段落行边界（tail 首 li 是前半条的延续）：start = 原 start
 *   + head 条数 - 1，延续条与前半条同号，配合编辑器 CSS 隐藏延续条 marker
 *   （li:has(> p[data-pagination-continuation='true'])::marker）。
 * 嵌套列表（li 内再嵌 ol）被切时仅保证顶层续号。
 */
function fixListContinuationStart(head: PMNode[], tail: PMNode[], cutResolved: ResolvedPos) {
  if (head.length === 0 || tail.length === 0) return
  const headList = head[head.length - 1]
  const tailList = tail[0]
  if (headList.type.name !== 'orderedList' || tailList.type.name !== 'orderedList') return
  if (cutResolved.depth < 2 || cutResolved.node(2).type.name !== 'orderedList') return
  const origStart = Number(headList.attrs.start) || 1
  // tail 首 li 是 head 末 li 的延续（同一逻辑条目）的两种情形：
  // 1. 切在 li 内段落行边界（cut parent = paragraph）
  // 2. 切在 li 内 p 之前（head 末 li 是空壳，父 = listItem）——
  //    两种都要 -1 同号；否则（li 边界，tail 首 li 是全新条目）直接续上
  const lastHeadLi = headList.lastChild
  const headLastEmpty = !!lastHeadLi && lastHeadLi.type.name === 'listItem' && lastHeadLi.textContent === ''
  const sameItem = cutResolved.parent.type.name === 'paragraph' || headLastEmpty
  const start = origStart + headList.childCount - (sameItem ? 1 : 0)
  if (start === (Number(tailList.attrs.start) || 1) && tailList.attrs.listContinuation === true) return
  tail[0] = tailList.type.create({ ...tailList.attrs, start, listContinuation: true }, tailList.content, tailList.marks)
}

function applyOverflow(view: EditorView, boundary: LayoutBoundary, pageNodeName: string, breakOptions: BreakNodeOptions) {
  const pageType = view.state.schema.nodes[pageNodeName]
  if (!pageType) return false

  const pages = collectPages(view, pageNodeName)
  const currentIndex = pages.findIndex(page => page.pos === boundary.page.pos)
  if (currentIndex < 0) return false

  const current = pages[currentIndex]
  const next = pages[currentIndex + 1]
  const pageStart = current.pos + 1
  const cutResolved = view.state.doc.resolve(boundary.cutPos)

  let head: PMNode[]
  let tail: PMNode[]
  const cut = Math.max(0, Math.min(current.node.content.size - 1, boundary.cutPos - pageStart))
  if (cutResolved.parent.type.name === 'table') {
    // 超高表格按行跨页：手动拆分成两个半表。
    // 注意 Fragment.cut 对嵌套 table 的边界位置基于 nodeSize 而非内容位置，
    // 会切错（行重复/丢失），所以这里不用 Fragment.cut，直接按行重建两个表格。
    const tableNode = cutResolved.parent
    const tableStartInDoc = cutResolved.before()
    // 行起点是"块内容起点 + 前 k 行 nodeSize"，localCut 应换算成表格内容偏移
    // （= 切分点 - 表格 pos - 1），直接减 tableStartInDoc 会多 1，把最后一行的
    // 前一行也误并入 head，造成行重复/空行。
    const localCut = boundary.cutPos - tableStartInDoc - 1
    const headRows: PMNode[] = []
    const tailRows: PMNode[] = []
    let rowOffset = 0
    tableNode.forEach(row => {
      if (rowOffset < localCut) headRows.push(row)
      else tailRows.push(row)
      rowOffset += row.nodeSize
    })
    // 跨行合并单元格与分页拆分行冲突：head 段行数变少后，rowspan 超出 head 行数的
    // 单元格会被 prosemirror-tables 判为 overlong_rowspan 并静默裁剪，合并结构
    // 永久丢失（保存回去也是坏的）。拆分时把超出部分截到本段边界，剩余跨度
    // 在 tail 段对应行的相同列位补一个占位格承接，两段各自结构合法，
    // flatten 合并回一个表后内容不丢。
    const fixed = splitRowsWithRowspan(tableNode, headRows, tailRows, view.state.schema)
    const tableStartInContent = tableStartInDoc - current.pos - 1
    const baseRow = Number(tableNode.attrs.paginationBaseRow) || 0
    // 段内 head 可能含上一轮拆分留下的克隆表头行（再次拆分场景）：baseRow 是
    // 逻辑表格的绝对行号，累计时必须剔除布局层克隆行，否则占位格 fromRow 错位。
    const clonedRowsInHead = fixed.headRows.filter(row => row.attrs.paginationHeaderClone === true).length
    head = [...fragmentNodes(current.node.content.cut(0, tableStartInContent)), tableNode.copy(Fragment.fromArray(fixed.headRows))]
    // 表格后段打 continuation 标记，flatten 时合并回前一个表格。
    // baseRow 记录后段首行在逻辑表格中的绝对行号：占位格的 fromRow 以绝对行号
    // 记录，表格拆成 3 段以上时（后段再次被拆），flatten / 回流 rejoin 才能在
    // 逐段合并后的完整行集合中正确定位被截断的格子。
    // 首行跨段重复（Word「标题行重复」语义）：仅当用户开启 repeatHeader，
    // 且首行有单元格时，tail 段再克隆一份并打 paginationHeaderClone 标记；
    // 该标记仅存在于布局层，flatten 合并时剔除，落库仍是单表单表头。
    const tailChildren: PMNode[] = []
    const headerRow = tableNode.firstChild
    if (tableNode.attrs.repeatHeader === true && headerRow && headerRow.childCount > 0) {
      tailChildren.push(headerRow.type.create({ ...headerRow.attrs, paginationHeaderClone: true }, headerRow.content, headerRow.marks))
    }
    tailChildren.push(...fixed.tailRows)
    const tailTable = tableNode.type.create({ ...tableNode.attrs, paginationContinuation: true, paginationBaseRow: baseRow + fixed.headRows.length - clonedRowsInHead }, Fragment.fromArray(tailChildren), tableNode.marks)
    tail = [tailTable, ...fragmentNodes(current.node.content.cut(tableStartInContent + tableNode.nodeSize))]
  } else {
    head = fragmentNodes(current.node.content.cut(0, cut))
    tail = fragmentNodes(current.node.content.cut(cut))
    fixListContinuationStart(head, tail, cutResolved)
  }
  const splitParagraph = cutResolved.parent.type.name === 'paragraph'
  if (splitParagraph) markFirstParagraphContinuation(tail)
  if (!tail.length) return false
  // A manual page break at the beginning of a page is a valid first node: it
  // intentionally leaves the current page marker-only and moves the content
  // after it to the next page. Other empty heads still indicate that there is
  // nothing useful to paginate.
  // head 为空数组（cut=0，即页面首块整块下移）同样必须拒绝：createPage 对空
  // 节点数组会填充一个全新空段落——split 产生空 head 页、merge 又把下移块
  // 吸回，每轮循环净增 1 个空段，文档无限膨胀（活锁熔断签名含 content.size
  // 持续变化，永远检不出环）。这是布局事务「永不增长内容」不变量的一部分：
  // 分页是重排不是编辑，任何通道都不允许凭空制造内容。
  if (head.length === 0) return false
  if (head.length === 1 && head[0].content.size === 0 && !isPageBreakNode(head[0], breakOptions.pageBreakNodeName)) return false

  const currentSectionId = String(current.node.attrs.sectionId || breakOptions.defaultSectionId)
  const headSectionId = sectionIdForPageNodes(head, currentSectionId, breakOptions)
  let nextSectionId = next ? String(next.node.attrs.sectionId || currentSectionId) : currentSectionId
  const lastHead = head[head.length - 1]
  if (isPageBreakNode(lastHead, breakOptions.pageBreakNodeName) && lastHead.attrs.kind === 'page-section') {
    nextSectionId = nodeSectionId(lastHead, nextSectionId, breakOptions)
  }
  nextSectionId = sectionIdForFlowNodes(tail, nextSectionId, breakOptions)
  // 下推合并：拆分出的溢出表与下一页既有续表是同一逻辑表格时直接并进去，
  // 避免产生「同页双表 → defrag 再合并」的整表重建闪屏；级联推行时每页
  // 一步事务、节点增量更新，消除连续插行换页的疯狂闪屏。
  let nextExisting = next ? fragmentNodes(next.node.content) : []
  let nextContentShift = 0
  if (next && tail.length > 0 && tail[0].type.name === 'table' && nextExisting.length > 0 && nextExisting[0].type.name === 'table' && nextExisting[0].attrs.paginationContinuation === true) {
    const nfCloneRow = nextExisting[0].firstChild
    // 并回后旧下页内容比 capture 公式假设的再多前移（两表并一表省 2 个
    // 开闭标记 + 剔除旧下页续表的克隆表头行），选区落在此区需校正
    nextContentShift = -(2 + (nfCloneRow && nfCloneRow.attrs.paginationHeaderClone === true ? nfCloneRow.nodeSize : 0))
    tail[0] = rejoinSplitTable(tail[0], nextExisting[0])
    nextExisting = nextExisting.slice(1)
  }
  const nextNodes = next ? [...tail, ...nextExisting] : tail
  const headPage = createPage(pageType, pageAttrsWithSection(current.node.attrs as Record<string, unknown>, headSectionId), head, view.state.schema)
  const nextPage = createPage(pageType, pageAttrsWithSection((next?.node.attrs || current.node.attrs) as Record<string, unknown>, nextSectionId), nextNodes, view.state.schema)
  const replaceTo = next ? next.pos + next.node.nodeSize : current.pos + current.node.nodeSize
  const selection = captureSelection(view.state, current, next, cut)
  if (nextContentShift !== 0 && next) {
    const nextStart = next.pos + 1
    const nextEnd = next.pos + next.node.nodeSize - 1
    const fix = (point: SelectionPoint, raw: number) => {
      if (point.zone === 'next' && raw >= nextStart && raw <= nextEnd) point.relative += nextContentShift
    }
    fix(selection.anchor, view.state.selection.anchor)
    fix(selection.head, view.state.selection.head)
  }

  let tr = view.state.tr.replaceWith(current.pos, replaceTo, Fragment.fromArray([headPage, nextPage]))
  tr = restoreSelection(tr, selection, {
    currentPos: current.pos,
    nextPos: current.pos + headPage.nodeSize,
    cut,
  })
  tr.setMeta('pagination', true).setMeta('addToHistory', false)
  view.dispatch(tr)
  return true
}

/**
 * 表格按行拆分时修正跨行合并单元格（rowspan）。
 *
 * 拆分后 head 段只有 headRows.length 行；任何 rowspan 超出该行数的单元格都会被
 * prosemirror-tables 的 fixTables 判为 overlong_rowspan 并裁剪到边界 —— 裁剪是
 * 有损的（合并结构丢失且不可恢复）。这里在拆分点主动修正：
 * - head 段：超出边界的 rowspan 截断到 head 行数（该格继续占据 head 段剩余各行）。
 * - tail 段：在第 0 行的相同列位补一个占位格，rowspan = 原跨度超出 head 的部分 - 1，
 *   保证 tail 段列对齐与原表格在"合并后的逻辑表格"里等价。
 *
 * 列位的计算用 TableMap 的网格模型（而非每行数格子）：rowspan>1 的格子在其
 * 覆盖的行里不占物理位置，必须按网格坐标定位。
 */
function splitRowsWithRowspan(tableNode: PMNode, headRows: PMNode[], tailRows: PMNode[], schema: PMNode['type']['schema']) {
  const headHeight = headRows.length
  if (headHeight === 0 || tailRows.length === 0) return { headRows, tailRows }
  // 快速路径：整表没有 rowspan>1（常见情况），直接返回
  let hasRowspan = false
  tableNode.forEach(row =>
    row.forEach(cell => {
      if ((cell.attrs.rowspan as number) > 1) hasRowspan = true
    }),
  )
  if (!hasRowspan) return { headRows, tailRows }

  // 计算表格总列数（考虑 colspan）
  let width = 0
  tableNode.firstChild?.forEach(cell => {
    width += (cell.attrs.colspan as number) || 1
  })
  if (width <= 0) return { headRows, tailRows }

  // 网格扫描 head 段：找每个跨出边界的格子及其列区间
  // occupied[row*W + col] = cell 在 head 内的（行,列）信息
  interface OverflowCell {
    headRowIndex: number
    startCol: number
    colspan: number
    overflow: number // 超出 head 边界的行数
    cellIndexInRow: number
  }
  const overflowCells: OverflowCell[] = []
  const occupied = new Array(headHeight * width).fill(false)
  headRows.forEach((row, rowIndex) => {
    let col = 0
    row.forEach((cell, cellIndex) => {
      while (col < width && occupied[rowIndex * width + col]) col++
      const colspan = (cell.attrs.colspan as number) || 1
      const rowspan = (cell.attrs.rowspan as number) || 1
      for (let h = 0; h < rowspan && rowIndex + h < headHeight; h++) {
        for (let w = 0; w < colspan; w++) {
          const idx = (rowIndex + h) * width + col + w
          if (idx < occupied.length) occupied[idx] = true
        }
      }
      if (rowIndex + rowspan > headHeight) {
        overflowCells.push({ headRowIndex: rowIndex, startCol: col, colspan, overflow: rowIndex + rowspan - headHeight, cellIndexInRow: cellIndex })
      }
      col += colspan
    })
  })

  // 没有 overflow 就不用修
  if (!overflowCells.length) return { headRows, tailRows }

  // 1) head 段：截断每个 overflow 格的 rowspan
  const nextHeadRows = headRows.map(row => row)
  for (const oc of overflowCells) {
    const row = nextHeadRows[oc.headRowIndex]
    const cells: PMNode[] = []
    row.forEach((cell, i) => {
      if (i === oc.cellIndexInRow) {
        const rowspan = ((cell.attrs.rowspan as number) || 1) - oc.overflow
        cells.push(cell.type.create({ ...cell.attrs, rowspan: Math.max(1, rowspan) }, cell.content, cell.marks))
      } else cells.push(cell)
    })
    nextHeadRows[oc.headRowIndex] = row.type.create(row.attrs, Fragment.fromArray(cells), row.marks)
  }

  // 2) tail 段：第 0 行按列位插入占位格。占位 rowspan = overflow（不是
  // overflow-1）：不变量是 head 格截断值 + 占位 rowspan == 原格 rowspan，
  // 否则每轮拆分丢 1 行覆盖，链式拆分后总跨度不断缩水。
  const placeholderCells: Array<{ col: number; node: PMNode }> = []
  for (const oc of overflowCells) {
    const rowspan = Math.max(1, oc.overflow)
    const cellType = schema.nodes.tableCell || schema.nodes.cell
    if (!cellType) continue
    const paraType = schema.nodes.paragraph
    const content = paraType ? Fragment.fromArray([paraType.create()]) : undefined
    // 占位格记录原始跨度（paginationOriginSpan）：flatten 合并整条 continuation 链后，
    // 用原始值直接覆盖被截断格的 rowspan，避免逐段累加造成重复加成。
    // 输入表可能是上一轮拆分的 tail（首行占位格被再次截断），originSpan
    // 直接透传原占位记录的 originSpan（绝对原始值），保证跨多段不漂移。
    // paginationFromRow 记录绝对行号（baseRow + 段内行号）：段链合并后按原始
    // 表格的绝对行定位截断格；colwidth 继承原格列宽，保证后段 colgroup 列对齐。
    const originRow = oc.headRowIndex
    let originSpan = 0
    let originColwidth: number[] | null = null
    const origRow = headRows[originRow]
    if (origRow) {
      let ci = 0
      origRow.forEach(cell => {
        if (ci === oc.cellIndexInRow) {
          originSpan = Number(cell.attrs.paginationOriginSpan) || (cell.attrs.rowspan as number) || 1
          const colwidth = cell.attrs.colwidth as number[] | null
          originColwidth = Array.isArray(colwidth) ? colwidth : null
        }
        ci += 1
      })
    }
    const baseRow = Number(tableNode.attrs.paginationBaseRow) || 0
    const placeholderAttrs = { colspan: oc.colspan, rowspan, paginationPlaceholder: true, paginationOriginSpan: originSpan, paginationCol: oc.startCol, paginationFromRow: baseRow + originRow, colwidth: originColwidth }
    const placeholder = cellType.createAndFill(placeholderAttrs, content)
    placeholderCells.push({ col: oc.startCol, node: placeholder || cellType.create(placeholderAttrs, content) })
  }

  const firstTailRow = tailRows[0]
  const existingCells: PMNode[] = []
  firstTailRow.forEach(cell => existingCells.push(cell))
  // tail 第 0 行的既有格子也按网格定列（前面 head 段被截断的格子在 tail 里不占位，
  // 但 head 段内仍覆盖 head 各行的合格子在 tail 里同样不占位 —— tail 第 0 行的
  // 列起点需要按「原表格网格中 tail 第 0 行的空位」计算，这里用简化的插入法：
  // 按 placeholder col 升序，把占位格插到第一个列位大于它的既有格前面。
  const cellCols: number[] = []
  {
    // 计算既有格的列位：tail 首行在原表格网格中，head 段内起始且覆盖到 tail 第 0 行
    // 的格子（即被截断后 rowspan 剩余仍在 head 内结束的那些不占位；overflow 的占位
    // 格即我们要插的）。原表格里 tail 首行的格子从左到右列位递增，起点 = width - 该行
    // 物理格子总宽。简化：直接按占位格 col 与既有格累计列宽比较插入。
    let acc = 0
    for (const cell of existingCells) {
      cellCols.push(acc)
      acc += (cell.attrs.colspan as number) || 1
    }
  }
  const merged: PMNode[] = []
  let pi = 0
  for (let i = 0; i <= existingCells.length; i++) {
    while (pi < placeholderCells.length && (i === existingCells.length || placeholderCells[pi].col <= cellCols[i])) {
      merged.push(placeholderCells[pi].node)
      pi++
    }
    if (i < existingCells.length) merged.push(existingCells[i])
  }
  const nextTailRows = tailRows.map((row, i) => (i === 0 ? row.type.create(row.attrs, Fragment.fromArray(merged), row.marks) : row))

  return { headRows: nextHeadRows, tailRows: nextTailRows }
}

/** 布局重建页时的选区保持：replaceWith 整页替换会把范围内位置塌到边界，
 *  near() 兜底会跳进别的单元格（格内按 Del 触发回流后光标跳格的根因）。
 *  范围内的位置按结构平移量手动换算，范围外走 mapping。 */
function preserveSelectionThroughRebuild(tr: Transaction, selection: { from: number; to: number }, rangeStart: number, rangeEnd: number, adjust: (pos: number) => number) {
  try {
    const max = tr.doc.content.size
    if (selection.from >= rangeStart && selection.to <= rangeEnd) {
      const from = Math.max(1, Math.min(max - 1, adjust(selection.from)))
      const to = Math.max(1, Math.min(max - 1, adjust(selection.to)))
      tr.setSelection(TextSelection.between(tr.doc.resolve(from), tr.doc.resolve(to)))
    } else {
      const from = tr.mapping.map(selection.from)
      const to = tr.mapping.map(selection.to)
      tr.setSelection(TextSelection.between(tr.doc.resolve(Math.max(1, Math.min(max - 1, from))), tr.doc.resolve(Math.max(1, Math.min(max - 1, to)))))
    }
  } catch {
    /* 换算失败时保持默认选区，不阻断布局 */
  }
}

/** 同页碎片整理：级联拆分会在同一页留下多个相邻表格碎片（前段+续段），
 *  每个续段都带一个克隆表头行（~一行高的纯显示开销），页面看似满了实际
 *  被表头塞满，merge/flow 的行高门槛永远够不着。把同页相邻的「表 + 续表」
 *  逐对 rejoin（剔除克隆表头），腾出的空间交给 merge/行回流继续吸收，
 *  数轮后收敛到每页一个整段的全局最优。 */
function applySamePageTableDefrag(view: EditorView, pages: PageRef[], pageNodeName: string) {
  const pageType = view.state.schema.nodes[pageNodeName]
  if (!pageType) return false
  for (const page of pages) {
    const children = fragmentNodes(page.node.content)
    for (let i = 0; i < children.length - 1; i += 1) {
      const a = children[i]
      const b = children[i + 1]
      if (a.type.name !== 'table' || b.type.name !== 'table' || b.attrs.paginationContinuation !== true) continue
      const merged = rejoinSplitTable(a, b)
      const nextChildren = [...children.slice(0, i), merged, ...children.slice(i + 2)]
      // B 段起点之后的文档位置整体前移（两表并一表省去 2 个开闭标记 + 克隆表头行）
      let bStart = page.pos + 1
      for (let k = 0; k <= i; k += 1) bStart += children[k].nodeSize
      const cloneRow = b.firstChild
      const cloneSize = cloneRow && cloneRow.attrs.paginationHeaderClone === true ? cloneRow.nodeSize : 0
      const tr = view.state.tr.replaceWith(page.pos, page.pos + page.node.nodeSize, createPage(pageType, page.node.attrs as Record<string, unknown>, nextChildren, view.state.schema))
      preserveSelectionThroughRebuild(tr, { from: view.state.selection.from, to: view.state.selection.to }, page.pos + 1, page.pos + page.node.nodeSize - 1, pos => (pos >= bStart ? pos - 2 - cloneSize : pos))
      tr.setMeta('pagination', true).setMeta('addToHistory', false)
      view.dispatch(tr)
      return true
    }
  }
  return false
}

function applyMerge(view: EditorView, candidate: { current: PageRef; next: PageRef }, pageNodeName: string, breakOptions: BreakNodeOptions) {
  const pageType = view.state.schema.nodes[pageNodeName]
  if (!pageType) return false

  const current = candidate.current
  const next = candidate.next
  const nextFirst = next.node.firstChild
  if (!nextFirst) return false

  const currentNodes = fragmentNodes(current.node.content)
  const nextNodes = fragmentNodes(next.node.content)
  const currentLast = currentNodes[currentNodes.length - 1]
  // A page break is a flow marker, not content that should permanently block
  // reflow. When it is the last node on the current page, insert the next
  // block before the marker and keep the marker at the new end of the page.
  // Otherwise the next layout pass sees content after the marker and moves it
  // straight back to the following page, causing an overflow/merge loop.
  const trailingPageBreak = isPageBreakNode(currentLast, breakOptions.pageBreakNodeName) ? currentLast : null
  // Consecutive markers keep their original order; only ordinary content is
  // moved in front of a trailing marker.
  const moveBeforeTrailingBreak = trailingPageBreak !== null && !isPageBreakNode(nextFirst, breakOptions.pageBreakNodeName)
  const currentContentNodes = moveBeforeTrailingBreak ? currentNodes.slice(0, -1) : currentNodes
  const currentContentLast = currentContentNodes[currentContentNodes.length - 1]
  const shouldJoinParagraph = isContinuationParagraph(nextFirst) && currentContentLast?.type.name === 'paragraph' && currentContentLast.content.size > 0
  // 跨页拆分表格的后段回流：上一页末块是表格时把两段重新接成一个表格节点。
  // 否则后段会作为相邻的第二个表格被吸上来，编辑期间始终呈现为“表格被拆分”
  // （双边框、表格工具只作用于其中一段）。
  const shouldJoinTable = isContinuationTable(nextFirst) && currentContentLast?.type.name === 'table'
  const mergedContentNodes = shouldJoinParagraph ? [...currentContentNodes.slice(0, -1), currentContentLast.type.create({ ...currentContentLast.attrs, paginationContinuation: currentContentLast.attrs.paginationContinuation === true }, currentContentLast.content.append(nextFirst.content), currentContentLast.marks)] : shouldJoinTable ? [...currentContentNodes.slice(0, -1), rejoinSplitTable(currentContentLast, nextFirst)] : [...currentContentNodes, nextFirst]
  const mergedNodes = moveBeforeTrailingBreak && trailingPageBreak ? [...mergedContentNodes, trailingPageBreak] : mergedContentNodes
  const currentSectionId = String(current.node.attrs.sectionId || breakOptions.defaultSectionId)
  const mergedSectionId = sectionIdForPageNodes(mergedNodes, currentSectionId, breakOptions)
  const merged = createPage(pageType, pageAttrsWithSection(current.node.attrs as Record<string, unknown>, mergedSectionId), mergedNodes, view.state.schema)
  const remainder = nextNodes.slice(1)
  const nextSectionFallback = moveBeforeTrailingBreak && trailingPageBreak ? nodeSectionId(trailingPageBreak, String(next.node.attrs.sectionId || mergedSectionId), breakOptions) : String(next.node.attrs.sectionId || mergedSectionId)
  const remainderSectionId = sectionIdForFlowNodes(remainder, nextSectionFallback, breakOptions)
  const replacement = remainder.length ? [merged, createPage(pageType, pageAttrsWithSection(next.node.attrs as Record<string, unknown>, remainderSectionId), remainder, view.state.schema)] : [merged]
  const firstSize = nextFirst.nodeSize
  const mergeBaseSize = moveBeforeTrailingBreak && trailingPageBreak ? current.node.content.size - trailingPageBreak.nodeSize : current.node.content.size
  const insertedSize = shouldJoinParagraph ? Math.max(0, firstSize - 2) : firstSize
  const selection = captureMergeSelection(view.state, current, next, mergeBaseSize, firstSize, shouldJoinParagraph, moveBeforeTrailingBreak ? { offset: mergeBaseSize, shift: insertedSize } : null)

  let tr = view.state.tr.replaceWith(current.pos, next.pos + next.node.nodeSize, Fragment.fromArray(replacement))
  tr = restoreMergeSelection(tr, selection, {
    currentPos: current.pos,
    mergedSize: merged.nodeSize,
  })
  tr.setMeta('pagination', true).setMeta('addToHistory', false)
  view.dispatch(tr)
  return true
}

function isContinuationParagraph(node: PMNode) {
  return node.type.name === 'paragraph' && node.attrs.paginationContinuation === true
}

function isContinuationTable(node: PMNode) {
  return node.type.name === 'table' && node.attrs.paginationContinuation === true
}

/**
 * 把跨页拆分的表格后段接回前段（splitRowsWithRowspan 的逆变换）：
 * - 后段首行的占位格（paginationPlaceholder）删除，并按其记录的绝对行号与列位，
 *   把前段被截断格的 rowspan 恢复为原始跨度（paginationOriginSpan 为绝对值，幂等）。
 * - 其余行原样接回前段行集合，返回合并后的单个 table 节点。
 * 前段自身可能是更早拆分的后段（链式），baseRow 仍指向逻辑表格首行，幂等成立。
 */
function rejoinSplitTable(headTable: PMNode, tailTable: PMNode) {
  const headRows = fragmentNodes(headTable.content)
  // 克隆表头行（paginationHeaderClone）只是跨页显示层产物，逻辑行集合里没有
  // 它的位置（baseRow 计数也剔除克隆）：先滤掉，firstTailRow 才是首个真实行，
  // 其上的占位格（rowspan 截断恢复）才不会被误跳过。
  const tailRows = fragmentNodes(tailTable.content).filter(row => row.attrs.paginationHeaderClone !== true)
  const headBaseRow = Number(headTable.attrs.paginationBaseRow) || 0
  const firstTailRow = tailRows[0]

  if (firstTailRow) {
    const keptCells: PMNode[] = []
    const restores: Array<{ rowIndex: number; col: number; colspan: number; originSpan: number }> = []
    firstTailRow.forEach(cell => {
      if (cell.attrs.paginationPlaceholder) {
        const fromRow = Number(cell.attrs.paginationFromRow) || 0
        restores.push({
          rowIndex: fromRow - headBaseRow,
          col: Number(cell.attrs.paginationCol) || 0,
          colspan: (cell.attrs.colspan as number) || 1,
          originSpan: Number(cell.attrs.paginationOriginSpan) || (cell.attrs.rowspan as number) || 1,
        })
      } else {
        keptCells.push(cell)
      }
    })
    if (restores.length) {
      tailRows[0] = firstTailRow.copy(Fragment.fromArray(keptCells))
      for (const info of restores) {
        const row = headRows[info.rowIndex]
        if (!row) continue
        const cells: PMNode[] = []
        let col = 0
        row.forEach(cell => {
          const colspan = (cell.attrs.colspan as number) || 1
          const rowspan = (cell.attrs.rowspan as number) || 1
          const hit = col < info.col + info.colspan && info.col < col + colspan
          cells.push(hit ? cell.type.create({ ...cell.attrs, rowspan: Math.max(rowspan, info.originSpan) }, cell.content, cell.marks) : cell)
          col += colspan
        })
        headRows[info.rowIndex] = row.type.create(row.attrs, Fragment.fromArray(cells), row.marks)
      }
    }
  }

  return headTable.type.create(headTable.attrs, Fragment.fromArray([...headRows, ...tailRows]), headTable.marks)
}

/** 仅含 <br> 或无内容的段落视为“空行”；含图片等元素内容的不算。
 *  编辑器 flattenPagedHtml 的续行合并使用同一谓词——两层判定必须一致，
 *  否则会出现「编辑态合并正确、保存态不一致」。 */
export function isBlankParagraph(element: Element) {
  if (element.tagName.toLowerCase() !== 'p') return false
  return !Array.from(element.childNodes).some(node => {
    if (node.nodeType === 3) return Boolean(node.textContent?.trim())
    if (node.nodeType === 1) return (node as HTMLElement).tagName.toLowerCase() !== 'br'
    return false
  })
}

function createContinuationParagraph(node: PMNode) {
  return node.type.create({ ...node.attrs, paginationContinuation: true }, node.content, node.marks)
}

function isBlankListItem(li: PMNode): boolean {
  let blank = true
  li.forEach(child => {
    if (child.content.size > 0) blank = false
  })
  return blank
}

/** 在文档里找第一对「可缝合的相邻有序列表碎片」。分页按条目边界拆列表时，
 *  引擎会给尾片段打 start 续接号（fixListContinuationStart）：边界切
 *  tail.start === head.start + head 条数；同条目切（头段末条是空壳）时
 *  tail.start === head.start + head 条数 - 1。内容回流后两个片段落到同一页，
 *  各片段自渲染序号，表现为「3. 3. 3.」非人为重复行——按这两个签名把它们
 *  缝回一个列表，接缝处的空壳条目去重，并剥掉并入条目的跨页续段标记
 *  （同页后标记会隐藏序号导致后续条目错号）。 */
/** 折叠续段条目：行级切开的条目，其续段 li 并回前一条目（作为同条目内的
 *  后续段落，同 marker 渲染），消除"一行一段"的幽灵条目与后续编号错位；
 *  并入时清除续段标记（同条目结构已天然满足续段隐藏语义）。 */
function foldContinuationLis(lis: PMNode[]): PMNode[] {
  const out: PMNode[] = []
  for (const li of lis) {
    const children = fragmentNodes(li.content)
    const firstPara = children[0]
    const isCont = li.type.name === 'listItem' && children.length >= 1 && !!firstPara && firstPara.type.name === 'paragraph' && firstPara.attrs.paginationContinuation === true
    const prev = out[out.length - 1]
    if (isCont && prev && prev.type.name === 'listItem') {
      const prevChildren = fragmentNodes(prev.content)
      children[0] = firstPara.type.create({ ...firstPara.attrs, paginationContinuation: false }, firstPara.content, firstPara.marks)
      prevChildren.push(...children)
      out[out.length - 1] = prev.copy(Fragment.fromArray(prevChildren))
      continue
    }
    out.push(li)
  }
  return out
}

function findListFragmentOp(doc: PMNode, pageNodeName: string): { aPos: number; bEnd: number; merged: PMNode } | null {
  let result: { aPos: number; bEnd: number; merged: PMNode } | null = null
  doc.forEach((page, pagePos) => {
    if (result || page.type.name !== pageNodeName) return
    const children: PMNode[] = []
    const positions: number[] = []
    page.forEach((child, offset) => {
      children.push(child)
      positions.push(pagePos + 1 + offset)
    })
    for (let index = 0; index + 1 < children.length; index += 1) {
      const a = children[index]
      const b = children[index + 1]
      if (a.type.name !== b.type.name) continue
      // 有序列表：按 start 续接签名缝合；无序列表：无编号语义，样式一致
      // （同一列表被分页/回流拆开）即缝合——✓ 勾选列表拆成单条目碎片同理
      const isOrdered = a.type.name === 'orderedList'
      const isBullet = a.type.name === 'bulletList'
      if (!isOrdered && !isBullet) continue
      if (a.childCount < 1 || b.childCount < 1) continue
      const aLis = fragmentNodes(a.content)
      if (isOrdered) {
        const aStart = Number(a.attrs.start) || 1
        const bStart = Number(b.attrs.start) || 1
        const delta = bStart - aStart
        const isSameItemShell = delta === a.childCount - 1 && isBlankListItem(aLis[aLis.length - 1])
        if (delta !== a.childCount && !isSameItemShell) continue
        if (isSameItemShell) aLis.pop()
      } else if (a.attrs.listStyleType !== b.attrs.listStyleType) {
        continue
      }
      const lisB = fragmentNodes(b.content)
      // 多轮拆分可能留下成对的空壳接缝条目：双空只保留其一
      while (aLis.length && lisB.length && isBlankListItem(aLis[aLis.length - 1]) && isBlankListItem(lisB[0])) lisB.shift()
      // 折叠续段条目（消除幽灵条目与后续编号错位）后缝合
      const merged = a.copy(Fragment.fromArray(foldContinuationLis([...aLis, ...lisB])))
      result = { aPos: positions[index], bEnd: positions[index + 1] + b.nodeSize, merged }
      return
    }
  })
  return result
}

/** 反复缝合直到没有可缝合的相邻碎片（链式碎片一轮归并一段）；顺带清除
 *  分页/回流切割产生的空列表壳（childCount=0，不可见但会残留成垃圾节点）。 */
function applyListFragmentDefrag(tr: Transaction, pageNodeName: string): boolean {
  let changed = false
  for (let guard = 0; guard < 64; guard += 1) {
    // 先清一个空列表壳（每次删除后位置失效，逐个循环处理）
    let emptyPos = -1
    let emptySize = 0
    tr.doc.descendants((node, pos) => {
      if (emptyPos >= 0) return false
      if ((node.type.name === 'bulletList' || node.type.name === 'orderedList') && node.childCount === 0) {
        emptyPos = pos
        emptySize = node.nodeSize
        return false
      }
      return true
    })
    if (emptyPos >= 0) {
      tr.delete(emptyPos, emptyPos + emptySize)
      changed = true
      continue
    }
    const op = findListFragmentOp(tr.doc, pageNodeName)
    if (!op) break
    tr.replaceWith(op.aPos, op.bEnd, op.merged)
    changed = true
  }
  return changed
}

function markFirstParagraphContinuation(nodes: PMNode[]) {
  for (let index = 0; index < nodes.length; index += 1) {
    const node = nodes[index]
    if (node.isTextblock) {
      if (node.type.name === 'paragraph' && node.content.size > 0) {
        nodes[index] = createContinuationParagraph(node)
        return true
      }
      continue
    }
    const children = fragmentNodes(node.content)
    if (markFirstParagraphContinuation(children)) {
      nodes[index] = node.copy(Fragment.fromArray(children))
      return true
    }
  }
  return false
}

function createPage(pageType: PMNode['type'], attrs: Record<string, unknown>, nodes: PMNode[], schema: EditorState['schema']) {
  const safeNodes = nodes.length ? nodes : [schema.nodes.paragraph.create()]
  return pageType.create(attrs, Fragment.fromArray(safeNodes))
}

function fragmentNodes(fragment: Fragment) {
  const nodes: PMNode[] = []
  fragment.forEach(node => nodes.push(node))
  return nodes
}

function pagePoint(pos: number, page: PageRef): SelectionPoint {
  const start = page.pos + 1
  const end = page.pos + page.node.nodeSize - 1
  return pos >= start && pos <= end ? { zone: 'current', relative: pos - start } : { zone: 'outside', relative: pos }
}

function captureSelection(state: EditorState, current: PageRef, next: PageRef | undefined, cut: number) {
  const capture = (pos: number): SelectionPoint => {
    const currentPoint = pagePoint(pos, current)
    if (currentPoint.zone === 'current') {
      return currentPoint.relative < cut ? currentPoint : { zone: 'next', relative: currentPoint.relative - cut }
    }
    if (next) {
      const start = next.pos + 1
      const end = next.pos + next.node.nodeSize - 1
      if (pos >= start && pos <= end) return { zone: 'next', relative: cut + (pos - start) }
    }
    return { zone: 'outside', relative: pos }
  }

  return { anchor: capture(state.selection.anchor), head: capture(state.selection.head) }
}

function restoreSelection(tr: Transaction, selection: { anchor: SelectionPoint; head: SelectionPoint }, layout: { currentPos: number; nextPos: number; cut: number }) {
  const mapPoint = (point: SelectionPoint) => {
    if (point.zone === 'current') return layout.currentPos + 1 + point.relative
    if (point.zone === 'next') return layout.nextPos + 1 + point.relative
    return tr.mapping.map(point.relative)
  }
  return setTextSelectionSafely(tr, mapPoint(selection.anchor), mapPoint(selection.head))
}

function captureMergeSelection(state: EditorState, current: PageRef, next: PageRef, currentSize: number, firstSize: number, joinParagraph: boolean, insertBeforeTrailingBreak: { offset: number; shift: number } | null = null) {
  const capture = (pos: number): SelectionPoint => {
    const currentStart = current.pos + 1
    const currentEnd = current.pos + current.node.nodeSize - 1
    if (pos >= currentStart && pos <= currentEnd) {
      let relative = pos - currentStart
      if (insertBeforeTrailingBreak && relative >= insertBeforeTrailingBreak.offset) relative += insertBeforeTrailingBreak.shift
      return { zone: 'current', relative }
    }

    const nextStart = next.pos + 1
    const nextEnd = next.pos + next.node.nodeSize - 1
    if (pos >= nextStart && pos <= nextEnd) {
      const nextRelative = pos - nextStart
      if (nextRelative < firstSize) {
        // When a continuation paragraph is joined, its inline content enters
        // the existing paragraph before the closing paragraph token. The
        // relative position is therefore two positions earlier than when the
        // block is appended as a separate sibling.
        const relative = joinParagraph ? currentSize + nextRelative - 2 : currentSize + nextRelative
        return { zone: 'current', relative }
      }
      return { zone: 'next', relative: nextRelative - firstSize }
    }
    return { zone: 'outside', relative: pos }
  }
  return { anchor: capture(state.selection.anchor), head: capture(state.selection.head) }
}

function restoreMergeSelection(tr: Transaction, selection: { anchor: SelectionPoint; head: SelectionPoint }, layout: { currentPos: number; mergedSize: number }) {
  const mapPoint = (point: SelectionPoint) => {
    if (point.zone === 'current') return layout.currentPos + 1 + point.relative
    if (point.zone === 'next') return layout.currentPos + layout.mergedSize + 1 + point.relative
    return tr.mapping.map(point.relative)
  }
  return setTextSelectionSafely(tr, mapPoint(selection.anchor), mapPoint(selection.head))
}

function setTextSelectionSafely(tr: Transaction, anchor: number, head: number) {
  const max = tr.doc.content.size
  const safeAnchor = Math.max(1, Math.min(max - 1, anchor))
  const safeHead = Math.max(1, Math.min(max - 1, head))
  const anchorInline = tr.doc.resolve(safeAnchor).parent.inlineContent
  const headInline = tr.doc.resolve(safeHead).parent.inlineContent
  if (anchorInline && headInline) {
    try {
      tr.setSelection(TextSelection.create(tr.doc, safeAnchor, safeHead))
      return tr
    } catch {
      tr.setSelection(TextSelection.near(tr.doc.resolve(safeHead)))
    }
  } else {
    tr.setSelection(TextSelection.near(tr.doc.resolve(safeHead)))
  }
  return tr
}

function measureStats(view: EditorView, pages: PageRef[]): PaginationStats {
  let lineCount = 0

  for (const page of pages) {
    const lines = new Set<number>()
    const walker = document.createTreeWalker(page.dom, NodeFilter.SHOW_TEXT)
    let node: Text | null = walker.nextNode() as Text | null
    while (node) {
      if (node.nodeValue?.trim()) {
        const range = document.createRange()
        range.selectNodeContents(node)
        for (const rect of Array.from(range.getClientRects())) lines.add(Math.round(rect.top * 2) / 2)
        range.detach()
      }
      node = walker.nextNode() as Text | null
    }
    const count = lines.size
    lineCount += count
  }

  let currentPage = 1
  let currentLine = 1
  const head = view.state.selection.head
  const page = pages.find(item => head >= item.pos + 1 && head <= item.pos + item.node.nodeSize - 1)
  if (page) {
    currentPage = page.index + 1
    const coords = view.coordsAtPos(head)
    const walker = document.createTreeWalker(page.dom, NodeFilter.SHOW_TEXT)
    const lines = new Set<number>()
    let node: Text | null = walker.nextNode() as Text | null
    while (node) {
      const range = document.createRange()
      range.selectNodeContents(node)
      for (const rect of Array.from(range.getClientRects())) {
        if (rect.top <= coords.top + EPSILON) lines.add(Math.round(rect.top * 2) / 2)
      }
      range.detach()
      node = walker.nextNode() as Text | null
    }
    currentLine = Math.max(1, lines.size)
  }

  return { pageCount: Math.max(1, pages.length), lineCount, currentPage, currentLine }
}
