import { DOMSerializer, Fragment, type Node as PMNode } from '@tiptap/pm/model'
import { Plugin, PluginKey } from '@tiptap/pm/state'
import { Decoration, DecorationSet, type EditorView } from '@tiptap/pm/view'
import { chromeSlotHtml, DEFAULT_SECTION_ID, getPageNumberValues, mmToPxNumber, resolvePageChromeSlots, resolvePaperDimensions, type PageLayout } from './pageLayout'
import { GovPageBreak, GovSectionBreak } from './paginationPage'

/**
 * collabPagination —— 协同模式的本地派生分页引擎（「分页协同」课题落地）。
 *
 * 与本地分页引擎（paginationEngine.ts）的本质区别：本地引擎把页节点写进文档，
 * 布局事务随文档广播；协同文档由 Yjs 接管，各端字体/缩放环境不同，共享物理
 * 分页只会互相打架。因此本引擎把分页降为**纯视图层派生结果**：
 *
 *   ① 内容模型保持平文——Yjs 只同步真实内容（含分页符/分节符节点，它们是
 *      语义内容而非布局产物），schema 与落库格式和基本编辑器一致；
 *   ② 每端本地按 DOM 测量把顶层块流贪心装箱进页面：断点处插入 widget
 *      装饰（透明 spacer）撑出「页尾留白 + 页间隙」，纸张背景/边框/页眉页脚/
 *      页码由引擎自绘的绝对定位覆盖层（.gov-collab-sheets）绘制；
 *   ③ 布局事务不携带任何 doc step（只有 decoration/meta），y-prosemirror
 *      不会产生 Yjs 更新——零网络流量、零撤销栈污染、零多端布局冲突；
 *   ④ 页面几何（纸张/方向/边距）不入 PM 文档，由宿主经 ydoc.getMap('page-layout')
 *      共享（见 CollabPage），引擎每次测量现读。
 *
 * 已知边界（v1）：几何取首节配置全文统一（分节符仍可插入并随内容同步，页码
 * 编号按节序列 restart/continue 正常工作，但各节差异几何不参与分页）；普通
 * 表格按行换页，含跨行合并的表格/列表保留整块溢出回退；分栏/竖排不生效。
 */

// ─────────────────────────── 纯几何装箱（stride/实测双口径） ───────────────────────────

/** 一个候选断页点：pos 为 spacer 插入的文档位置，y 为该处内容底边的
 *  内容坐标（相对编辑区内容元素顶部，已按缩放归一）；forced 表示此处
 *  恰有分页/分页分节符，强制换页。 */
export interface CollabFlowBoundary {
  pos: number
  y: number
  forced?: boolean
  /** 权威断点：由装箱器裁定（行级切分的断点并不溢出，仍必须换页） */
  authoritative?: boolean
}

export interface CollabBandPlan {
  /** 每页内容区顶部（内容坐标）；pageTops[i] = contentTops[i] - marginTop */
  contentTops: number[]
  pageTops: number[]
  /** 每个断点处 spacer 的高度（与 breaks 一一对应） */
  spacerHeights: number[]
  breaks: CollabFlowBoundary[]
  pageHeight: number
}

const EPSILON = 1.5

/**
 * 贪心装箱：按断点序列把内容切进若干页。几何坐标全部为「内容元素顶部
 * 为原点」的局部像素（调用方负责缩放归一）。页底距 = pageHeight + gap -
 * bandHeight（内容不足整页时 spacer 补齐到整页步进，内容溢出时 spacer 为 0、
 * 下页顶边顺延，纸张允许短暂欠覆盖——宁可顺延不可重叠）。
 */
export function computeBandPlan(params: {
  boundaries: CollabFlowBoundary[]
  /** 首块内容顶部（= 首页上边距），作为坐标系基点 */
  firstContentTop: number
  contentHeight: number
  pageHeight: number
  marginTop: number
  pageGap: number
}): CollabBandPlan {
  const { boundaries, firstContentTop, contentHeight, pageHeight, marginTop, pageGap } = params
  const contentTops: number[] = [firstContentTop]
  const spacerHeights: number[] = []
  const breaks: CollabFlowBoundary[] = []
  let currentTop = firstContentTop

  for (const boundary of boundaries) {
    const forced = boundary.forced === true
    const bandHeight = boundary.y - currentTop
    const overflows = boundary.y > currentTop + contentHeight + EPSILON
    if (!forced && !boundary.authoritative && !overflows) continue
    // 空带上的强制分页（连续分页符/文档起始于分页符）：照常换页，产出空页
    // （与 Word 语义一致）；空带上的普通溢出不可能发生（无内容可溢出）。
    if (bandHeight <= EPSILON && !forced) continue
    breaks.push({ pos: boundary.pos, y: boundary.y, forced })
    const target = currentTop + pageHeight + pageGap
    const spacer = Math.max(target - boundary.y, 0)
    spacerHeights.push(Math.round(spacer))
    const nextTop = Math.max(target, boundary.y)
    contentTops.push(nextTop)
    currentTop = nextTop
  }

  const pageTops = contentTops.map(top => top - marginTop)
  return { contentTops, pageTops, spacerHeights, breaks, pageHeight }
}

// ─────────────────────────── 块流装箱（纯函数） ───────────────────────────

/** 装箱输入的一个顶层块（几何与文档位置；DOM 无关，可单测）。 */
export interface PackBlock {
  pos: number
  endPos: number
  top: number
  bottom: number
  sectionId: string
  /** 分页符/分页分节符：其后强制换页 */
  forcedBreak: boolean
  /** 分节符/分页分节符：其后节号切到 nextSectionId */
  switchesSection: boolean
  nextSectionId: string
  /** 文本块：跨页时允许行级切分 */
  canLineCut: boolean
  /** 表格：行界子单元（修正帧坐标，升序）。跨页时按最后一条放得下的行界切分；
   *  断点 spacer 以真实 <tr> 渲染（见 makeSpacerRowEl——裸 div 会被浏览器按
   *  匿名表格行包裹，宽度/高度失控，探针实测否决） */
  subUnits?: Array<{ pos: number; endPos: number; bottom: number }>
  /** 回调载荷：tryLineCut 需要的块 DOM（装箱逻辑本身不使用） */
  dom?: HTMLElement
}

export interface PackResult {
  /** 断点序列（y 为平移帧坐标，直接喂 computeBandPlan） */
  boundaries: CollabFlowBoundary[]
  bands: CollabPageBand[]
  /** 每页内容顶在输入块流中的坐标（DOM 调用方传入不含占位的内容流） */
  rawOrigins: number[]
}

