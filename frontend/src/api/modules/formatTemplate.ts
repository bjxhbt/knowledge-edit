import request from '../request'
import { FONT_FAMILY_STACKS, FONT_FAMILY_LABELS, FONT_SIZES } from '../../utils/fontEcho'

// ── 类型定义 ──────────────────────────────────────────────────────────

export interface ElementStyle {
  fontFamily?: string
  fontSize?: string
  lineHeight?: string
  textIndent?: string
  textAlign?: string
  fontWeight?: string
  numbering?: string
  margin?: string
  padding?: string
  width?: string
  paddingLeft?: string
  /** 段前间距（CSS 值，如 13pt）；一键排版写入块级 spaceBefore */
  marginTop?: string
  /** 段后间距（CSS 值，如 13pt）；一键排版写入块级 spaceAfter */
  marginBottom?: string
}

/** 文体结构分型：一键排版与格式校验按 profile 启用对应成分识别
 *  gov=公文（标题/序数小标题/主送/附件/落款/日期）；
 *  general=通用（标题+阿拉伯层级+正文）；academic=论文（通用+摘要/关键词/参考文献）。
 *  缺省按 gov 处理（兼容早期无 structure 的模板）。 */
export type GovStructureProfile = 'gov' | 'general' | 'academic'

export interface TemplateStructure {
  profile?: GovStructureProfile
}

export interface FormatStyleRules {
  /** 结构分型定义（一键排版/格式校验共用）；缺省 gov */
  structure?: TemplateStructure
  h1?: ElementStyle
  h2?: ElementStyle
  h3?: ElementStyle
  h4?: ElementStyle
  h5?: ElementStyle
  p?: ElementStyle
  li?: ElementStyle
  list?: ElementStyle
  table?: ElementStyle
}

/** 读取规则的结构分型（缺省 gov 兜底） */
export function structureProfileOf(rules: FormatStyleRules | undefined | null): GovStructureProfile {
  return rules?.structure?.profile ?? 'gov'
}

export interface FormatTemplate {
  id: string
  name: string
  code: string | null
  description: string
  style_rules: FormatStyleRules
  is_system: boolean
  is_active: boolean
  sort_order: number
  category: string
  created_by: string | null
  created_at: string | null
  updated_at: string | null
}

export interface FormatTemplateCreate {
  name: string
  code?: string
  description?: string
  style_rules: FormatStyleRules
  sort_order?: number
  is_active?: boolean
  category?: string
}

export interface FormatTemplateUpdate {
  name?: string
  description?: string
  style_rules?: FormatStyleRules
  is_active?: boolean
  sort_order?: number
}

// ── 格式选项常量（Word 风格中文标签，value 保持 CSS 格式） ────────────

/** 字体选项（派生自 utils/fontEcho FONT_FAMILY_STACKS 单一权威源：
 *  有 CSS 栈的字体进排版面板，中短名取 FONT_FAMILY_LABELS） */
export const FONT_OPTIONS = Object.entries(FONT_FAMILY_STACKS).map(([name, stack]) => ({
  label: FONT_FAMILY_LABELS[name] ?? name,
  value: stack,
}))

/** 字号选项（派生自 utils/fontEcho FONT_SIZES 单一权威源：19 档降序，
 *  label/value 为纯数字串，中文别名字取自「小五(9pt)」形名称） */
export const FONT_SIZE_OPTIONS: Array<{ label: string; value: string; alias?: string }> = FONT_SIZES.map(s => {
  const pt = Number.parseFloat(s.value)
  const alias = /^([一-龥]+)\(/.exec(s.name)?.[1]
  return { label: String(pt), alias, value: String(pt) }
}).sort((a, b) => Number(b.value) - Number(a.value))

/** 规范化 fontSize：去除 pt 后缀，保证与选项 value 格式一致 */
export function normalizeFontSize(val: string | undefined): string | undefined {
  if (!val) return val
  return val.replace(/pt$/i, '')
}

/** 行高选项 */
export const LINE_HEIGHT_OPTIONS = [
  { label: '单倍行距', value: 'normal' },
  { label: '1.5 倍行距', value: '1.5' },
  { label: '固定值 28 磅', value: '28pt' },
  { label: '固定值 30 磅', value: '30pt' },
  { label: '固定值 32 磅', value: '32pt' },
  { label: '固定值 36 磅', value: '36pt' },
]

/** 首行缩进选项 */
export const TEXT_INDENT_OPTIONS = [
  { label: '无', value: '0' },
  { label: '2 字符', value: '2em' },
]

/** 加粗选项 */
export const FONT_WEIGHT_OPTIONS = [
  { label: '不加粗', value: 'normal' },
  { label: '加粗', value: 'bold' },
]

/** 编号方式选项（仅用于 h2-h5） */
export const NUMBERING_FORMAT_OPTIONS = [
  { label: '无编号', value: 'none' },
  { label: '一、二、三', value: 'cjk-comma' },
  { label: '（一）（二）（三）', value: 'cjk-paren' },
  { label: '1. 2. 3.', value: 'arabic-period' },
  { label: '（1）（2）（3）', value: 'arabic-paren' },
  { label: '第一章、第二章', value: 'zh-chapter' },
  { label: '第一条、第二条', value: 'zh-article' },
]

/** 段前/段后间距选项（pt；13pt ≈ 三号字半行，26pt ≈ 一行） */
export const SPACING_OPTIONS = [
  { label: '无', value: '0' },
  { label: '3 磅', value: '3pt' },
  { label: '6 磅', value: '6pt' },
  { label: '13 磅（约半行）', value: '13pt' },
  { label: '26 磅（约一行）', value: '26pt' },
]

// ── API 函数 ──────────────────────────────────────────────────────────

/** 管理端：获取全部模板列表 */
export function listFormatTemplates() {
  return request.get<FormatTemplate[]>('/format-templates')
}

/** 编辑器用：获取所有激活模板（所有登录用户可用） */
export function listActiveFormatTemplates() {
  return request.get<FormatTemplate[]>('/format-templates/active')
}

/** 管理端：获取单个模板 */
export function getFormatTemplate(id: string) {
  return request.get<FormatTemplate>(`/format-templates/${id}`)
}

/** 管理端：创建模板 */
export function createFormatTemplate(data: FormatTemplateCreate) {
  return request.post<FormatTemplate>('/format-templates', data)
}

/** 管理端：更新模板 */
export function updateFormatTemplate(id: string, data: FormatTemplateUpdate) {
  return request.put<FormatTemplate>(`/format-templates/${id}`, data)
}

/** 管理端：删除模板 */
export function deleteFormatTemplate(id: string) {
  return request.delete(`/format-templates/${id}`)
}

/** 管理端：重置系统模板 */
export function resetFormatTemplate(id: string) {
  return request.post<FormatTemplate>(`/format-templates/${id}/reset`)
}

// ── 用户自定义模板 API ──────────────────────────────────────────────────

/** 用户：创建自定义模板 */
export function createUserFormatTemplate(data: FormatTemplateCreate) {
  return request.post<FormatTemplate>('/format-templates/user', data)
}

/** 用户：获取自己的模板列表 */
export function listMyFormatTemplates() {
  return request.get<FormatTemplate[]>('/format-templates/my')
}

/** 用户：更新自己的模板 */
export function updateUserFormatTemplate(id: string, data: FormatTemplateUpdate) {
  return request.put<FormatTemplate>(`/format-templates/user/${id}`, data)
}

/** 用户：删除自己的模板 */
export function deleteUserFormatTemplate(id: string) {
  return request.delete(`/format-templates/user/${id}`)
}
