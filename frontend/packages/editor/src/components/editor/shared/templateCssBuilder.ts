/**
 * Template CSS Builder — 将 FormatStyleRules 转换为可注入编辑器的 CSS 字符串。
 *
 * 三个输出场景：
 * 1. buildTemplateCss()  → 编辑器 contenteditable 注入样式
 * 2. buildPrintCss()     → 打印窗口样式
 * 3. buildInlineStyleMap() → getNumberedHtml() 的内联 style map
 */
import type { FormatStyleRules, ElementStyle } from '../../../api/modules/formatTemplate'
import { DEFAULT_MARGINS } from '@zhishu/editor'

// ── 字体文件（经 utils/fontAssets 单点导入；社区版空 URL 回退系统字体族）──────

import { GOV_FONT_ASSETS } from '@zhishu/editor/utils/fontAssets'

const { xiaoBiaoSong: fontXiaoBiaoSong, hei: fontHei, kai: fontKai, fangSong: fontFangSong } = GOV_FONT_ASSETS

// 默认 @font-face 声明（系统内置；排版模板预览弹窗同样注入，
// 保证 GB/T 模板预览能显示小标宋/仿宋等内置字体）
export const DEFAULT_FONT_FACES = `
@font-face {
  font-family: '长城小标宋体A';
  src: url('${fontXiaoBiaoSong}') format('truetype');
  font-weight: normal;
  font-style: normal;
  font-display: swap;
}
@font-face {
  font-family: '黑体';
  src: url('${fontHei}') format('truetype');
  font-weight: normal;
  font-style: normal;
  font-display: swap;
}
@font-face {
  font-family: '楷体_GB2312';
  src: url('${fontKai}') format('truetype');
  font-weight: normal;
  font-style: normal;
  font-display: swap;
}
@font-face {
  font-family: '仿宋_GB2312';
  src: url('${fontFangSong}') format('truetype');
  font-weight: normal;
  font-style: normal;
  font-display: swap;
}
`

// ── 工具函数 ──────────────────────────────────────────────────────────

/** 确保 fontSize 有单位：纯数字追加 pt，已有单位则保留 */
export function ensureFontSizeUnit(val: string): string {
  if (/^\d+(\.\d+)?$/.test(val)) return val + 'pt'
  return val
}

/** 将 ElementStyle 转为 CSS 声明字符串（不含花括号） */
function styleToCssDeclarations(s: ElementStyle | undefined): string {
  if (!s) return ''
  const parts: string[] = []
  if (s.fontFamily) parts.push(`font-family: ${s.fontFamily}`)
  if (s.fontSize) parts.push(`font-size: ${ensureFontSizeUnit(s.fontSize)}`)
  if (s.lineHeight) parts.push(`line-height: ${s.lineHeight}`)
  if (s.textIndent) parts.push(`text-indent: ${s.textIndent}`)
  if (s.textAlign) parts.push(`text-align: ${s.textAlign}`)
  if (s.fontWeight) parts.push(`font-weight: ${s.fontWeight}`)
  if (s.margin) parts.push(`margin: ${s.margin}`)
  if (s.marginTop) parts.push(`margin-top: ${s.marginTop}`)
  if (s.marginBottom) parts.push(`margin-bottom: ${s.marginBottom}`)
  if (s.padding) parts.push(`padding: ${s.padding}`)
  if (s.width) parts.push(`width: ${s.width}`)
  if (s.paddingLeft) parts.push(`padding-left: ${s.paddingLeft}`)
  return parts.join('; ')
}

/** 将 ElementStyle 转为内联 style 属性值（分号分隔，无尾随分号） */
export function styleToInlineAttr(s: ElementStyle | undefined): string {
  if (!s) return ''
  return styleToCssDeclarations(s)
}

// ── 1. 编辑器 CSS ────────────────────────────────────────────────────

/**
 * 生成注入编辑器 contenteditable 区域的完整 CSS 字符串。
 * 包含 @font-face、容器样式、各元素样式规则、标题编号规则。
 */
