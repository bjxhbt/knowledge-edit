import { DEFAULT_MARGINS } from '../components/editor/pageMargins'

export type PageTextAlign = 'left' | 'center' | 'right'
export type PageNumberPosition = 'header-center' | 'header-outside' | 'footer-center' | 'footer-outside'
export type PageNumberFormat = 'arabic' | 'circle' | 'dash' | 'chinese' | 'upper-roman' | 'lower-roman'
export type PageNumberMode = 'restart' | 'continue'
export type PageOrientation = 'portrait' | 'landscape'
export type PageTextDirection = 'horizontal' | 'vertical'

/** 节几何：每节独立的纸张/边距/分栏/文字方向/背景（导入按 docx 节还原，
 *  编辑器按节渲染页面、导出按节写回 pgSz/pgMar/w:cols/textDirection）。 */
export interface PageSectionGeometry {
  /** 纸张规格标识（A4/B5/Letter/A3/custom），宽高以 mm 为准 */
  size: string
  widthMm: number
  heightMm: number
  orientation: PageOrientation
  /** 页边距 mm：上右下左 */
  margins: { top: number; right: number; bottom: number; left: number }
  /** 分栏数 1-3 */
  columns: number
  textDirection: PageTextDirection
  /** 页面背景色（空串 = 默认白） */
  background: string
}

export interface PageHeaderFooterSetting {
  content: string
  alignment: PageTextAlign
  /** 受限富文本（白名单标签：b/strong/i/em/u/span[style]/img[src]），
   *  主要来自 DOCX 导入的页眉页脚内联格式；用户在编辑器里双击改写后
   *  降级回纯文本（html 置空），渲染时以 html 优先、content 兜底。 */
  html?: string
}

export interface PageNumberSetting {
  enabled: boolean
  position: PageNumberPosition
  mode: PageNumberMode
  startAt: number
  format: PageNumberFormat
  showDash: boolean
}

export interface PageSectionLayout {
  id: string
  name: string
  linkedToPrevious: boolean
  differentFirstPage: boolean
  differentOddEven: boolean
  header: PageHeaderFooterSetting
  firstHeader: PageHeaderFooterSetting
  evenHeader: PageHeaderFooterSetting
  footer: PageHeaderFooterSetting
  firstFooter: PageHeaderFooterSetting
  evenFooter: PageHeaderFooterSetting
  showHeaderRule: boolean
  headerDistance: number
  footerDistance: number
  pageNumber: PageNumberSetting
  geometry: PageSectionGeometry
}

export interface PageLayout {
  version: 1
  sections: PageSectionLayout[]
}

export const DEFAULT_SECTION_ID = 'section-1'

function headerFooter(content = '', alignment: PageTextAlign = 'left'): PageHeaderFooterSetting {
  return { content, alignment }
}

function pageNumber(): PageNumberSetting {
  return {
    enabled: false,
    position: 'footer-outside',
    mode: 'restart',
    startAt: 1,
    format: 'arabic',
    showDash: true,
  }
}

/** 默认节几何：A4 纵向 + WPS 默认边距（上下 2.54cm 左右 3.17cm；边距唯一源 pageMargins.ts，pageMargins 无任何依赖，无循环）。 */
export function createDefaultSectionGeometry(): PageSectionGeometry {
  return {
    size: 'A4',
    widthMm: PAGE_SIZE_PRESETS.A4.widthMm,
    heightMm: PAGE_SIZE_PRESETS.A4.heightMm,
    orientation: 'portrait',
    margins: { ...DEFAULT_MARGINS },
    columns: 1,
    textDirection: 'horizontal',
    background: '',
  }
}

/** 纸张规格预设（mm）：页面设置 UI、打印缺省、导入归一化共用。 */
export const PAGE_SIZE_PRESETS: Record<string, { widthMm: number; heightMm: number }> = {
  A4: { widthMm: 210, heightMm: 297 },
  B5: { widthMm: 176, heightMm: 250 },
  Letter: { widthMm: 215.9, heightMm: 279.4 },
  A3: { widthMm: 297, heightMm: 420 },
}

