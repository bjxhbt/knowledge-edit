/** 格式校验（只读对账）：以当前所选格式模板为基准，输出结构/样式/页面三类
 *  问题清单——
 *  结构：成分识别结果与文体分型的符合性（标题缺失、公文缺主送/成文日期、
 *        空标题段、小标题层级跳跃）；
 *  样式：逐块与模板规则比对（与一键排版同口径，共用 expectedStyleForRole，
 *        按成分聚合计数，锚点取首个违规块）。比对取 computed style（块 +
 *        块内文本承载元素）而非块 inline style——工具栏字体/字号改动写在
 *        文字 mark 上，inline-only 会整类漏检；
 *  页面：gov 分型下页边距对照 GB/T 9704（37/35/28/26mm），其他分型模板
 *        未定义页面要求则不检查。
 *  内置与自定义模板同链路：基准=当前所选模板的 style_rules（含 structure
 *  分型），无需任何按模板特判。 */

import type { ElementStyle, FormatStyleRules, GovStructureProfile } from '../../api/modules/formatTemplate'
import { structureProfileOf } from '../../api/modules/formatTemplate'
import { expectedStyleForRole, recognizeGovComponents, type GovComponentRole } from './govDocStructure'
import { GB_T_MARGINS as GB_T_9704_MARGINS } from '@zhishu/editor'
import { PT_TO_PX } from '../../utils/fontEcho'

export type FormatCheckCategory = 'structure' | 'style' | 'page'
export type FormatCheckSeverity = 'error' | 'warning' | 'info'

export interface FormatCheckIssue {
  key: string
  category: FormatCheckCategory
  severity: FormatCheckSeverity
  message: string
  count: number
  /** 定位锚点（首个违规块）；页面类/全局类问题为 null */
  el: HTMLElement | null
  /** 锚点块的稳定序号（识别引擎的 index）：el 因重绘失联时按序号重新识别定位 */
  blockIndex?: number
}

/** GB/T 9704-2012 页边距（mm）：上 37 下 35 左 28 右 26（常量复用 pageMargins.GB_T_MARGINS） */

const ROLE_LABEL: Record<GovComponentRole, string> = {
  title: '文件标题',
  heading1: '一级标题',
  heading2: '二级标题',
  heading3: '三级标题',
  heading4: '四级标题',
  addressee: '主送机关',
  attachmentNote: '附件说明',
  signature: '发文机关署名',
  date: '成文日期',
  body: '正文段落',
  abstract: '摘要',
  keywords: '关键词',
  references: '参考文献',
}

export const FORMAT_CATEGORY_LABEL: Record<FormatCheckCategory, string> = { structure: '结构', style: '样式', page: '页面' }
export const FORMAT_PROFILE_LABEL: Record<GovStructureProfile, string> = { gov: '公文', general: '通用', academic: '论文' }

const STYLE_FIELD_LABEL: Record<string, string> = {
  fontFamily: '字体',
  fontSize: '字号',
  lineHeight: '行距',
  textAlign: '对齐',
  textIndent: '首行缩进',
  paddingLeft: '左缩进',
  fontWeight: '加粗',
}