/**
 * 贪心装箱：把顶层块流切进页面。双坐标系是本函数的正确性关键——
 *   原始帧（rawOrigin）：输入块流的 y（DOM 调用方先隐藏所有分页占位）；
 *   平移帧（currentTop）：纸张步进后的视觉页顶（断点 y、页顶序列用）。
 * 溢出与行切判定一律用「相对当前页原始帧原点」的高度；两帧之差恰是上一轮
 * 新分页占位的累计高度，混用会让第 2 页起逐页过填一个 spacer 高度。
 * 行级切分通过 tryLineCut 回调注入（需要 DOM 测量，纯测试传 undefined）。
 */
export function packPages(params: { blocks: PackBlock[]; firstContentTop: number; contentHeight: number; pageHeight: number; pageGap: number; docEnd: number; tryLineCut?: (block: PackBlock, rawOrigin: number, contentHeight: number) => { cutPos: number; cutYRaw: number } | null }): PackResult {
  const { blocks, firstContentTop, contentHeight, pageHeight, pageGap, docEnd, tryLineCut } = params
  const boundaries: CollabFlowBoundary[] = []
  const bands: CollabPageBand[] = []
  const rawOrigins: number[] = [firstContentTop]
  let currentTop = firstContentTop
  let rawOrigin = firstContentTop
  let bandStart = 0
  let bandSection = blocks[0]?.sectionId || DEFAULT_SECTION_ID

  for (const block of blocks) {
    // 同一长段/长表可以占据多页：每次切分后继续装剩余部分。切点必须在
    // 文档位置和内容坐标上都严格前进，防止异常测量重复返回同一个行界。
    while (true) {
      const relativeBottom = block.bottom - rawOrigin
      const relativeTop = block.top - rawOrigin
      const fits = relativeBottom <= contentHeight + EPSILON
      if (fits && !block.forcedBreak) break
      if (relativeBottom > EPSILON) {
        let cutPos = block.endPos
        let cutYRelative = relativeBottom
        // 非强制断点且块跨越页界：文本块先尝试行级切分（末行在页内、余行在页外）
        let handled = false
        if (!block.forcedBreak && block.canLineCut && relativeTop < contentHeight - EPSILON) {
          const cut = tryLineCut?.(block, rawOrigin, contentHeight)
          if (cut && cut.cutPos > Math.max(bandStart, block.pos) && cut.cutPos < block.endPos && cut.cutYRaw > rawOrigin + EPSILON && cut.cutYRaw < block.bottom) {
            cutPos = cut.cutPos
            cutYRelative = cut.cutYRaw - rawOrigin
            handled = true
          }
        }
        // 表格：按行界子单元切分（最后一条放得下的行界处断页）。无 push、
        // 无伪影——下一带以真实行顶开始，纸张按实测带起点定位
        if (!handled && !block.forcedBreak && block.subUnits && block.subUnits.length) {
          const units = block.subUnits.filter(unit => unit.bottom > rawOrigin + EPSILON)
          const fitting = units.filter(u => u.bottom - rawOrigin <= contentHeight + EPSILON)
          const overflow = units.find(u => u.bottom - rawOrigin > contentHeight + EPSILON)
          if (fitting.length && overflow && overflow.pos > bandStart && overflow.pos <= block.endPos) {
            cutPos = overflow.pos
            cutYRelative = fitting[fitting.length - 1]!.bottom - rawOrigin
            handled = true
          }
        }
        if (!handled && !block.forcedBreak) {
          const blockHeight = block.bottom - block.top
          if (relativeTop > EPSILON && block.pos > bandStart && blockHeight <= contentHeight + EPSILON) {
            // 整块可放进一整页却与页界相交（含行切失败/表格图片等不可切块）：
            // 整块移到下一页，带止于本块之前
            cutPos = block.pos
            cutYRelative = relativeTop
          }
          // 否则块自身高于一整页（或已在页首放不下）：原地溢出，spacer 由
          // computeBandPlan 收敛为 0，下页顶边顺延（宁可顺延不可重叠）
        }
        boundaries.push({ pos: cutPos, y: currentTop + cutYRelative, forced: block.forcedBreak, authoritative: true })
        bands.push({ from: bandStart, to: cutPos, sectionId: bandSection })
        bandStart = cutPos
        const target = currentTop + pageHeight + pageGap
        currentTop = Math.max(target, currentTop + cutYRelative)
        rawOrigin += cutYRelative
        rawOrigins.push(rawOrigin)
        if (!block.forcedBreak && cutPos < block.endPos) continue
      } else if (block.forcedBreak) {
        // 零高块上的强制分页（防御分支：正常分隔符有高度，走上面分支）
        boundaries.push({ pos: block.endPos, y: currentTop, forced: true })
        bands.push({ from: bandStart, to: block.endPos, sectionId: bandSection })
        bandStart = block.endPos
        currentTop = currentTop + pageHeight + pageGap
        rawOrigins.push(rawOrigin)
      }
      break
    }
    if (block.switchesSection) bandSection = block.nextSectionId
  }
  // 尾带为空（最后一个断点恰在文档末尾）不产页，保持 带↔页 一一对应
  if (bandStart < docEnd) bands.push({ from: bandStart, to: docEnd, sectionId: bandSection })

  return { boundaries, bands, rawOrigins }
}

// ─────────────────────────── 纯几何兼容工具 ───────────────────────────

/** spacer 伪影记录（内容局部坐标） */
export interface FlowArtifact {
  top: number
  height: number
}

/**
 * 把「含上一轮 spacer 的 DOM 流坐标」修正为「纯内容流坐标」。
 *
 * 仅适用于伪影完整表示为高度的纯几何输入。实际 DOM 中段内 widget 还会
 * 产生匿名行盒和间距折叠变化，不能只减占位高度；插件改用同步隐藏占位测量。
 */
export function correctFlowY(y: number, artifacts: FlowArtifact[]): number {
  let delta = 0
  for (const artifact of artifacts) {
    if (artifact.top + artifact.height <= y + 0.5) delta += artifact.height
  }
  return y - delta
}

/**
 * 活锁熔断状态机（移植 paginationEngine 的签名检测：近 16 次布局内同一
 * 结构签名第 3 次出现即判定成环）。熔断后保持上一次布局，直到下一次
 * 真实用户编辑（reset）才恢复——宁可次优稳定，不可振荡死循环。
 */
export class OscillationBreaker {
  private signatures: string[] = []
  private damped = false