/** mm → px 换算系数（96dpi CSS 像素，1mm ≈ 3.7795px）。 */
export const MM_TO_PX = 3.7795

/** mm → px（取整像素）。编辑器 CSS 变量与版心宽估算共用，保证同一口径。 */
export function mmToPxNumber(mm: number): number {
  return Math.round(mm * MM_TO_PX)
}

/** 横向纸张交换宽高（纵向原样返回）。纸张样式、节 CSS、打印三处共用。 */
export function resolvePaperDimensions(widthMm: number, heightMm: number, orientation?: string): { widthMm: number; heightMm: number } {
  return orientation === 'landscape' ? { widthMm: Math.max(widthMm, heightMm), heightMm: Math.min(widthMm, heightMm) } : { widthMm, heightMm }
}

export function pageGeometryForSize(size: string): PageSectionGeometry {
  const preset = PAGE_SIZE_PRESETS[size] || PAGE_SIZE_PRESETS.A4
  const base = createDefaultSectionGeometry()
  return { ...base, size: PAGE_SIZE_PRESETS[size] ? size : 'A4', widthMm: preset.widthMm, heightMm: preset.heightMm }
}

function normalizeGeometry(value: unknown, fallback: PageSectionGeometry): PageSectionGeometry {
  const source = value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
  const rawMargins = source.margins && typeof source.margins === 'object' ? (source.margins as Record<string, unknown>) : {}
  const margins = {
    top: asNumber(rawMargins.top, fallback.margins.top, 0),
    right: asNumber(rawMargins.right, fallback.margins.right, 0),
    bottom: asNumber(rawMargins.bottom, fallback.margins.bottom, 0),
    left: asNumber(rawMargins.left, fallback.margins.left, 0),
  }
  const orientation = source.orientation === 'landscape' ? 'landscape' : 'portrait'
  const textDirection = source.textDirection === 'vertical' ? 'vertical' : 'horizontal'
  const columns = Math.min(3, Math.max(1, Math.round(asNumber(source.columns, fallback.columns, 1))))
  const background = typeof source.background === 'string' ? source.background : fallback.background
  const widthMm = Math.max(50, asNumber(source.widthMm, fallback.widthMm, 50))
  const heightMm = Math.max(50, asNumber(source.heightMm, fallback.heightMm, 50))
  const size = asText(source.size, fallback.size) || 'A4'
  return { size, widthMm, heightMm, orientation, margins, columns, textDirection, background }
}

export function createDefaultPageSection(id = DEFAULT_SECTION_ID, name = '第 1 节'): PageSectionLayout {
  return {
    id,
    name,
    linkedToPrevious: false,
    differentFirstPage: false,
    differentOddEven: false,
    header: headerFooter('', 'center'),
    firstHeader: headerFooter('', 'center'),
    evenHeader: headerFooter('', 'center'),
    footer: headerFooter('', 'center'),
    firstFooter: headerFooter('', 'center'),
    evenFooter: headerFooter('', 'center'),
    // 默认不带页眉横线和页码——用户在设置面板或页眉区开启后才出现
    showHeaderRule: false,
    headerDistance: 15,
    footerDistance: 15,
    pageNumber: pageNumber(),
    geometry: createDefaultSectionGeometry(),
  }
}

export function createDefaultPageLayout(): PageLayout {
  return { version: 1, sections: [createDefaultPageSection()] }
}

function asText(value: unknown, fallback = '') {
  return typeof value === 'string' ? value : fallback
}

function asBool(value: unknown, fallback: boolean) {
  return typeof value === 'boolean' ? value : fallback
}

function asNumber(value: unknown, fallback: number, min = 0) {
  const parsed = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(parsed) ? Math.max(min, parsed) : fallback
}

