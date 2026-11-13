/** 文稿结构识别引擎（纯 DOM，无编辑器/框架依赖）：
 *  按文体分型（profile，来自格式模板 style_rules.structure.profile，缺省 gov
 *  兼容旧模板）启发式判定正文顶层文本块的成分——
 *  gov：文件标题、四层序数小标题（一、/（一）/1./（1））、主送机关、附件说明、
 *       发文机关署名、成文日期、正文（GB/T 9704 体例）；
 *  general：文件标题、阿拉伯层级小标题（1. / 1.1 / 1.1.1）、正文；
 *  academic：general + 摘要、关键词、参考文献。
 *  判定全部可解释（序数模式 + 文长 + 标点 + 文档位置），每块输出
 *  成分/规则档位/置信度/依据/序数前缀。
 *  出口：① 一键排版按成分套样式并升级标题级别（WPS 式）；
 *        ② 格式校验清单（只读对账）。 */

import type { ElementStyle, FormatStyleRules, GovStructureProfile } from '../../api/modules/formatTemplate'

export type { GovStructureProfile }

export type GovComponentRole = 'title' | 'heading1' | 'heading2' | 'heading3' | 'heading4' | 'addressee' | 'attachmentNote' | 'signature' | 'date' | 'body' | 'abstract' | 'keywords' | 'references'

/** 规则档位：排版据此取格式模板样式（title→h1、heading1→h2、heading2→h3…） */
export type GovRuleKey = 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'p'

export interface GovComponentJudgement {
  /** 块序号：按「有文字的顶层文本块」顺序（0 起），跨多次识别稳定，供面板改判定位 */
  index: number
  el: HTMLElement
  role: GovComponentRole
  ruleKey: GovRuleKey
  /** 0~1；body 为兜底判定恒为 1，启发式判定取 0.6~0.95 */
  confidence: number
  /** 判定依据（供校验清单/排版面板展示） */
  reason: string
  /** 识别出的序数前缀（如「一、」「1.1」）；规则档配置自动编号时排版需剥离防重复 */
  ordinalPrefix: string | null
  /** 序数剥离正则（按识别到的前缀构造） */
  stripRe: RegExp | null
}

const RE_ORDINAL_H1 = /^[一二三四五六七八九十]{1,3}、/
const RE_ORDINAL_H2 = /^[（(][一二三四五六七八九十]{1,3}[）)]/
const RE_ORDINAL_H3 = /^\d{1,3}[.．]/
const RE_ORDINAL_H4 = /^[（(]\d{1,3}[）)]/
// 阿拉伯层级（general/academic）：1. / 1、 一层；1.1 二层；1.1.1 三层——
// 必须从最深层级起测，浅层模式会是深层的前缀
const RE_ARABIC_L3 = /^\d{1,2}[.．]\d{1,2}[.．]\d{1,2}/
const RE_ARABIC_L2 = /^\d{1,2}[.．]\d{1,2}/
const RE_ARABIC_L1 = /^\d{1,2}[.．、]/
// 成文日期整行匹配：2026年9月17日 / 二〇二六年九月十七日，可带括号
const RE_DATE_LINE = /^[（(]?[0-9〇零一二三四五六七八九十]{2,4}\s*年\s*[0-9〇零一二三四五六七八九十]{1,3}\s*月\s*[0-9〇零一二三四五六七八九十]{1,3}\s*日[）)]?$/
// 附件说明：「附件：xxx」或「附件1.xxx」起首
const RE_ATTACHMENT_LINE = /^附件\s*([:：]|\d)/
const RE_ENDS_COLON = /[：:]$/
// 论文成分
const RE_ABSTRACT = /^(【?\s*摘要\s*】?|Abstract)\s*[:：]?/i
const RE_KEYWORDS = /^(【?\s*关键词\s*】?|Key\s?words?)\s*[:：]/i
const RE_REFERENCES = /^(参考文献|References?)\s*[:：]?$|^(参考文献|References?)\s*[:：]/i
const RE_REF_ITEM = /^\[\d+\]/

interface OrdinalHit {
  level: 1 | 2 | 3 | 4
  prefix: string
  stripRe: RegExp
}