  constructor(
    private readonly windowSize = 16,
    private readonly occurrenceThreshold = 3,
  ) {}

  /** 真实用户编辑：清空签名环并解除熔断（对齐主编辑器"真实编辑才恢复"） */
  reset() {
    this.signatures = []
    this.damped = false
  }

  get isDamped() {
    return this.damped
  }

  /** 记录一次布局签名，返回记录后是否处于熔断态 */
  record(signature: string): boolean {
    if (this.signatures[this.signatures.length - 1] !== signature) {
      const seen = this.signatures.reduce((acc, item) => acc + (item === signature ? 1 : 0), 0)
      this.signatures.push(signature)
      if (this.signatures.length > this.windowSize) this.signatures.shift()
      if (seen >= this.occurrenceThreshold - 1) this.damped = true
    }
    return this.damped
  }
}

// ─────────────────────────── 文档行盒测量 ───────────────────────────

interface TextLine {
  /** 行顶边（内容坐标，文字矩形口径） */
  top: number
  /** 行底边（内容坐标，文字矩形口径） */
  bottom: number
  /** 行首字符的文档位置 */
  pos: number
  /** 该行文本节点的直接父元素（块归属判定用） */
  parent: HTMLElement | null
}

/**
 * 行切判定（纯函数，行盒口径）。
 *
 * 文字 clientRect 只覆盖字形盒；固定行距（如公文 28pt）下每行下方有
 * ~7px 行距前导，块底边（行盒底）比末行文字底边长出这一截。若按文字
 * 底边判溢出，块「只因末行前导溢出」时找不到任何溢出行 → 放弃行切 →
 * 整块搬页，页尾留下整段高的空白（实测：标题下剩 222px、下段 224px
 * 仅差 2px 前导即整体上下一页）。
 *
 * 因此调用方先将行顶归一为行盒顶，溢出按「行盒底」判定：每行的行盒底 =
 * 下一行的行顶，末行的行盒底 = 块底边。返回 null 表示
 * 无法行切（首行就放不下 / 无行可切），调用方回落整块移动。
 */
export function chooseLineCut(lines: Array<{ top: number; bottom: number; pos: number }>, blockBottom: number, originCorrected: number, contentHeight: number): { cutPos: number; cutYRaw: number } | null {
  // 续页只考虑尚未装入前页的行；保留恰在本页原点的首行，避免两行段落
  // 被误判为“首行已溢出”并整段搬页。
  const remainingLines = lines.filter(line => line.top >= originCorrected - EPSILON)
  if (!remainingLines.length) return null
  const boxBottoms = remainingLines.map((line, index) => (index + 1 < remainingLines.length ? remainingLines[index + 1]!.top : blockBottom))
  const firstOverflow = boxBottoms.findIndex(bottom => bottom - originCorrected > contentHeight + EPSILON)
  if (firstOverflow < 0) return null
  if (firstOverflow === 0) return null
  return { cutPos: remainingLines[firstOverflow]!.pos, cutYRaw: boxBottoms[firstOverflow - 1]! }
}

/** 收集一个块内所有文本行（行底边 y + 行首文档位置）。行判定与统计口径
 *  （measureStats）一致：文本节点 clientRect 顶边量化去重。pos 用
 *  posAtCoords 取行内可视点，失败或越界的行丢弃。 */
function collectTextLines(view: EditorView, rootDom: HTMLElement, scale: number, originY: number, withPos = true): TextLine[] {
  const lines: TextLine[] = []
  const seen = new Set<number>()
  const walker = document.createTreeWalker(rootDom, 4 /* SHOW_TEXT */)
  let textNode = walker.nextNode() as Text | null
  while (textNode) {
    const lineParent = textNode.parentElement
    if (textNode.nodeValue && textNode.nodeValue.trim()) {
      const range = document.createRange()
      range.selectNodeContents(textNode)
      const rects = Array.from(range.getClientRects())
      range.detach()
      let lastTop: number | null = null
      for (const rect of rects) {
        if (rect.width === 0 && rect.height === 0) continue
        const top = (rect.top - originY) / scale
        if (lastTop !== null && Math.abs(top - lastTop) <= 1) continue
        lastTop = top
        const quantized = Math.round(top * 2) / 2
        if (seen.has(quantized)) continue
        seen.add(quantized)
        if (!withPos) {
          // 统计遍历不需要文档位置：posAtCoords 每行一次强制布局，长文档下
          // 是测量热点的绝对大头
          lines.push({ top, bottom: top + rect.height / scale, pos: -1, parent: lineParent })
          continue
        }
        try {
          const coords = view.posAtCoords({ left: rect.left + 1, top: rect.top + rect.height / 2 })
          if (coords) lines.push({ top, bottom: top + rect.height / scale, pos: coords.pos, parent: lineParent })
        } catch {
          /* 行首位置取不到（如选区跨界中间态）时跳过该行 */
        }
      }
    }
    textNode = walker.nextNode() as Text | null
  }
  lines.sort((a, b) => a.bottom - b.bottom)
  return lines
}

// ─────────────────────────── 打印分页稿 ───────────────────────────

/** 打印稿的一个物理页：文档切片区间 + 所属节。 */
export interface CollabPageBand {
  from: number
  to: number
  sectionId: string
}

/**
 * 把派生分页的带区间序列化为打印用分页稿 HTML（section[data-pagination-page]，
 * 与本地引擎的 getPagedHtml 同构），后续 decoratePagedHtml 注入页眉页脚页码。
 */
export function buildBandedPagedHtml(view: EditorView, bands: CollabPageBand[]): string {
  const doc = view.state.doc
  const serializer = DOMSerializer.fromSchema(view.state.schema)
  const holder = document.createElement('div')
  for (const band of bands) {
    const from = Math.max(0, Math.min(band.from, doc.content.size))
    const to = Math.max(from, Math.min(band.to, doc.content.size))
    let inner: string
    try {
      const slice = doc.slice(from, to)
      let content = slice.content
      // 同一节点被切两刀（单段/单表高于一整页，中段带两端都开）：content 是
      // 裸内层（裸文本/裸 tr），直接序列化会丢段落/表格包装——用 $from 侧
      // 祖先链从内向外重新包回
      if (slice.openStart > 0 && slice.openEnd > 0) {
        const $from = doc.resolve(from)
        for (let depth = $from.depth; depth > $from.depth - slice.openStart; depth -= 1) {
          const wrapper = $from.node(depth)
          content = Fragment.from(wrapper.type.create(wrapper.attrs, content))
        }
      }
      const fragment = serializer.serializeFragment(content)
      const shell = document.createElement('div')
      shell.appendChild(fragment)
      inner = shell.innerHTML
    } catch {
      inner = '<p></p>'
    }
    const section = document.createElement('section')
    section.setAttribute('data-pagination-page', 'true')
    section.setAttribute('data-gov-section-id', band.sectionId || DEFAULT_SECTION_ID)
    section.innerHTML = inner || '<p></p>'
    holder.appendChild(section)
  }
  if (!bands.length) {
    const section = document.createElement('section')
    section.setAttribute('data-pagination-page', 'true')
    section.setAttribute('data-gov-section-id', DEFAULT_SECTION_ID)
    section.innerHTML = '<p></p>'
    holder.appendChild(section)
  }
  return holder.innerHTML
}