function normalizeAlign(value: unknown, fallback: PageTextAlign): PageTextAlign {
  return value === 'left' || value === 'center' || value === 'right' ? value : fallback
}

function normalizeHeaderFooter(value: unknown, fallback: PageHeaderFooterSetting): PageHeaderFooterSetting {
  const source = value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
  const html = typeof source.html === 'string' && source.html ? source.html : ''
  return {
    content: asText(source.content, fallback.content),
    alignment: normalizeAlign(source.alignment, fallback.alignment),
    ...(html ? { html } : {}),
  }
}

function normalizePageNumber(value: unknown, fallback: PageNumberSetting): PageNumberSetting {
  const source = value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
  const position = source.position
  const format = source.format
  const mode = source.mode
  return {
    enabled: asBool(source.enabled, fallback.enabled),
    position: position === 'header-center' || position === 'header-outside' || position === 'footer-center' || position === 'footer-outside' ? position : fallback.position,
    mode: mode === 'restart' || mode === 'continue' ? mode : fallback.mode,
    startAt: Math.max(1, Math.round(asNumber(source.startAt, fallback.startAt, 1))),
    format: format === 'arabic' || format === 'circle' || format === 'dash' || format === 'chinese' || format === 'upper-roman' || format === 'lower-roman' ? format : fallback.format,
    showDash: asBool(source.showDash, fallback.showDash),
  }
}

function normalizeSection(value: unknown, index: number): PageSectionLayout {
  const source = value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
  const fallback = createDefaultPageSection(`section-${index + 1}`, `第 ${index + 1} 节`)
  const id = asText(source.id, fallback.id).trim() || fallback.id
  const name = asText(source.name, fallback.name).trim() || fallback.name
  return {
    id,
    name,
    linkedToPrevious: asBool(source.linkedToPrevious, fallback.linkedToPrevious),
    differentFirstPage: asBool(source.differentFirstPage, fallback.differentFirstPage),
    differentOddEven: asBool(source.differentOddEven, fallback.differentOddEven),
    header: normalizeHeaderFooter(source.header, fallback.header),
    firstHeader: normalizeHeaderFooter(source.firstHeader, fallback.firstHeader),
    evenHeader: normalizeHeaderFooter(source.evenHeader, fallback.evenHeader),
    footer: normalizeHeaderFooter(source.footer, fallback.footer),
    firstFooter: normalizeHeaderFooter(source.firstFooter, fallback.firstFooter),
    evenFooter: normalizeHeaderFooter(source.evenFooter, fallback.evenFooter),
    showHeaderRule: asBool(source.showHeaderRule, fallback.showHeaderRule),
    headerDistance: asNumber(source.headerDistance, fallback.headerDistance, 0),
    footerDistance: asNumber(source.footerDistance, fallback.footerDistance, 0),
    pageNumber: normalizePageNumber(source.pageNumber, fallback.pageNumber),
    geometry: normalizeGeometry(source.geometry, fallback.geometry),
  }
}

/** Normalize metadata from older documents while keeping the model versioned. */
export function normalizePageLayout(value?: unknown): PageLayout {
  const source = value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
  const rawSections = Array.isArray(source.sections) ? source.sections : []
  const sections: PageSectionLayout[] = []
  const ids = new Set<string>()
  rawSections.forEach((item, index) => {
    const section = normalizeSection(item, index)
    if (ids.has(section.id)) return
    ids.add(section.id)
    sections.push(section)
  })
  if (!sections.length) sections.push(createDefaultPageSection())
  return { version: 1, sections }
}

export function clonePageLayout(value?: PageLayout): PageLayout {
  return normalizePageLayout(value)
}

