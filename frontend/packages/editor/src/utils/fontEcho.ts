/**
 * 公文编辑器字体/颜色/符号预设与选区回显工具（统一出口）。
 *
 * 编辑器字体/字号/行距等 UI 常量与归一化工具（历史上多处各自维护，
 * 一份相同常量与 normalize 函数，收敛到此；预设值调整后三端 UI 同步生效。
 */

export interface FontOption {
  name: string
  value: string
}

export const FONT_FAMILIES: FontOption[] = [
  { name: '长城小标宋体A', value: '长城小标宋体A' },
  { name: '方正小标宋简体', value: '方正小标宋简体' },
  { name: '仿宋_GB2312', value: '仿宋_GB2312' },
  { name: '黑体', value: '黑体' },
  { name: '楷体_GB2312', value: '楷体_GB2312' },
  { name: '华文中宋', value: '华文中宋' },
  { name: '隶书', value: '隶书' },
  { name: '幼圆', value: '幼圆' },
  { name: '宋体', value: '宋体' },
  { name: '微软雅黑', value: '微软雅黑' },
  { name: '等线', value: '等线' },
  { name: 'Times New Roman', value: 'Times New Roman' },
]

// 与格式排版面板 FONT_SIZE_OPTIONS（formatTemplate.ts）同源同量：19 档，
// 8~42pt 升序（A⁺/A⁻ 步进按数组序号走，勿改为降序）。此前只配到 12pt，
// 小于 12pt 的正文选区回显匹配不到预设，工具栏字号恒显示占位符。
export const FONT_SIZES: FontOption[] = [
  { name: '8pt', value: '8pt' },
  { name: '小五(9pt)', value: '9pt' },
  { name: '10pt', value: '10pt' },
  { name: '五号(10.5pt)', value: '10.5pt' },
  { name: '11pt', value: '11pt' },
  { name: '小四(12pt)', value: '12pt' },
  { name: '13pt', value: '13pt' },
  { name: '四号(14pt)', value: '14pt' },
  { name: '小三(15pt)', value: '15pt' },
  { name: '三号(16pt)', value: '16pt' },
  { name: '小二(18pt)', value: '18pt' },
  { name: '20pt', value: '20pt' },
  { name: '二号(22pt)', value: '22pt' },
  { name: '小一(24pt)', value: '24pt' },
  { name: '一号(26pt)', value: '26pt' },
  { name: '28pt', value: '28pt' },
  { name: '30pt', value: '30pt' },
  { name: '小初(36pt)', value: '36pt' },
  { name: '初号(42pt)', value: '42pt' },
]

export const LINE_HEIGHTS: FontOption[] = [
  { name: '固定值 28pt', value: '28pt' },
  { name: '1.5 倍', value: '1.5' },
  { name: '单倍行距', value: '1' },
  { name: '1.75 倍', value: '1.75' },
  { name: '2 倍', value: '2' },
]

export const HEADINGS: FontOption[] = [
  { name: '正文标题', value: 'h1' },
  { name: '一级标题', value: 'h2' },
  { name: '二级标题', value: 'h3' },
  { name: '三级标题', value: 'h4' },
  { name: '四级标题', value: 'h5' },
]

/** 字体别名 → 标准名（HTML 粘贴 / DOCX 导入 / 面板字体栈计算样式常见形式） */
/** 排版面板用 CSS 字体栈权威表（formatTemplate.FONT_OPTIONS 从此派生）。
 *  工具栏下拉用 FONT_FAMILIES 的名字；需要 CSS 栈的入口按名字查此表。 */
export const FONT_FAMILY_STACKS: Record<string, string> = {
  仿宋_GB2312: "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
  黑体: "'黑体','SimHei',sans-serif",
  楷体_GB2312: "'楷体_GB2312','KaiTi_GB2312','楷体',serif",
  宋体: "'宋体','SimSun',serif",
  长城小标宋体A: "'长城小标宋体A','宋体','SimSun',serif",
  微软雅黑: "'微软雅黑','Microsoft YaHei',sans-serif",
  等线: "'等线','DengXian',sans-serif",
}

/** 排版面板字体下拉的中短名（标宋 等） */
export const FONT_FAMILY_LABELS: Record<string, string> = {
  仿宋_GB2312: '仿宋',
  黑体: '黑体',
  楷体_GB2312: '楷体',
  宋体: '宋体',
  长城小标宋体A: '标宋',
  微软雅黑: '微软雅黑',
  等线: '等线',
}

export const FONT_FAMILY_ALIASES = [
  { alias: '长城小标宋体A', value: '长城小标宋体A' },
  { alias: '仿宋_GB2312', value: '仿宋_GB2312' },
  { alias: 'FangSong_GB2312', value: '仿宋_GB2312' },
  { alias: '楷体_GB2312', value: '楷体_GB2312' },
  { alias: 'KaiTi_GB2312', value: '楷体_GB2312' },
  { alias: '黑体', value: '黑体' },
  { alias: 'SimHei', value: '黑体' },
  { alias: '宋体', value: '宋体' },
  { alias: 'SimSun', value: '宋体' },
  { alias: '微软雅黑', value: '微软雅黑' },
  { alias: 'Microsoft YaHei', value: '微软雅黑' },
  { alias: '等线', value: '等线' },
  { alias: 'DengXian', value: '等线' },
]