// ─────────────────────────── 插件 ───────────────────────────

export interface CollabPaginationStatsPayload {
  pageCount: number
  lineCount: number
  currentPage: number
  currentLine: number
  /** 每张纸顶边相对覆盖层宿主（.gov-tiptap-pages）的 px 位置：水印等
   *  依赖逐页定位的覆盖层用它替代 stride 假设 */
  sheetTops?: number[]
}

export interface CollabChromeCommit {
  zone: 'header' | 'footer'
  sectionId: string
  variant: 'first' | 'even' | 'normal'
  slot: 'left' | 'center' | 'right'
  text: string
}

export interface CollabPaginationOptions {
  /** 现读共享页面几何（宿主经 yjs 维护） */
  getLayout: () => PageLayout | undefined
  /** 纸张覆盖层挂载点（.gov-tiptap-pages 容器） */
  getOverlayHost: () => HTMLElement | null
  onStats?: (stats: CollabPaginationStatsPayload) => void
  /** 只读/加载中间态等场景可整体停用 */
  enabled?: () => boolean
  /**
   * 拖拽期冻结：图片缩放/行高拖拽的实时预览只改内联样式，但测量仍会被
   * ResizeObserver/事务触发——拖拽中重测会跨页搬移内容，拖拽会话随之中断
   * （图片瞬移下一页、松手尺寸漂移）。冻结期间 runMeasure 直接短路，
   * 松手提交事务时本标志已复位，自然恢复测量。与 paginationEngine.frozen 同源。
   */
  frozen?: () => boolean
  /** 页眉页脚就地编辑权限（只读票据/对比模式为 false） */
  canEditChrome?: () => boolean
  /** 就地编辑提交：宿主经 writePageChromeContent 写回共享 PageLayout */
  onChromeCommit?: (commit: CollabChromeCommit) => void
}

export interface CollabPaginationApi {
  schedule: () => void
  getBands: () => CollabPageBand[]
  destroy: () => void
}

interface WidgetSpec {
  pos: number
  height: number
  /** 断点位于表格行间：spacer 用真实 <tr> 渲染 */
  inTable?: boolean
  columns?: number
}

interface PluginValue {
  decorations: DecorationSet
}

const collabPaginationKey = new PluginKey<PluginValue>('collabPagination')
const MEASURE_DEBOUNCE_MS = 60
const SHEET_OVERLAY_CLASS = 'gov-collab-sheets'
const SPACER_CLASS = 'gov-collab-page-spacer'
let styleInjected = false

/** 覆盖层/间隔条样式：引擎自持（动态 DOM 进不了 Vue scoped 作用域），
 *  模块级单例注入一次，多编辑器实例共用。 */
function ensureStyles() {
  if (styleInjected || typeof document === 'undefined') return
  styleInjected = true
  const style = document.createElement('style')
  style.id = 'gov-collab-pagination-styles'
  style.textContent = `
.${SHEET_OVERLAY_CLASS} { position: absolute; top: 0; right: 0; bottom: 0; left: 0; pointer-events: none; z-index: 0; }
.gov-collab-sheet { position: absolute; left: 50%; transform: translateX(-50%); box-sizing: border-box; overflow: hidden; background: var(--color-surface); border: 1px solid var(--color-border); box-shadow: var(--shadow-sm); }
.${SPACER_CLASS} { display: block; width: 100%; pointer-events: none; user-select: none; }
.gov-collab-content, .${SHEET_OVERLAY_CLASS} { overflow-anchor: none; }
.gov-collab-chrome { position: absolute; display: flex; align-items: flex-end; box-sizing: border-box; min-height: 16px; pointer-events: auto; cursor: text; font-family: var(--font-sans, sans-serif); font-size: 12px; line-height: 1.5; color: var(--color-text-secondary); overflow: hidden; cursor: text; }
.gov-collab-chrome__slot { flex: 1 1 0; min-width: 0; min-height: 16px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gov-collab-chrome--header.has-rule { border-bottom: 1px solid var(--color-border); }
`
  document.head.appendChild(style)
}

/** 元素顶部相对指定祖先（offsetParent 链累加）的局部像素偏移：
 *  view.dom 的直接 offsetParent 受容器定位影响（is-flat 下编辑器包装层
 *  自带 position:relative），沿链累加才稳定等于相对覆盖层宿主的偏移。 */
function offsetTopWithin(el: HTMLElement, ancestor: HTMLElement): number {
  let top = 0
  let current: HTMLElement | null = el
  while (current && current !== ancestor) {
    top += current.offsetTop
    current = current.offsetParent as HTMLElement | null
  }
  return top
}

function makeSpacerEl(height: number) {
  const el = document.createElement('div')
  el.className = SPACER_CLASS
  el.style.height = `${height}px`
  el.setAttribute('aria-hidden', 'true')
  return el
}

/** 表格行界 spacer 使用真实行与列数，避免匿名行/多余列影响表格宽度。 */
function makeSpacerRowEl(height: number, columns: number) {
  const tr = document.createElement('tr')
  tr.className = SPACER_CLASS
  tr.style.display = 'table-row'
  tr.setAttribute('aria-hidden', 'true')
  const td = tr.insertCell()
  td.colSpan = columns
  td.style.height = `${height}px`
  td.style.border = 'none'
  td.style.padding = '0'
  td.style.lineHeight = '0'
  td.style.fontSize = '0'
  return tr
}

interface MeasureResult {
  plan: CollabBandPlan
  bands: CollabPageBand[]
  /** 断点处可测锚点与纯内容页首的偏移（包含文字的半行距）。 */
  anchorOffsets: number[]
  /** 每张纸顶边相对内容元素的坐标，与正文占位一起提交。 */
  sheetTopsRaw: number[]
  linesPerPage: number[][]
  lineCount: number
}