export function ensurePageSection(value: PageLayout | undefined, id: string): PageLayout {
  const layout = clonePageLayout(value)
  if (!id || layout.sections.some(section => section.id === id)) return layout
  const section = createDefaultPageSection(id, `第 ${layout.sections.length + 1} 节`)
  section.linkedToPrevious = true
  section.pageNumber.mode = 'continue'
  layout.sections.push(section)
  return layout
}

function sectionIndex(layout: PageLayout, id: string) {
  const index = layout.sections.findIndex(section => section.id === id)
  return index >= 0 ? index : 0
}

/** Resolve “同前节” without mutating the stored section configuration. */
export function resolvePageSection(value: PageLayout | undefined, id: string): PageSectionLayout {
  const layout = normalizePageLayout(value)
  let index = sectionIndex(layout, id)
  let section = layout.sections[index]
  const visited = new Set<number>()
  while (section.linkedToPrevious && index > 0 && !visited.has(index)) {
    visited.add(index)
    index -= 1
    section = layout.sections[index]
  }
  return section
}

/**
 * 页眉页脚渲染用的完整解析：内容沿“同前节”链继承，但页码域（编号方式/起始值/
 * 格式/位置）始终取本节自身配置——Word 中 pgNumType 是节独立属性，链接页眉
 * 页脚不会连同页码一起继承（新节默认“续前节”，改起来也要在本节上改）。
 */
export function resolvePageSectionChrome(value: PageLayout | undefined, id: string): PageSectionLayout {
  const layout = normalizePageLayout(value)
  const index = sectionIndex(layout, id)
  const own = layout.sections[index]!
  const resolved = resolvePageSection(layout, id)
  return resolved === own ? own : { ...resolved, pageNumber: own.pageNumber }
}

function toRoman(value: number) {
  const pairs: Array<[number, string]> = [
    [1000, 'M'],
    [900, 'CM'],
    [500, 'D'],
    [400, 'CD'],
    [100, 'C'],
    [90, 'XC'],
    [50, 'L'],
    [40, 'XL'],
    [10, 'X'],
    [9, 'IX'],
    [5, 'V'],
    [4, 'IV'],
    [1, 'I'],
  ]
  let rest = Math.max(1, Math.floor(value))
  let result = ''
  for (const [unit, symbol] of pairs) {
    while (rest >= unit) {
      result += symbol
      rest -= unit
    }
  }
  return result
}

function toChinese(value: number): string {
  const digits = ['零', '一', '二', '三', '四', '五', '六', '七', '八', '九']
  const n = Math.max(1, Math.floor(value))
  if (n < 10) return digits[n]
  if (n < 20) return `十${n % 10 ? digits[n % 10] : ''}`
  if (n < 100) return `${digits[Math.floor(n / 10)]}十${n % 10 ? digits[n % 10] : ''}`
  if (n < 1000) return `${digits[Math.floor(n / 100)]}百${n % 100 >= 10 ? toChinese(n % 100) : n % 100 ? `零${digits[n % 100]}` : ''}`
  return String(n)
}

/** 带圈数字 ①~⑳（Unicode Enclosed Alphanumerics；更大页码回落括号形式） */
const CIRCLED_DIGITS = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'

export function formatPageNumber(value: number, format: PageNumberFormat) {
  const n = Math.max(1, Math.floor(value))
  if (format === 'chinese') return toChinese(n)
  if (format === 'upper-roman') return toRoman(n)
  if (format === 'lower-roman') return toRoman(n).toLowerCase()
  if (format === 'circle') return n <= CIRCLED_DIGITS.length ? (CIRCLED_DIGITS[n - 1] ?? String(n)) : `(${n})`
  if (format === 'dash') return `-${n}-`
  return String(n)
}