/** 取字体族首个名称（去掉引号与回退列表），如 "'仿宋_GB2312',serif" → 仿宋_GB2312 */
function firstFamily(v: string | null | undefined) {
  if (!v) return ''
  return v.split(',')[0].replace(/["']/g, '').trim()
}

/** 数值化比较（16pt/16 → 16；1.5 保持；normal 保持原样） */
function numOf(v: string | null | undefined) {
  if (!v) return ''
  const m = /(-?[\d.]+)/.exec(v)
  return m ? String(parseFloat(m[1])) : v.trim()
}

/** 块内「文本承载元素」：自身直接含非空白文本节点的元素（含块自身）。
 *  工具栏改字体/字号写在文字 mark 的 span 上，只看块本身会漏检。 */
function textCarryingEls(el: HTMLElement): HTMLElement[] {
  const out: HTMLElement[] = []
  const walk = (node: HTMLElement) => {
    let hasText = false
    for (const n of Array.from(node.childNodes)) {
      if (n.nodeType === 3 && n.textContent?.trim()) hasText = true
    }
    if (hasText) out.push(node)
    for (const n of Array.from(node.childNodes)) {
      if (n.nodeType === 1) walk(n as HTMLElement)
    }
  }
  walk(el)
  return out
}

const trimZeros = (n: number) => String(Math.round(n * 100) / 100)

export interface FormatCheckPageInput {
  margins?: { top: number; right: number; bottom: number; left: number }
}

export function runFormatCheck(container: HTMLElement, rules: FormatStyleRules, page?: FormatCheckPageInput): FormatCheckIssue[] {
  const profile = structureProfileOf(rules)
  const issues: FormatCheckIssue[] = []
  let seq = 0
  const add = (category: FormatCheckCategory, severity: FormatCheckSeverity, message: string, count = 1, el: HTMLElement | null = null, blockIndex?: number) => {
    issues.push({ key: `${category}-${seq++}`, category, severity, message, count, el, blockIndex })
  }

  const judgements = recognizeGovComponents(container, profile)

  // ── 结构类 ──
  const hasTitle = judgements.some(j => j.role === 'title')
  if (!hasTitle) {
    add('structure', 'warning', '未识别到文件标题（文首不是类标题短行）', 1, judgements[0]?.el ?? null, judgements[0]?.index)
  }
  if (profile === 'gov') {
    if (!judgements.some(j => j.role === 'addressee')) add('structure', 'info', '未识别到主送机关（标题后应有「xx：」行）')
    if (!judgements.some(j => j.role === 'date')) add('structure', 'info', '未识别到成文日期（末尾应有「xxxx年x月x日」行）')
  }
  if (profile === 'academic' && !judgements.some(j => j.role === 'abstract')) {
    add('structure', 'info', '未识别到摘要（正文前应有「摘要：」块）')
  }
  const emptyHeadings: HTMLElement[] = []
  container.querySelectorAll('h1,h2,h3,h4,h5').forEach(el => {
    if (!(el.textContent || '').trim() && !el.getAttribute('data-gov-role')) emptyHeadings.push(el as HTMLElement)
  })
  if (emptyHeadings.length) add('structure', 'warning', `存在空标题段（${emptyHeadings.length} 处），建议删除或补全`, emptyHeadings.length, emptyHeadings[0])
  // 小标题层级跳跃：当前层比上一层深超过 1（1→3）
  let prevLevel = 0
  for (const j of judgements) {
    if (j.role.startsWith('heading')) {
      const level = Number(j.role.slice(-1))
      if (prevLevel && level > prevLevel + 1) {
        add('structure', 'warning', `小标题层级跳跃：第 ${prevLevel} 层后直接出现第 ${level} 层（${j.el.textContent?.slice(0, 12) ?? ''}…）`, 1, j.el, j.index)
        break
      }
      prevLevel = level
    }
  }

  // ── 样式类（与一键排版同口径：expectedStyleForRole）。比对取 computed
  //   style 而非块 inline style——工具栏字体/字号改动写在文字 mark 的 span
  //   上，只读 el.style 会整类漏检。字体/字号/加粗逐「文本承载元素」比对
  //   （任一偏离即违规）；行距/缩进按语义换算（倍数↔固定值↔em）防假阳性 ──
  const mismatches = new Map<string, { field: string; role: GovComponentRole; expected: string; actual: string; count: number; el: HTMLElement; blockIndex?: number }>()
  const addMismatch = (field: string, role: GovComponentRole, expected: string, actual: string, el: HTMLElement, blockIndex?: number) => {
    const key = `${role}|${field}`
    const existing = mismatches.get(key)
    if (existing) existing.count += 1
    else mismatches.set(key, { field, role, expected, actual, count: 1, el, blockIndex })
  }
  for (const j of judgements) {
    const expected = expectedStyleForRole(j, rules)
    if (!expected) continue
    const runStyles = textCarryingEls(j.el).map(el => getComputedStyle(el))
    const blockCs = getComputedStyle(j.el)
    const fontSizePx = parseFloat(blockCs.fontSize) || 16

    // 字体（首个字体族，忽略大小写）
    const wantFamRaw = String(expected.fontFamily ?? '')
    if (wantFamRaw) {
      const wantFam = firstFamily(wantFamRaw).toLowerCase()
      const dev = runStyles.find(rc => firstFamily(rc.fontFamily).toLowerCase() !== wantFam)
      if (dev) addMismatch('fontFamily', j.role, firstFamily(wantFamRaw), firstFamily(dev.fontFamily), j.el, j.index)
    }
    // 字号（换算为 pt 数值，±0.3 容差吸收 px 取整）
    const wantSize = numOf(String(expected.fontSize ?? ''))
    if (wantSize) {
      const wantN = parseFloat(wantSize)
      const dev = runStyles.map(rc => parseFloat(rc.fontSize)).find(px => Math.abs(px / PT_TO_PX - wantN) > 0.3)
      if (dev !== undefined) addMismatch('fontSize', j.role, `${wantSize}pt`, `${trimZeros(dev / PT_TO_PX)}pt`, j.el, j.index)
    }
    // 加粗（映射数值比较）
    const wantWeight = String(expected.fontWeight ?? '').trim()
    if (wantWeight) {
      const wantN = wantWeight === 'bold' ? 700 : parseInt(wantWeight, 10) || 400
      const dev = runStyles.map(rc => parseInt(rc.fontWeight, 10) || 400).find(n => Math.abs(n - wantN) >= 100)
      if (dev !== undefined) addMismatch('fontWeight', j.role, wantWeight, dev >= 600 ? 'bold' : 'normal', j.el, j.index)
    }
    // 行距：模板给无单位（倍数）按「行高px/字号px」比值比；给 pt 按「比值×字号pt」比
    const wantLhRaw = String(expected.lineHeight ?? '')
    const wantLh = numOf(wantLhRaw)
    if (wantLh) {
      const lhPx = parseFloat(blockCs.lineHeight)
      if (Number.isFinite(lhPx)) {
        const isPt = /pt/i.test(wantLhRaw)
        const got = isPt ? lhPx / PT_TO_PX : lhPx / fontSizePx
        const wantN = parseFloat(wantLh)
        if (Math.abs(got - wantN) > (isPt ? 0.6 : 0.05)) addMismatch('lineHeight', j.role, wantLh, trimZeros(got), j.el, j.index)
      }
    }
    // 首行缩进：模板给 em 按字号倍数比，数值/pt 按 px→pt 比
    const wantTiRaw = String(expected.textIndent ?? '')
    const wantTi = numOf(wantTiRaw)
    if (wantTi) {
      const tiPx = parseFloat(blockCs.textIndent) || 0
      const isEm = /em/i.test(wantTiRaw)
      const got = isEm ? tiPx / fontSizePx : tiPx / PT_TO_PX
      const wantN = parseFloat(wantTi)
      if (Math.abs(got - wantN) > (isEm ? 0.15 : 0.6)) addMismatch('textIndent', j.role, wantTi, trimZeros(got), j.el, j.index)
    }
    // 左缩进（主送/附件说明等版式微调）
    const wantPl = numOf(String(expected.paddingLeft ?? ''))
    if (wantPl) {
      const plPx = parseFloat(blockCs.paddingLeft) || 0
      if (Math.abs(plPx / PT_TO_PX - parseFloat(wantPl)) > 0.6) addMismatch('paddingLeft', j.role, wantPl, trimZeros(plPx / PT_TO_PX), j.el, j.index)
    }
    // 对齐（计算值 start 视同 left）
    const wantAlign = String(expected.textAlign ?? '').trim()
    if (wantAlign) {
      const got = blockCs.textAlign === 'start' ? 'left' : blockCs.textAlign
      if (got !== wantAlign) addMismatch('textAlign', j.role, wantAlign, got, j.el, j.index)
    }
  }
  for (const m of mismatches.values()) {
    const actualLabel = m.actual ? `现「${m.actual}」` : '未设置'
    add('style', 'warning', `${ROLE_LABEL[m.role]}${m.count > 1 ? `（${m.count} 处）` : ''}${STYLE_FIELD_LABEL[m.field] ?? m.field}与模板不符：${actualLabel}，模板要求「${m.expected}」`, m.count, m.el, m.blockIndex)
  }

  // ── 页面类（gov：页边距对照 GB/T 9704）──
  if (profile === 'gov' && page?.margins) {
    const sideLabel = { top: '上', right: '右', bottom: '下', left: '左' } as const
    for (const side of ['top', 'right', 'bottom', 'left'] as const) {
      const actual = page.margins[side]
      const want = GB_T_9704_MARGINS[side]
      if (typeof actual === 'number' && Math.abs(actual - want) > 0.5) {
        add('page', 'warning', `页边距与 GB/T 9704 不符：${sideLabel[side]}边距 ${actual}mm（应为 ${want}mm）`)
      }
    }
  }

  return issues
}