function escapeRe(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function ordinalOf(text: string, profile: GovStructureProfile): OrdinalHit | null {
  const hit = (level: 1 | 2 | 3 | 4, prefix: string): OrdinalHit => ({ level, prefix, stripRe: new RegExp(`^${escapeRe(prefix)}[.．、]?\\s*`) })
  if (profile === 'gov') {
    let m = RE_ORDINAL_H1.exec(text)
    if (m) return hit(1, m[0])
    m = RE_ORDINAL_H2.exec(text)
    if (m) return hit(2, m[0])
    m = RE_ORDINAL_H3.exec(text)
    if (m) return hit(3, m[0])
    m = RE_ORDINAL_H4.exec(text)
    if (m) return hit(4, m[0])
    return null
  }
  let m = RE_ARABIC_L3.exec(text)
  if (m) return hit(3, m[0])
  m = RE_ARABIC_L2.exec(text)
  if (m) return hit(2, m[0])
  m = RE_ARABIC_L1.exec(text)
  if (m) return hit(1, m[0])
  return null
}

/** 小标题门槛：序数开头之外还须短、无句号——正文里的枚举长句
 *  （「1.各单位要提高认识，抓好落实。」）不能判成标题 */
function isHeadingLine(text: string) {
  return text.length <= 40 && !text.includes('。')
}

function isTitleLike(text: string) {
  return text.length >= 2 && text.length <= 60 && !text.includes('。') && !RE_ENDS_COLON.test(text) && !RE_ATTACHMENT_LINE.test(text)
}

function normalizedText(el: HTMLElement) {
  return (el.textContent || '').replace(/\s+/g, ' ').trim()
}

/** 顶层文本块（分页模式取每页顶层、平文取容器顶层）；表格/列表整体不参与成分判定 */
function collectTextBlocks(container: HTMLElement): HTMLElement[] {
  const pages = container.querySelectorAll('section[data-pagination-page]')
  const roots: Element[] = pages.length ? Array.from(pages) : [container]
  const blocks: HTMLElement[] = []
  for (const root of roots) {
    for (const child of Array.from(root.children)) {
      if (/^(p|h[1-6])$/.test(child.tagName.toLowerCase())) blocks.push(child as HTMLElement)
    }
  }
  return blocks
}

const RULE_KEY_BY_ROLE: Record<GovComponentRole, GovRuleKey> = {
  title: 'h1',
  heading1: 'h2',
  heading2: 'h3',
  heading3: 'h4',
  heading4: 'h5',
  addressee: 'p',
  attachmentNote: 'p',
  signature: 'p',
  date: 'p',
  body: 'p',
  abstract: 'p',
  keywords: 'p',
  references: 'p',
}

/** 成分 → 规则档位（面板改判/校验展示共用） */
export function govRoleRuleKey(role: GovComponentRole): GovRuleKey {
  return RULE_KEY_BY_ROLE[role]
}

/** 成分中文名（面板改判下拉/校验清单共用） */
export const GOV_ROLE_LABEL: Record<GovComponentRole, string> = {
  title: '文件标题',
  heading1: '一级小标题',
  heading2: '二级小标题',
  heading3: '三级小标题',
  heading4: '四级小标题',
  addressee: '主送机关',
  attachmentNote: '附件说明',
  signature: '发文机关署名',
  date: '成文日期',
  body: '正文',
  abstract: '摘要',
  keywords: '关键词',
  references: '参考文献',
}

/** 改判下拉选项（按公文阅读顺序排列） */
export const GOV_ROLE_OPTIONS = (['title', 'heading1', 'heading2', 'heading3', 'heading4', 'addressee', 'attachmentNote', 'signature', 'date', 'abstract', 'keywords', 'references', 'body'] as GovComponentRole[]).map(role => ({ value: role, label: GOV_ROLE_LABEL[role] }))

export function recognizeGovComponents(container: HTMLElement, profile: GovStructureProfile = 'gov'): GovComponentJudgement[] {
  const judgements: GovComponentJudgement[] = []
  // idx：候选块（有文字、非角色段）的稳定序号——空段/角色段不占号，
  // 跨页续段占号（作为正文判定出现在面板里，可被改判）
  let idx = 0
  const blocks: Array<{ el: HTMLElement; text: string; idx: number }> = []
  for (const el of collectTextBlocks(container)) {
    const text = normalizedText(el)
    // 版头/版记角色段有专属样式不参与；空段不参与；跨页续段片段恒按正文
    if (!text) continue
    if (el.getAttribute('data-gov-role')) continue
    if (el.getAttribute('data-pagination-continuation') === 'true') {
      judgements.push({ index: idx++, el, role: 'body', ruleKey: 'p', confidence: 0.6, reason: '跨页续段片段，恒按正文', ordinalPrefix: null, stripRe: null })
      continue
    }
    blocks.push({ el, text, idx: idx++ })
  }
  const n = blocks.length
  if (!n) return judgements

  const push = (at: number, role: GovComponentRole, confidence: number, reason: string, ordinalPrefix: string | null = null, stripRe: RegExp | null = null) => {
    judgements.push({ index: blocks[at].idx, el: blocks[at].el, role, ruleKey: RULE_KEY_BY_ROLE[role], confidence, reason, ordinalPrefix, stripRe })
  }

  // ── gov 尾部：成文日期（末 4 个有字块内整行匹配年月日）与紧邻其上的落款 ──
  let dateIdx = -1
  let signatureIdx = -1
  if (profile === 'gov') {
    for (let i = n - 1; i >= Math.max(0, n - 4); i -= 1) {
      if (blocks[i].text.length <= 30 && RE_DATE_LINE.test(blocks[i].text)) {
        dateIdx = i
        break
      }
    }
    if (dateIdx > 0) {
      const t = blocks[dateIdx - 1].text
      if (t.length <= 40 && !/[。；]/.test(t) && !ordinalOf(t, profile)) signatureIdx = dateIdx - 1
    }
  }

  // ── 头部：文件标题；gov 另识别主送机关（其后首个冒号结尾块），
  // 序数小标题层即正文开始，头两类判定不允许越过它 ──
  let titleIdx = -1
  let titleSubIdx = -1
  let addresseeIdx = -1
  for (let i = 0; i < n; i += 1) {
    if (i === dateIdx || i === signatureIdx) continue
    const t = blocks[i].text
    const ord = ordinalOf(t, profile)
    if (ord && isHeadingLine(t)) break
    if (profile === 'gov' && RE_ENDS_COLON.test(t)) {
      addresseeIdx = i
      break
    }
    if (titleIdx === -1) {
      if (!isTitleLike(t)) break
      titleIdx = i
      // 两行标题（仅 gov）：次行同样类标题、且第三行是主送/序数层，才并入
      if (profile === 'gov') {
        const next = i + 1 < n ? blocks[i + 1] : null
        const after = i + 2 < n ? blocks[i + 2] : null
        if (next && after && isTitleLike(next.text) && !ordinalOf(next.text, profile) && (RE_ENDS_COLON.test(after.text) || (ordinalOf(after.text, profile) && isHeadingLine(after.text)))) {
          titleSubIdx = i + 1
          i += 1 // 副行并入标题，下一轮直接看第三行
        }
      }
      continue
    }
    break
  }
  if (profile !== 'gov' && titleIdx === -1) {
    // 通用/论文：首块是 h1 标签也算标题（不看文字体例）
    if (blocks[0].el.tagName.toLowerCase() === 'h1') titleIdx = 0
  }

  if (titleIdx >= 0) push(titleIdx, 'title', titleIdx === 0 ? 0.85 : 0.6, '文首短行、无句号，判为文件标题')
  if (titleSubIdx >= 0) push(titleSubIdx, 'title', 0.6, '紧邻标题的短行且其后为主送/序数层，判为标题副行')
  if (addresseeIdx >= 0) push(addresseeIdx, 'addressee', 0.85, '标题后首个冒号结尾块，判为主送机关')

  let inReferences = false
  for (let i = 0; i < n; i += 1) {
    if (i === titleIdx || i === titleSubIdx || i === addresseeIdx || i === dateIdx || i === signatureIdx) continue
    const t = blocks[i].text
    // 已设标题级别的块按标签权威判定（重复排版/手设级别不降级）；
    // 行首若仍带手打序数同样回传，供规则配置编号时剥离防重复
    const tagLevel = /^h([2-5])$/.exec(blocks[i].el.tagName.toLowerCase())
    if (tagLevel) {
      // h2 标签即第 1 层小标题（heading1→h2 档），层级 = 标签号 - 1
      const level = (Number(tagLevel[1]) - 1) as 1 | 2 | 3 | 4
      const ord = ordinalOf(t, profile)
      push(i, `heading${level}` as GovComponentRole, 0.95, `已是 h${level + 1} 级标题，按第 ${level} 层小标题处理`, ord ? ord.prefix : null, ord ? ord.stripRe : null)
      continue
    }
    if (blocks[i].el.tagName.toLowerCase() === 'h1') {
      push(i, 'title', 0.95, '已是文档标题级别')
      continue
    }
    const ord = ordinalOf(t, profile)
    if (ord && isHeadingLine(t)) {
      push(i, `heading${ord.level}` as GovComponentRole, 0.9, `「${ord.prefix}」序数短行，判为第 ${ord.level} 层小标题`, ord.prefix, ord.stripRe)
    } else if (profile === 'gov' && RE_ATTACHMENT_LINE.test(t)) {
      push(i, 'attachmentNote', 0.9, '「附件」起首行，判为附件说明')
    } else if (profile === 'academic' && RE_ABSTRACT.test(t)) {
      push(i, 'abstract', 0.9, '「摘要」起首块，判为摘要')
    } else if (profile === 'academic' && RE_KEYWORDS.test(t)) {
      push(i, 'keywords', 0.9, '「关键词」起首块，判为关键词')
    } else if (profile === 'academic' && RE_REFERENCES.test(t)) {
      inReferences = true
      push(i, 'references', 0.9, '「参考文献」标题行，判为参考文献区起点')
    } else if (profile === 'academic' && inReferences && RE_REF_ITEM.test(t)) {
      push(i, 'references', 0.85, '参考文献区内的 [n] 条目')
    } else {
      push(i, 'body', 1, '其余文本块按正文')
    }
  }

  if (dateIdx >= 0) push(dateIdx, 'date', 0.95, '末尾整行年月日，判为成文日期')
  if (signatureIdx >= 0) push(signatureIdx, 'signature', 0.7, '紧邻成文日期上方的短行，判为发文机关署名')
  // 续段判定在过滤期先行入列，可能乱序：按块序号排回文档顺序
  judgements.sort((a, b) => a.index - b.index)
  return judgements
}

/** 成分的期望样式 = 规则档样式 + 成分版式微调（GB/T 9704）：主送机关顶格；
 *  附件说明左空二字；落款与成文日期右对齐。一键排版写入与格式校验比对
 *  共用此计算，保证两边口径一致。 */
export function expectedStyleForRole(j: Pick<GovComponentJudgement, 'role' | 'ruleKey'>, rules: FormatStyleRules): ElementStyle | undefined {
  const rule = rules[j.ruleKey] || rules.p
  if (!rule) return undefined
  const style = { ...rule }
  if (j.role === 'addressee') style.textIndent = '0'
  if (j.role === 'attachmentNote') {
    style.textIndent = '0'
    style.paddingLeft = '2em'
  }
  if (j.role === 'signature' || j.role === 'date') {
    style.textIndent = '0'
    style.textAlign = 'right'
  }
  return style
}

/** 把块元素改写成目标标签（保留全部属性与子节点），返回新元素（可能就是原元素） */
export function promoteBlockTag(el: HTMLElement, tag: GovRuleKey): HTMLElement {
  if (el.tagName.toLowerCase() === tag) return el
  const next = document.createElement(tag)
  while (el.firstChild) next.appendChild(el.firstChild)
  for (const attr of Array.from(el.attributes)) next.setAttribute(attr.name, attr.value)
  el.replaceWith(next)
  return next
}

/** 剥离块内首个文本节点开头的序数前缀（识别时已确认其存在于行首） */
export function stripLeadingOrdinal(el: HTMLElement, stripRe: RegExp): boolean {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  const first = walker.nextNode()
  if (!first || !first.nodeValue) return false
  const stripped = first.nodeValue.replace(stripRe, '')
  if (stripped === first.nodeValue) return false
  first.nodeValue = stripped
  return true
}