export function getPageNumberValues(value: PageLayout | undefined, sectionIds: string[]) {
  const layout = normalizePageLayout(value)
  const values: number[] = []
  let previousValue = 0
  let previousSectionId = ''
  sectionIds.forEach((sectionId, index) => {
    const section = resolvePageSectionChrome(layout, sectionId || DEFAULT_SECTION_ID)
    const isFirstPageOfSection = index === 0 || sectionId !== previousSectionId
    const number = isFirstPageOfSection ? (section.pageNumber.mode === 'continue' && index > 0 ? previousValue + 1 : section.pageNumber.startAt) : previousValue + 1
    values.push(number)
    previousValue = number
    previousSectionId = sectionId
  })
  return values
}

// ============================================================================
// 三槽位页眉页脚模型：文字与页码独立定位（对齐 WPS）。
// 编辑区覆盖层、设置面板预览与打印稿共用 resolvePageChromeSlots /
// chromeSlotText，三端所见一致。
// ============================================================================

export interface PageChromeZoneSlots {
  /** 本区域实际使用的对齐（文字槽） */
  text: string
  /** 受限富文本（存在时渲染优先于 text） */
  html: string
  align: PageTextAlign
}

export interface PageChromeSlots {
  sectionId: string
  /** 展示变体：首页不同 / 偶数页不同 / 常规 */
  variant: 'first' | 'even' | 'normal'
  header: PageChromeZoneSlots
  footer: PageChromeZoneSlots
  /** 页码独立槽：zone 决定在页眉还是页脚，align 为独立对齐方向 */
  number: { enabled: boolean; text: string; zone: 'header' | 'footer'; align: PageTextAlign }
  headerRule: boolean
  headerDistance: number
  footerDistance: number
}

function zoneSlots(setting: PageHeaderFooterSetting): PageChromeZoneSlots {
  return { text: setting.content, html: setting.html ? sanitizeChromeHtml(setting.html) : '', align: setting.alignment }
}

/**
 * 页眉页脚受限 HTML 白名单过滤：允许 b/strong/i/em/u、span[style 中
 * color/font-size/font-family/vertical-align]、br；其余标签剥壳留文字。
 * metadata 可能被外部写入，渲染/打印注入前必须过此关（防 XSS）。
 */
export function sanitizeChromeHtml(input: string): string {
  if (!input || typeof window === 'undefined') return ''
  const allowed = new Set(['B', 'STRONG', 'I', 'EM', 'U', 'BR'])
  const allowedStyle = new Set(['color', 'font-size', 'font-family', 'font-weight', 'font-style', 'vertical-align'])
  const root = document.createElement('div')
  root.innerHTML = input
  const walk = (node: Element): Node | null => {
    const children = Array.from(node.childNodes).map(child => {
      if (child.nodeType === 3) return document.createTextNode(child.nodeValue || '')
      if (child.nodeType !== 1) return null
      return walk(child as Element)
    })
    const tag = node.tagName
    const fragment = document.createDocumentFragment()
    children.forEach(child => child && fragment.appendChild(child))
    if (allowed.has(tag)) {
      const wrap = document.createElement(tag === 'STRONG' ? 'b' : tag === 'EM' ? 'i' : tag.toLowerCase())
      wrap.appendChild(fragment)
      return wrap
    }
    if (tag === 'SPAN') {
      const wrap = document.createElement('span')
      const style = node.getAttribute('style') || ''
      const kept = style
        .split(';')
        .map(part => part.trim())
        .filter(part => {
          const key = part.split(':')[0]?.trim().toLowerCase()
          return key && allowedStyle.has(key)
        })
        .join('; ')
      if (kept) wrap.setAttribute('style', kept)
      wrap.appendChild(fragment)
      return wrap
    }
    return fragment
  }
  const cleaned = walk(root)
  const holder = document.createElement('div')
  if (cleaned) holder.appendChild(cleaned)
  return holder.innerHTML
}