/** 工具栏色板与常用符号预设 */
export const TEXT_COLOR_PRESETS = ['#182433', '#2c73c3', '#b42828', '#167044', '#6541b5', '#9a6200']
export const HIGHLIGHT_COLOR_PRESETS = ['#fff4d8', '#fceaea', '#e8f5ee', '#e7f0ff', '#f2edff', '#ffffff']
export const COMMON_SYMBOLS = ['〔', '〕', '《', '》', '【', '】', '（', '）', '——', '…', '·', '、', '。', '，', '；', '：', '！', '？', '“', '”', '‘', '’', '—', '～', '℃', '％', '‰', '〇', '×', '÷', '±', '※']

export const PT_TO_PX = 96 / 72

/** 字体回显：精确匹配标准名，再按别名包含匹配，最后退回标准名包含匹配 */
export function normalizeFontFamilyForSelect(raw: string): string {
  const value = String(raw || '').trim()
  if (!value) return ''
  const exact = FONT_FAMILIES.find(f => f.value === value.replace(/^["']+|["']+$/g, ''))
  if (exact) return exact.value
  const lower = value.toLowerCase()
  const alias = FONT_FAMILY_ALIASES.find(({ alias: a }) => lower.includes(a.toLowerCase()))
  if (alias) return alias.value
  return FONT_FAMILIES.find(f => lower.includes(f.value.toLowerCase()))?.value ?? ''
}

/** 字号回显：pt/px 统一换算为 pt 后取最近预设（±0.6pt 内）。
 *  档位密集（10/10.5/11 相邻间隔 0.5pt）时须按距离取最近，
 *  用"首个在容差内的"会把 10.4pt 命中到 10pt 而非 10.5pt。 */
export function normalizeFontSizeForSelect(raw: string): string {
  const value = String(raw || '')
    .trim()
    .toLowerCase()
  if (FONT_SIZES.some(s => s.value === value)) return value
  const unit = value.endsWith('px') ? 'px' : value.endsWith('pt') ? 'pt' : ''
  if (!unit) return ''
  const number = Number.parseFloat(value)
  if (!Number.isFinite(number)) return ''
  const pt = unit === 'pt' ? number : number / PT_TO_PX
  let best: FontOption | undefined
  let bestDist = Infinity
  for (const s of FONT_SIZES) {
    const dist = Math.abs(Number.parseFloat(s.value) - pt)
    if (dist < bestDist) {
      bestDist = dist
      best = s
    }
  }
  return bestDist <= 0.6 ? best!.value : canonicalFontSize(pt)
}

/** 任意键入字号的回显：贴近预设（≤0.6pt）回预设值，否则回规范 pt 值（1~1638，
 *  Word 同款上限）；键入 15.5pt 这类非预设值不再显示占位符 */
export function canonicalFontSize(pt: number): string {
  if (!Number.isFinite(pt) || pt < 1 || pt > 1638) return ''
  const rounded = Math.round(pt * 100) / 100
  return `${rounded}pt`
}

/** 行距回显：pt/px 统一换算为 pt（两位小数）后匹配预设 */
export function normalizeLineHeightForSelect(raw: string): string {
  const value = String(raw || '')
    .trim()
    .toLowerCase()
  if (LINE_HEIGHTS.some(l => l.value === value)) return value
  const unit = value.endsWith('px') ? 'px' : value.endsWith('pt') ? 'pt' : ''
  if (!unit) {
    // 无单位倍数（识别/段落属性原值）：面板与段落对话框都按原值显示，保持三处一致
    return /^\d+(\.\d+)?$/.test(value) ? value : ''
  }
  const number = Number.parseFloat(value)
  if (!Number.isFinite(number)) return ''
  const pt = unit === 'pt' ? number : number / PT_TO_PX
  const target = `${Math.round(pt * 100) / 100}pt`
  // 非档位 pt（如 17.82pt）：原样返回而不是空——工具栏/面板/段落对话框显示同值
  return LINE_HEIGHTS.find(l => l.value === target)?.value ?? target
}

/** 选区所在元素（限编辑区内）：字号/行距无 mark 时回落计算样式用。
 *  contentSelector 区分两端编辑区类名（.gov-tiptap-content / .collab-tiptap-content）。 */
export function getSelectionStyleElement(rootEl: HTMLElement | null, contentSelector: string): HTMLElement | null {
  if (typeof window === 'undefined' || !rootEl || !window.getSelection) return null
  const selection = window.getSelection()
  if (!selection || selection.rangeCount === 0) return null
  const range = selection.getRangeAt(0)
  const node = range.startContainer
  const el = node.nodeType === 1 ? (node as HTMLElement) : node.parentElement
  if (!el || !el.closest(contentSelector)) return null
  return el
}