export function buildTemplateCss(rules: FormatStyleRules): string {
  const sel = '.w-e-text-container [data-slate-editor]'

  const sections: string[] = []

  // @font-face
  sections.push(DEFAULT_FONT_FACES)

  // 容器
  sections.push(`.w-e-text-container { background: transparent; padding: 0 !important; }`)

  // Placeholder
  const pStyle = rules.p
  if (pStyle) {
    const phParts: string[] = []
    if (pStyle.fontFamily) phParts.push(`font-family: ${pStyle.fontFamily} !important`)
    if (pStyle.fontSize) phParts.push(`font-size: ${ensureFontSizeUnit(pStyle.fontSize)} !important`)
    if (pStyle.lineHeight) phParts.push(`line-height: ${pStyle.lineHeight} !important`)
    if (pStyle.textIndent) phParts.push(`padding-left: ${pStyle.textIndent}`)
    phParts.push('color: #c0c4cc !important')
    phParts.push('font-style: normal !important')
    phParts.push('top: 0 !important')
    sections.push(`.w-e-text-placeholder { ${phParts.join('; ')} }`)
  }

  // 正文 p
  const pDecl = styleToCssDeclarations(rules.p)
  if (pDecl) sections.push(`${sel} p { ${pDecl} }`)

  // h1
  const h1Decl = styleToCssDeclarations(rules.h1)
  if (h1Decl) sections.push(`${sel} h1 { ${h1Decl} }`)

  // h2 + ::before
  const h2Decl = styleToCssDeclarations(rules.h2)
  if (h2Decl) {
    sections.push(`${sel} h2 { ${h2Decl} }`)
    sections.push(`${sel} h2::before { content: attr(data-num); margin-right: 0.25em; }`)
  }

  // h3 + ::before
  const h3Decl = styleToCssDeclarations(rules.h3)
  if (h3Decl) {
    sections.push(`${sel} h3 { ${h3Decl} }`)
    sections.push(`${sel} h3::before { content: attr(data-num); margin-right: 0.25em; }`)
  }

  // h4 + ::before
  const h4Decl = styleToCssDeclarations(rules.h4)
  if (h4Decl) {
    sections.push(`${sel} h4 { ${h4Decl} }`)
    sections.push(`${sel} h4::before { content: attr(data-num); margin-right: 0.25em; }`)
  }

  // h5 + ::before
  const h5Decl = styleToCssDeclarations(rules.h5)
  if (h5Decl) {
    sections.push(`${sel} h5 { ${h5Decl} }`)
    sections.push(`${sel} h5::before { content: attr(data-num); margin-right: 0.25em; }`)
  }

  // 列表
  const listDecl = styleToCssDeclarations(rules.list)
  if (listDecl) {
    sections.push(`${sel} ul, ${sel} ol { ${listDecl} }`)
  }
  sections.push(`${sel} ul { list-style-type: disc; }`)
  sections.push(`${sel} ol { list-style-type: decimal; }`)

  const liDecl = styleToCssDeclarations(rules.li)
  if (liDecl) sections.push(`${sel} li { ${liDecl} }`)

  // wangEditor list items are <div data-slate-node="element">, not <li>
  // Build font-only rule (no margin — list module controls indentation via inline style)
  // Fall back to p.fontSize if li.fontSize is missing (old data compatibility)
  const liStyle = rules.li
  if (liStyle) {
    const fontParts: string[] = []
    if (liStyle.fontFamily) fontParts.push(`font-family: ${liStyle.fontFamily}`)
    const fs = liStyle.fontSize || rules.p?.fontSize
    if (fs) fontParts.push(`font-size: ${ensureFontSizeUnit(String(fs))}`)
    if (liStyle.fontWeight) fontParts.push(`font-weight: ${liStyle.fontWeight}`)
    if (liStyle.lineHeight) fontParts.push(`line-height: ${liStyle.lineHeight}`)
    const fontDecl = fontParts.join('; ')
    if (fontDecl) sections.push(`${sel} div[data-slate-node="element"] { ${fontDecl} }`)
  }

  // Images: ensure they fill full width, unaffected by text-indent
  sections.push(`${sel} p img { display: block; max-width: 100%; }`)

  return sections.join('\n\n')
}

// ── 2. 内联 style map（供 getNumberedHtml 使用）───────────────────────

/**
 * 生成 tag → inline style 字符串 的映射表。
 * 用于 export/print 场景，将模板样式以 inline style 形式写入每个元素；
 * 也是一键排版（applyFormatTemplate）写入编辑器内容的样式来源——ul/ol
 * 取 rules.list、table 取 rules.table，经块级字体属性落入 schema。
 */
export function buildInlineStyleMap(rules: FormatStyleRules): Record<string, string> {
  const map: Record<string, string> = {}
  const entries: Array<[string, ElementStyle | undefined]> = [
    ['p', rules.p],
    ['h1', rules.h1],
    ['h2', rules.h2],
    ['h3', rules.h3],
    ['h4', rules.h4],
    ['h5', rules.h5],
    ['li', rules.li],
    ['ul', rules.list],
    ['ol', rules.list],
    ['table', rules.table],
  ]

  for (const [tag, style] of entries) {
    if (style) {
      const inline = styleToInlineAttr(style)
      if (inline) map[tag] = inline
    }
  }

  return map
}

// ── 3. 打印 CSS ──────────────────────────────────────────────────────

/**
 * 生成打印窗口使用的完整 CSS，包含 @page、@font-face 和各元素样式。
 */
export function buildPrintCss(rules: FormatStyleRules, margins?: { top: number; right: number; bottom: number; left: number }): string {
  const m = margins || DEFAULT_MARGINS

  const sections: string[] = []

  // Page setup
  sections.push(`@page { size: A4; margin: ${m.top}mm ${m.right}mm ${m.bottom}mm ${m.left}mm; }`)
  sections.push(`* { box-sizing: border-box; }`)
  sections.push(`body { margin: 0; padding: 0; }`)

  // @font-face
  sections.push(DEFAULT_FONT_FACES)

  // Element styles (without editor container selectors)
  for (const tag of ['p', 'h1', 'h2', 'h3', 'h4', 'h5'] as const) {
    const s = rules[tag]
    if (s) {
      const decl = styleToCssDeclarations(s)
      if (decl) sections.push(`${tag} { ${decl} }`)
    }
  }

  // Lists
  const listDecl = styleToCssDeclarations(rules.list)
  if (listDecl) sections.push(`ul, ol { ${listDecl} }`)
  sections.push(`ul { list-style-type: disc; }`)
  sections.push(`ol { list-style-type: decimal; }`)
  const liDecl = styleToCssDeclarations(rules.li)
  if (liDecl) sections.push(`li { ${liDecl} }`)
  // 列表项首行缩进压制：编号/圆点后不应出现正文级首行缩进（编辑器端
  // li>p 有同样的 text-indent:0 规则，打印端必须保持一致）
  sections.push(`li, li p { text-indent: 0 !important; }`)

  return sections.join('\n\n')
}