export function resolvePageChromeSlots(value: PageLayout | undefined, sectionId: string, pageIndex: number, isFirstPageOfSection: boolean, pageNumberValue: number): PageChromeSlots {
  const layout = normalizePageLayout(value)
  const section = resolvePageSectionChrome(layout, sectionId || DEFAULT_SECTION_ID)
  const evenPage = (pageIndex + 1) % 2 === 0
  const variant: PageChromeSlots['variant'] = isFirstPageOfSection && section.differentFirstPage ? 'first' : section.differentOddEven && evenPage ? 'even' : 'normal'
  const header = variant === 'first' ? section.firstHeader : variant === 'even' ? section.evenHeader : section.header
  const footer = variant === 'first' ? section.firstFooter : variant === 'even' ? section.evenFooter : section.footer
  const pagePosition = section.pageNumber.position
  const inHeader = pagePosition.startsWith('header')
  const outside = pagePosition.endsWith('outside')
  const numberAlign: PageTextAlign = outside ? (evenPage ? 'left' : 'right') : 'center'
  return {
    sectionId: sectionId || DEFAULT_SECTION_ID,
    variant,
    header: zoneSlots(header),
    footer: zoneSlots(footer),
    number: {
      enabled: section.pageNumber.enabled,
      text: section.pageNumber.enabled ? (section.pageNumber.showDash ? `— ${formatPageNumber(pageNumberValue, section.pageNumber.format)} —` : formatPageNumber(pageNumberValue, section.pageNumber.format)) : '',
      zone: inHeader ? 'header' : 'footer',
      align: numberAlign,
    },
    // 页眉下边线是独立版式设置：即使页眉为空，只要开启就应渲染（编辑区与打印一致）。
    headerRule: section.showHeaderRule,
    headerDistance: section.headerDistance,
    footerDistance: section.footerDistance,
  }
}

/** 把某节的页眉/页脚内容写入指定变体；目标节处于「同前节」时自动断链（WPS 语义）。
 *  html 为受限富文本（工具栏格式化页眉后提交），空串清除富文本标记。 */
export function writePageChromeContent(value: PageLayout | undefined, sectionId: string, variant: PageChromeSlots['variant'], zone: 'header' | 'footer', content: string, html = ''): { layout: PageLayout; unlinked: boolean } {
  let layout = clonePageLayout(value)
  if (sectionId && !layout.sections.some(section => section.id === sectionId)) {
    layout = ensurePageSection(layout, sectionId)
  }
  const index = layout.sections.findIndex(section => section.id === sectionId)
  if (index < 0) return { layout, unlinked: false }
  const section = layout.sections[index]!
  let unlinked = false
  let target = section
  if (section.linkedToPrevious && index > 0) {
    // 断链时先把当前展示（继承自前节）的内容快照为本节own值，用户看到什么就改什么
    const resolved = resolvePageSection(layout, sectionId)
    target = {
      ...section,
      linkedToPrevious: false,
      header: { ...resolved.header },
      firstHeader: { ...resolved.firstHeader },
      evenHeader: { ...resolved.evenHeader },
      footer: { ...resolved.footer },
      firstFooter: { ...resolved.firstFooter },
      evenFooter: { ...resolved.evenFooter },
      showHeaderRule: resolved.showHeaderRule,
      headerDistance: resolved.headerDistance,
      footerDistance: resolved.footerDistance,
    }
    unlinked = true
  }
  const key = zone === 'header' ? (variant === 'first' ? 'firstHeader' : variant === 'even' ? 'evenHeader' : 'header') : variant === 'first' ? 'firstFooter' : variant === 'even' ? 'evenFooter' : 'footer'
  const setting = target[key] as PageHeaderFooterSetting
  // 提交带 html：保留工具栏格式化的富文本；纯文本编辑传空即清除
  layout.sections[index] = { ...target, [key]: { content, alignment: setting.alignment, ...(html ? { html } : {}) } }
  return { layout, unlinked }
}

/** 分节符删除后回收节配置，避免面板下拉残留永不使用的节。第一节（默认节）不可删除。 */
export function removePageSection(value: PageLayout | undefined, sectionId: string): PageLayout {
  const layout = clonePageLayout(value)
  const index = layout.sections.findIndex(section => section.id === sectionId)
  if (index <= 0) return layout
  layout.sections.splice(index, 1)
  return layout
}