/** 收集顶层块序列（含块所属节、强制分页标记与几何盒）。 */
interface TopBlock {
  node: PMNode
  /** 块起始位置（pos..endPos 均为文档坐标） */
  pos: number
  endPos: number
  top: number
  bottom: number
  sectionId: string
  /** 本块是分页符/分页分节符：其后强制换页 */
  forcedBreak: boolean
  /** 本块是分节符/分页分节符：其后节号切换为 attrs.sectionId */
  switchesSection: boolean
  isTextblock: boolean
  subUnits?: PackBlock['subUnits']
  dom: HTMLElement
}

export function createCollabPaginationPlugin(options: CollabPaginationOptions): { plugin: Plugin<PluginValue>; api: CollabPaginationApi } {
  ensureStyles()
  let viewRef: EditorView | null = null
  let destroyed = false
  let resizeObserver: ResizeObserver | null = null
  let lastResult: MeasureResult | null = null
  let composing = false
  let committedSize = { width: 0, height: 0 }
  let renderedSheets = ''

  const isEnabled = () => !destroyed && Boolean(viewRef) && (options.enabled?.() ?? true)
  const isFrozen = () => options.frozen?.() ?? false

  function geometryOf(layout: PageLayout | undefined) {
    const geometry = layout?.sections?.[0]?.geometry
    const paper = resolvePaperDimensions(geometry?.widthMm ?? 210, geometry?.heightMm ?? 297, geometry?.orientation)
    const margins = geometry?.margins ?? { top: 25.4, right: 31.7, bottom: 25.4, left: 31.7 }
    return {
      pageWidth: mmToPxNumber(paper.widthMm),
      pageHeight: mmToPxNumber(paper.heightMm),
      margin: {
        top: mmToPxNumber(margins.top),
        right: mmToPxNumber(margins.right),
        bottom: mmToPxNumber(margins.bottom),
        left: mmToPxNumber(margins.left),
      },
      background: geometry?.background || '',
    }
  }

  /** 缩放归一系数：编辑区可能处于 UI 缩放（transform）下，rect 差值要除回
   *  局部像素再参与几何运算；覆盖层与内容同处一个被缩放容器，局部像素口径
   *  自洽。 */
  function contentFrame(view: EditorView) {
    const contentEl = view.dom as HTMLElement
    const rect = contentEl.getBoundingClientRect()
    const scale = rect.width / Math.max(1, contentEl.offsetWidth)
    return { contentEl, rect, scale }
  }

  function collectTopBlocks(view: EditorView, frame: ReturnType<typeof contentFrame>, corr: (y: number) => number): TopBlock[] {
    const blocks: TopBlock[] = []
    const { rect: rect0, scale } = frame
    let sectionId = DEFAULT_SECTION_ID
    view.state.doc.forEach((node, offset) => {
      const dom = view.nodeDOM(offset)
      if (!(dom instanceof HTMLElement)) return
      const box = dom.getBoundingClientRect()
      // top/bottom 一律修正为纯内容坐标（上一轮 spacer 只会把块往下推）
      const top = corr((box.top - rect0.top) / scale)
      const bottom = corr((box.bottom - rect0.top) / scale)
      const kind = node.type.name
      const isPageSectionBreak = kind === GovPageBreak.name && node.attrs.kind === 'page-section'
      // 表格行界子单元：doc 位置按行偏移计算，几何取各行 tr 的实测底边（修正帧）
      let subUnits: Array<{ pos: number; endPos: number; bottom: number }> | undefined
      let hasRowspan = false
      if (kind === 'table')
        node.descendants(cell => {
          if (Number(cell.attrs.rowspan) > 1) hasRowspan = true
        })
      // 插入占位行会消耗 rowspan，合并行表格保持整块回退，避免破坏单元格归属。
      if (kind === 'table' && !hasRowspan) {
        const table = dom.matches('table') ? dom : dom.querySelector('table')
        const rowRects = Array.from(table?.querySelectorAll(':scope > tbody > tr, :scope > tr') || [])
          .filter(tr => !tr.classList.contains(SPACER_CLASS))
          .map(tr => tr.getBoundingClientRect())
        if (rowRects.length > 1) {
          subUnits = []
          let childPos = offset + 1
          node.forEach((row, _offset, index) => {
            const rect = rowRects[index]
            if (rect) {
              subUnits!.push({
                pos: childPos,
                endPos: childPos + row.nodeSize,
                bottom: corr((rect.bottom - rect0.top) / scale),
              })
            }
            childPos += row.nodeSize
          })
          if (subUnits.length <= 1) subUnits = undefined
        }
      }
      blocks.push({
        node,
        pos: offset,
        endPos: offset + node.nodeSize,
        top,
        bottom,
        sectionId,
        forcedBreak: kind === GovPageBreak.name,
        switchesSection: kind === GovSectionBreak.name || isPageSectionBreak,
        isTextblock: node.isTextblock,
        subUnits,
        dom,
      })
      if (kind === GovSectionBreak.name || isPageSectionBreak) {
        const next = node.attrs.sectionId
        if (typeof next === 'string' && next) sectionId = next
      }
    })
    return blocks
  }

  /** 断点在段内时取续行文字顶部，在块/表格行之间时取下一块顶部。 */
  function anchorTop(view: EditorView, pos: number, frame: ReturnType<typeof contentFrame>): number {
    const $pos = view.state.doc.resolve(pos)
    const node = !$pos.parent.isTextblock ? view.nodeDOM(pos) : null
    const top = node instanceof HTMLElement ? node.getBoundingClientRect().top : view.coordsAtPos(pos, 1).top
    return (top - frame.rect.top) / frame.scale
  }

  /** 同步移除占位的几何影响后测量，在浏览器绘制前恢复。仅减 spacer 的高度
   * 无法消除它在段内产生的匿名行盒、半行距和段间距折叠变化。 */
  function measure(view: EditorView): MeasureResult | null {
    if (!isEnabled() || !(view.dom as HTMLElement).offsetHeight) return null
    const spacers = Array.from(view.dom.querySelectorAll<HTMLElement>(`.${SPACER_CLASS}`))
    const displays = spacers.map(el => el.style.display)
    const scrollPositions: Array<{ el: HTMLElement; top: number; left: number }> = []
    for (let el = view.dom.parentElement; el; el = el.parentElement) {
      if (el.scrollTop || el.scrollLeft) scrollPositions.push({ el, top: el.scrollTop, left: el.scrollLeft })
    }
    try {
      spacers.forEach(el => {
        el.style.display = 'none'
      })
      return measureContent(view)
    } finally {
      spacers.forEach((el, index) => {
        el.style.display = displays[index]!
      })
      // 临时缩短长文档会钳制底部滚动位置；恢复占位后同步还原，避免滚动跳回上页。
      scrollPositions.forEach(({ el, top, left }) => {
        el.scrollTop = top
        el.scrollLeft = left
      })
    }
  }

  function measureContent(view: EditorView): MeasureResult | null {
    const geo = geometryOf(options.getLayout())
    const frame = contentFrame(view)
    const { rect, scale } = frame
    const host = options.getOverlayHost()
    const gapValue = host ? Number.parseFloat(getComputedStyle(host).getPropertyValue('--page-gap')) : NaN
    const pageGap = Number.isFinite(gapValue) ? gapValue : 24
    const contentHeight = Math.max(40, geo.pageHeight - geo.margin.top - geo.margin.bottom)
    const blocks = collectTopBlocks(view, frame, y => y)
    if (!blocks.length) return null
    // 首段段前距属于正文，只消耗首页空间，不能传播成每一页的上边距。
    const paddingTop = Number.parseFloat(getComputedStyle(frame.contentEl).paddingTop)
    const firstContentTop = Number.isFinite(paddingTop) ? paddingTop : geo.margin.top
    const lineCache = new Map<HTMLElement, TextLine[]>()
    const packed = packPages({
      blocks: blocks.map(block => ({
        pos: block.pos,
        endPos: block.endPos,
        top: block.top,
        bottom: block.bottom,
        sectionId: block.sectionId,
        forcedBreak: block.forcedBreak,
        switchesSection: block.switchesSection,
        nextSectionId: (block.node.attrs.sectionId as string) || DEFAULT_SECTION_ID,
        canLineCut: block.isTextblock,
        subUnits: block.subUnits,
        dom: block.dom,
      })),
      firstContentTop,
      contentHeight,
      pageHeight: geo.pageHeight,
      pageGap,
      docEnd: view.state.doc.content.size,
      tryLineCut: (block, origin) => {
        let lines = lineCache.get(block.dom!)
        if (!lines) {
          const measured = collectTextLines(view, block.dom!, scale, rect.top).filter(line => line.pos >= block.pos + 1 && line.pos < block.endPos)
          // clientRect 是字形盒；分页使用行盒顶，续页首行才能保留与首页相同的半行距。
          const leading = measured.length ? Math.max(0, measured[0]!.top - block.top) : 0
          lines = measured.map(line => ({ ...line, top: line.top - leading, bottom: line.bottom - leading }))
          lineCache.set(block.dom!, lines)
        }
        return chooseLineCut(lines, block.bottom, origin, contentHeight)
      },
    })
    const bands = packed.bands
    const originsCorrected = packed.rawOrigins.slice(0, bands.length)
    const plan = computeBandPlan({
      // 文档末尾没有续页内容，不为末尾断点制造空纸张。
      boundaries: packed.boundaries.filter(boundary => boundary.pos < view.state.doc.content.size),
      firstContentTop,
      contentHeight,
      pageHeight: geo.pageHeight,
      marginTop: geo.margin.top,
      pageGap,
    })
    const topShift = plan.pageTops[0] ?? 0
    plan.pageTops = plan.pageTops.map(top => top - topShift)
    const allLines = collectTextLines(view, frame.contentEl, scale, rect.top, false)
    const linesPerPage = originsCorrected.map(() => [] as number[])
    for (const line of allLines) {
      let page = 0
      for (let i = 1; i < originsCorrected.length; i += 1) {
        if (originsCorrected[i]! < line.bottom - EPSILON) page = i
        else break
      }
      linesPerPage[page]!.push(line.bottom - originsCorrected[page]! + plan.contentTops[page]!)
    }
    const anchorOffsets = plan.breaks.map((boundary, index) => anchorTop(view, boundary.pos, frame) - originsCorrected[index + 1]!)
    return {
      plan,
      bands,
      anchorOffsets,
      sheetTopsRaw: plan.pageTops,
      linesPerPage,
      lineCount: allLines.length,
    }
  }

  /** 新占位挂载后校准正文锚点。先批量读取、再批量写入，累计扣除前方占位的
   * 修正量，避免每一页都强制重排。纸张和正文在同一微任务内一次提交。 */
  function alignSpacers(view: EditorView, result: MeasureResult) {
    const frame = contentFrame(view)
    const spacers = Array.from(view.dom.querySelectorAll<HTMLElement>(`.${SPACER_CLASS}`))
    const measurements = result.plan.breaks.map((boundary, index) => {
      const spacer = spacers[index]
      const box = spacer instanceof HTMLTableRowElement ? spacer.cells[0] : spacer
      return { top: anchorTop(view, boundary.pos, frame), box, height: Number.parseFloat(box?.style.height || '0') || 0 }
    })
    let shift = 0
    measurements.forEach((measurement, index) => {
      if (!measurement.box) return
      const target = result.plan.contentTops[index + 1]! + result.anchorOffsets[index]!
      const height = Math.max(0, measurement.height + target - measurement.top - shift)
      shift += height - measurement.height
      // 调整声明的高度，不能把 table-row 的折叠边框也写入 td.height，
      // 否则每个续页会再次累加半边框/边框宽度。
      if (Math.abs(height - measurement.height) > 0.01) measurement.box.style.height = `${height}px`
    })
  }

  function emitStats(view: EditorView, result: MeasureResult | null) {
    if (!options.onStats) return
    if (!result) {
      options.onStats({ pageCount: 1, lineCount: 0, currentPage: 1, currentLine: 1 })
      return
    }
    let currentPage = 1
    let currentLine = 1
    try {
      const coords = view.coordsAtPos(view.state.selection.head)
      const { rect, scale } = contentFrame(view)
      // 页归属按文档断点判断，避免用旧占位高度修正新光标坐标。
      let page = 0
      for (let i = 1; i < result.bands.length; i += 1) {
        if (view.state.selection.head >= result.bands[i]!.from) page = i
        else break
      }
      currentPage = page + 1
      const shiftedY = (coords.top - rect.top) / scale
      const lines = result.linesPerPage[page] || []
      currentLine = Math.max(1, lines.filter(bottom => bottom <= shiftedY + EPSILON).length)
    } catch {
      /* 选区不可视（挂载中间态）时保持默认 */
    }
    const host = options.getOverlayHost()
    const contentTopOffset = host ? offsetTopWithin(view.dom as HTMLElement, host) : 0
    options.onStats({
      pageCount: Math.max(1, result.plan.contentTops.length),
      lineCount: result.lineCount,
      currentPage,
      currentLine,
      sheetTops: result.sheetTopsRaw.map(top => Math.round(top + contentTopOffset)),
    })
  }

  function renderSheets(view: EditorView, result: MeasureResult | null) {
    const host = options.getOverlayHost()
    if (!host) return
    let overlay = host.querySelector<HTMLElement>(`:scope > .${SHEET_OVERLAY_CLASS}`)
    if (!overlay) {
      overlay = document.createElement('div')
      overlay.className = SHEET_OVERLAY_CLASS
      overlay.addEventListener('dblclick', event => {
        const target = event.target as HTMLElement | null
        // 点在条体（空槽位）上时回落到中槽，保证空白页眉/页脚也可双击编辑
        const cell = ((target && target.closest ? target.closest('.gov-collab-chrome__slot') : null) || (target && target.closest ? target.closest('.gov-collab-chrome')?.querySelector('.gov-collab-chrome__slot--center') : null)) as HTMLElement | null
        if (!(cell instanceof HTMLElement)) return
        const strip = cell.closest('.gov-collab-chrome') as HTMLElement | null
        if (!strip || !options.canEditChrome?.()) return
        // 进入就地编辑：该槽位可写，暂停重绘保护输入焦点
        container.dataset.editing = '1'
        cell.contentEditable = 'true'
        cell.focus()
      })
      overlay.addEventListener('focusout', event => {
        const cell = (event.target as HTMLElement | null)?.closest?.('.gov-collab-chrome__slot')
        if (!(cell instanceof HTMLElement) || cell.getAttribute('contenteditable') !== 'true') return
        cell.contentEditable = 'false'
        delete container.dataset.editing
        renderedSheets = ''
        const strip = cell.closest('.gov-collab-chrome') as HTMLElement | null
        if (!strip) return
        // 提交前剔除同槽的页码串（页码由 pageNumber 设置渲染，不属于正文内容）
        let text = (cell.innerText || '').replace(/\u00a0/g, ' ').trim()
        const numberText = strip.dataset.numberText || ''
        if (numberText && text.includes(numberText)) text = text.split(numberText).join(' ')
        text = text.replace(/\s+/g, ' ').trim()
        options.onChromeCommit?.({
          zone: (strip.dataset.zone as 'header' | 'footer') || 'footer',
          sectionId: strip.dataset.sectionId || DEFAULT_SECTION_ID,
          variant: (strip.dataset.variant as 'first' | 'even' | 'normal') || 'normal',
          slot: (cell.dataset.slot as 'left' | 'center' | 'right') || 'center',
          text,
        })
        schedule()
      })
      host.appendChild(overlay)
    }
    const container = overlay
    // 就地编辑期间不重绘（避免输入焦点被覆盖层重建打断）
    if (container.dataset.editing === '1') return
    if (!result) {
      container.replaceChildren()
      return
    }
    const layout = options.getLayout()
    const geo = geometryOf(layout)
    const signature = JSON.stringify([layout, result.sheetTopsRaw, result.bands.map(band => band.sectionId), offsetTopWithin(view.dom as HTMLElement, host)])
    if (signature === renderedSheets && container.childElementCount === result.plan.pageTops.length) return
    renderedSheets = signature
    const normalized = layout
    const contentTopOffset = offsetTopWithin(view.dom as HTMLElement, host)
    const sectionIds = result.bands.map(band => band.sectionId || DEFAULT_SECTION_ID)
    const numbers = getPageNumberValues(normalized, sectionIds)
    const margin = geo.margin

    const sheets: HTMLElement[] = []
    for (let i = 0; i < result.plan.pageTops.length; i += 1) {
      const sheet = document.createElement('div')
      sheet.className = 'gov-collab-sheet'
      sheet.setAttribute('aria-hidden', 'true')
      // 与本轮正文占位共用纸张位置，不读取上轮占位的底边。
      sheet.style.top = `${contentTopOffset + result.sheetTopsRaw[i]!}px`
      sheet.style.width = `${geo.pageWidth}px`
      sheet.style.height = `${geo.pageHeight}px`
      if (geo.background) sheet.style.background = geo.background

      // 页眉/页脚/页码：与打印稿同一槽位取值（resolvePageChromeSlots +
      // chromeSlotHtml），保证协同编辑区与打印所见一致
      const isFirstOfSection = i === 0 || sectionIds[i] !== sectionIds[i - 1]
      const slots = resolvePageChromeSlots(normalized, sectionIds[i] || DEFAULT_SECTION_ID, i, isFirstOfSection, numbers[i] || 1)
      for (const zone of ['header', 'footer'] as const) {
        const strip = document.createElement('div')
        strip.className = `gov-collab-chrome gov-collab-chrome--${zone}${zone === 'header' && slots.headerRule ? ' has-rule' : ''}`
        strip.dataset.zone = zone
        strip.dataset.sectionId = sectionIds[i] || DEFAULT_SECTION_ID
        strip.dataset.variant = slots.variant
        if (slots.number.enabled && slots.number.text) strip.dataset.numberText = slots.number.text
        const distance = mmToPxNumber(zone === 'header' ? slots.headerDistance : slots.footerDistance)
        if (zone === 'header') {
          strip.style.top = `${distance}px`
        } else {
          strip.style.bottom = `${distance}px`
        }
        strip.style.left = `${margin.left}px`
        strip.style.right = `${margin.right}px`
        for (const slot of ['left', 'center', 'right'] as const) {
          const cell = document.createElement('span')
          cell.className = `gov-collab-chrome__slot gov-collab-chrome__slot--${slot}`
          cell.style.textAlign = slot
          cell.dataset.slot = slot
          const html = chromeSlotHtml(slots, zone, slot)
          if (html) cell.innerHTML = html
          strip.appendChild(cell)
        }
        sheet.appendChild(strip)
      }
      sheets.push(sheet)
    }
    container.replaceChildren(...sheets)
  }

  function runMeasure() {
    const view = viewRef
    if (!view || destroyed || composing || view.composing || isFrozen()) return
    if (scheduleTimer) clearTimeout(scheduleTimer)
    scheduleTimer = null
    const result = measure(view)
    const widgets: WidgetSpec[] = result
      ? result.plan.breaks.map((boundary, index) => {
          const parent = view.state.doc.resolve(boundary.pos).parent
          const inTable = parent.type.name === 'table'
          let columns = 0
          if (inTable)
            parent.firstChild?.forEach(cell => {
              columns += Number(cell.attrs.colspan) || 1
            })
          return { pos: boundary.pos, height: result.plan.spacerHeights[index] || 0, inTable, columns }
        })
      : []
    const decorations = collabPaginationKey.getState(view.state)?.decorations.find() || []
    // 同时比较映射后的断点和高度；改纸型/边距时即使断点不变也需要更新。
    const unchanged =
      decorations.length === widgets.length &&
      widgets.every((widget, index) => {
        const decoration = decorations[index]!
        return decoration.from === widget.pos && decoration.spec.key === widgetKey(widget)
      })
    if (!unchanged) {
      view.dispatch(view.state.tr.setMeta(collabPaginationKey, { widgets }).setMeta('collabPageLayout', true).setMeta('addToHistory', false))
    }
    if (result) alignSpacers(view, result)
    // 只发布已经挂载并校准的布局，后续选择更新/打印也读取同一版本。
    lastResult = result
    renderSheets(view, result)
    emitStats(view, result)
    committedSize = { width: view.dom.offsetWidth, height: view.dom.offsetHeight }
  }

  function widgetKey(widget: WidgetSpec) {
    return `pb-${widget.pos}-${widget.height}-${widget.inTable ? `row${widget.columns}` : 'block'}`
  }

  let scheduleTimer: ReturnType<typeof setTimeout> | null = null
  function schedule() {
    if (destroyed) return
    if (scheduleTimer) clearTimeout(scheduleTimer)
    scheduleTimer = setTimeout(() => {
      scheduleTimer = null
      // 不经 requestAnimationFrame：隐藏页签/部分内嵌容器会无限冻结 rAF
      // （IAB 实测 800ms 不触发），导致测量永不执行；去抖已由本定时器承担
      runMeasure()
    }, MEASURE_DEBOUNCE_MS)
  }

  // 编辑触发通道：微任务内立即测量。回车/输入改变文档后若等防抖，会绘制出
  // 1~4 帧过期几何（下一页头部闪白/内容悬空）——微任务在 DOM 更新后、绘制前
  // 执行，测量+装饰派发+纸张重定位同批完成，单帧原子呈现。不依赖 rAF/RO
  // （两者在内嵌环境被冻结）。measureQueued 天然合帧，微任务内自终止。
  let measureQueued = false
  function requestMeasure() {
    if (measureQueued || destroyed) return
    measureQueued = true
    queueMicrotask(() => {
      measureQueued = false
      runMeasure()
    })
  }

  const plugin = new Plugin<PluginValue>({
    key: collabPaginationKey,
    state: {
      init: () => ({ decorations: DecorationSet.empty }),
      apply(tr, value) {
        const meta = tr.getMeta(collabPaginationKey) as { widgets?: WidgetSpec[] } | undefined
        if (meta && meta.widgets) {
          const decorations = DecorationSet.create(
            tr.doc,
            meta.widgets.map(widget =>
              Decoration.widget(widget.pos, () => (widget.inTable ? makeSpacerRowEl(widget.height, widget.columns || 1) : makeSpacerEl(widget.height)), {
                key: widgetKey(widget),
                // 占位在续页光标之前。正 side 会让 coordsAtPos 返回占位顶边，
                // 校准时误把整段页缝算进正文，且让键盘光标落在页缝中。
                side: -1,
                // spacer 只参与布局，不参与交互与选区
                ignoreSelection: true,
              }),
            ),
          )
          return { decorations }
        }
        if (tr.docChanged) return { decorations: value.decorations.map(tr.mapping, tr.doc) }
        return value
      },
    },
    props: {
      // 装饰存放在本插件 state（经 meta 事务更新）；EditorState 本身没有
      // decorations 字段，必须经 PluginKey 取回
      decorations: state => collabPaginationKey.getState(state)?.decorations ?? DecorationSet.empty,
      handleDOMEvents: {
        compositionstart: () => {
          composing = true
          return false
        },
        compositionend: () => {
          composing = false
          // PM 在事件处理结束后排队提交组合文本；再排一次微任务使测量位于
          // 该提交之后、下一次绘制之前，避免结束输入后仍闪现几帧旧分页。
          queueMicrotask(requestMeasure)
          return false
        },
      },
    },
    view(view) {
      // PM 增删其他插件时会重建全部 plugin view；同一个分页插件必须可重新挂载。
      destroyed = false
      renderedSheets = ''
      viewRef = view
      view.dom.classList.add('gov-collab-content')
      if (typeof ResizeObserver !== 'undefined') {
        resizeObserver = new ResizeObserver(() => {
          // 忽略本次分页自身产生的高度变化，正文图片/宽度变化仍触发重新测量。
          if (view.dom.offsetWidth !== committedSize.width || view.dom.offsetHeight !== committedSize.height) schedule()
        })
        resizeObserver.observe(view.dom)
      }
      window.addEventListener('resize', schedule)
      document.fonts?.addEventListener('loadingdone', schedule)
      void document.fonts?.ready.then(() => schedule()).catch(() => {})
      requestMeasure()
      return {
        update(nextView, prevState) {
          const nextState = nextView.state
          if (!prevState.doc.eq(nextState.doc)) {
            requestMeasure()
            return
          }
          if (!prevState.selection.eq(nextState.selection)) {
            // 光标跨页移动：只补发光标口径统计，不重测布局
            emitStats(nextView, lastResult)
          }
        },
        destroy() {
          window.removeEventListener('resize', schedule)
          document.fonts?.removeEventListener('loadingdone', schedule)
          view.dom.classList.remove('gov-collab-content')
          destroyed = true
          if (scheduleTimer) clearTimeout(scheduleTimer)
          options.getOverlayHost()?.querySelector(`:scope > .${SHEET_OVERLAY_CLASS}`)?.remove()
          resizeObserver?.disconnect()
          resizeObserver = null
          viewRef = null
        },
      }
    },
  })

  const api: CollabPaginationApi = {
    schedule,
    getBands: () => lastResult?.bands || [],
    destroy() {
      destroyed = true
      if (scheduleTimer) clearTimeout(scheduleTimer)
      const view = viewRef
      const host = options.getOverlayHost()
      if (host) host.querySelector(`:scope > .${SHEET_OVERLAY_CLASS}`)?.remove()
      if (view) view.dom.querySelector(`.${SHEET_OVERLAY_CLASS}`)?.remove()
      viewRef = null
    },
  }

  return { plugin, api }
}