/**
 * 三端共用的槽位取值：编辑区覆盖层、设置面板预览、打印稿都从这里取某一槽
 * （左/中/右）应显示的文字。内容与页码落在同一槽时用全角空格连接。
 */
export function chromeSlotText(slots: Pick<PageChromeSlots, 'header' | 'footer' | 'number'>, zone: 'header' | 'footer', slot: 'left' | 'center' | 'right'): string {
  const setting = zone === 'header' ? slots.header : slots.footer
  const parts: string[] = []
  if (setting.align === slot && setting.text.trim()) parts.push(setting.text.trim())
  if (slots.number.enabled && slots.number.text && slots.number.zone === zone && slots.number.align === slot) {
    parts.push(slots.number.text)
  }
  return parts.join('　')
}

/** 把页眉页脚槽位中的纯文本部分做 HTML 转义后拼接（与富文本 innerHTML 混排） */
export function escapeChromeText(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

/**
 * 三端共用的槽位 HTML：受限富文本优先，纯文本部分只保留页码（避免同槽重复），
 * 两者以全角空格连接，纯文本段做 HTML 转义。编辑区覆盖层、打印稿装饰共用。
 */
export function chromeSlotHtml(slots: Pick<PageChromeSlots, 'header' | 'footer' | 'number'>, zone: 'header' | 'footer', slot: 'left' | 'center' | 'right'): string {
  const setting = zone === 'header' ? slots.header : slots.footer
  const rich = setting.align === slot && setting.html ? setting.html : ''
  let plain = chromeSlotText(slots, zone, slot)
  if (rich) {
    // 富文本已承载内容文字，纯文本部分只保留页码
    plain = slots.number.enabled && slots.number.zone === zone && slots.number.align === slot ? slots.number.text : ''
  }
  const escaped = plain ? escapeChromeText(plain) : ''
  return `${rich}${rich && escaped ? '　' : ''}${escaped}`
}

/** Inject real header/footer slot elements into a serialized pagination draft for printing (no editor DOM involved). */
export function decoratePagedHtml(html: string, value?: PageLayout) {
  if (typeof document === 'undefined') return html
  const container = document.createElement('div')
  container.innerHTML = html || ''
  const pages = Array.from(container.querySelectorAll('section[data-pagination-page]'))
  const sectionIds = pages.map(page => page.getAttribute('data-gov-section-id') || DEFAULT_SECTION_ID)
  const numbers = getPageNumberValues(value, sectionIds)
  pages.forEach((page, index) => {
    const isFirst = index === 0 || sectionIds[index] !== sectionIds[index - 1]
    const slots = resolvePageChromeSlots(value, sectionIds[index] || DEFAULT_SECTION_ID, index, isFirst, numbers[index] || 1)
    const header = document.createElement('div')
    header.className = `gov-print-chrome gov-print-chrome--header${slots.headerRule ? ' has-rule' : ''}`
    header.style.setProperty('--gov-chrome-distance', `${slots.headerDistance}mm`)
    const footer = document.createElement('div')
    footer.className = 'gov-print-chrome gov-print-chrome--footer'
    footer.style.setProperty('--gov-chrome-distance', `${slots.footerDistance}mm`)
    for (const slot of ['left', 'center', 'right'] as const) {
      for (const [zone, parent] of [
        ['header', header],
        ['footer', footer],
      ] as const) {
        const span = document.createElement('span')
        span.className = `gov-print-chrome__slot gov-print-chrome__slot--${slot}`
        const html = chromeSlotHtml(slots, zone, slot)
        if (html) span.innerHTML = html
        parent.appendChild(span)
      }
    }
    page.insertBefore(header, page.firstChild)
    page.appendChild(footer)
  })
  return container.innerHTML
}
