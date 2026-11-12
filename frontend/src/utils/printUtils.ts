import { GOV_FONT_ASSETS } from './fontAssets'
const { xiaoBiaoSong: fontXiaoBiaoSong, hei: fontHei, kai: fontKai, fangSong: fontFangSong } = GOV_FONT_ASSETS
import { buildPrintCss } from '../components/editor/shared/templateCssBuilder'
import { DEFAULT_NUMBERING, numberingConfigFromRules, numberingContentCss } from '../components/editor/shared/headingNumbering'
import { DEFAULT_MARGINS } from '../components/editor/pageMargins'
import { PAGE_SIZE_PRESETS, resolvePaperDimensions } from '../extensions/pageLayout'
import type { FormatStyleRules } from '../api/modules/formatTemplate'

const PRINT_FONTS = `
@font-face { font-family: '长城小标宋体A'; src: url('${fontXiaoBiaoSong}') format('truetype'); font-weight: normal; font-style: normal; font-display: swap; }
@font-face { font-family: '黑体'; src: url('${fontHei}') format('truetype'); font-weight: normal; font-style: normal; font-display: swap; }
@font-face { font-family: '楷体_GB2312'; src: url('${fontKai}') format('truetype'); font-weight: normal; font-style: normal; font-display: swap; }
@font-face { font-family: '仿宋_GB2312'; src: url('${fontFangSong}') format('truetype'); font-weight: normal; font-style: normal; font-display: swap; }
`

// Static gov-doc content styles with CSS counters (works in print iframe without JS)
// Kept as fallback when no template rules are provided
const PRINT_STYLES = `
${PRINT_FONTS}

/* GB/T 9704-2012: 上37mm 右26mm 下35mm 左28mm */
@page { size: A4; margin: 0; }

* { box-sizing: border-box; margin: 0; padding: 0; }
body { margin: 0; padding: 0; }

.gov-doc-content {
  -webkit-box-decoration-break: clone;
  box-decoration-break: clone;
  counter-reset: gov-h2 gov-h3 gov-h4 gov-h5;
  font-family: '仿宋_GB2312', 'FangSong_GB2312', '仿宋', serif;
  font-size: 16pt;
  line-height: 28pt;
}
/* 与编辑器一致：标题内长数字/西文串在行尾断开（word-break: break-all），
   避免自动序号被挤成独占一行 */
.gov-doc-content h1,
.gov-doc-content h2,
.gov-doc-content h3,
.gov-doc-content h4,
.gov-doc-content h5 {
  word-break: break-all;
}

.gov-doc-content h1 {
  font-family: '长城小标宋体A', '宋体', 'SimSun', serif;
  font-size: 22pt;
  text-align: center;
  text-indent: 0;
  line-height: 28pt;
  font-weight: normal;
  margin: 0;
  padding: 0;
}

.gov-doc-content h2 {
  font-family: '黑体', 'SimHei', sans-serif;
  font-size: 16pt;
  text-indent: 0;
  line-height: 28pt;
  font-weight: normal;
  margin: 0;
  padding: 0;
  counter-increment: gov-h2;
  counter-reset: gov-h3 gov-h4 gov-h5;
}
.gov-doc-content h2::before { content: counter(gov-h2, cjk-ideographic) "、"; }

.gov-doc-content h3 {
  font-family: '楷体_GB2312', 'KaiTi_GB2312', '楷体', serif;
  font-size: 16pt;
  text-indent: 0;
  line-height: 28pt;
  font-weight: normal;
  margin: 0;
  padding: 0;
  counter-increment: gov-h3;
  counter-reset: gov-h4 gov-h5;
}
.gov-doc-content h3::before { content: "（" counter(gov-h3, cjk-ideographic) "）"; }

.gov-doc-content h4 {
  font-family: '仿宋_GB2312', 'FangSong_GB2312', '仿宋', serif;
  font-size: 16pt;
  text-indent: 0;
  line-height: 28pt;
  font-weight: normal;
  margin: 0;
  padding: 0;
  counter-increment: gov-h4;
  counter-reset: gov-h5;
}
.gov-doc-content h4::before { content: counter(gov-h4) "."; }

.gov-doc-content h5 {
  font-family: '仿宋_GB2312', 'FangSong_GB2312', '仿宋', serif;
  font-size: 16pt;
  text-indent: 0;
  line-height: 28pt;
  font-weight: normal;
  margin: 0;
  padding: 0;
  counter-increment: gov-h5;
}
.gov-doc-content h5::before { content: "（" counter(gov-h5) "）"; }

.gov-doc-content.continue-numbering h2 { counter-reset: none; }
.gov-doc-content.continue-numbering h3 { counter-reset: none; }
.gov-doc-content.continue-numbering h4 { counter-reset: none; }

.gov-doc-content p {
  font-family: '仿宋_GB2312', 'FangSong_GB2312', '仿宋', serif;
  font-size: 16pt;
  line-height: 28pt;
  text-indent: 2em;
  font-weight: normal;
  margin: 0;
  padding: 0;
}

.gov-doc-content td p,
.gov-doc-content th p {
  text-indent: 0;
}

.gov-doc-content li {
  font-family: '仿宋_GB2312', 'FangSong_GB2312', '仿宋', serif;
  font-size: 16pt;
  line-height: 28pt;
}

/* 列表项沿用正文样式（导入/排版的字体字号长在 li 内联上）；
   但首行缩进必须压制（含内联 text-indent:2em，需 !important 覆盖）——
   否则序号/圆点后出现正文级 2em 大空隙，导出与页面显示不一致。
   ul/ol 缩进与编辑器一致（padding-left:2em + li 0.25em）。 */
.gov-doc-content ul,
.gov-doc-content ol {
  margin: 0;
  padding-left: 2em;
}
.gov-doc-content li {
  margin: 0;
  padding-left: 0.25em;
  text-indent: 0 !important;
}

/* 列表项内层段落跟随 li 的字体字号/行距（导入文档的字体字号长在 li 内联上），
   否则 p 基底（仿宋 16pt/28pt）压过继承，打印出的列表字体与编辑器不一致。
   首行缩进同样强制清零（内联 text-indent 以 !important 压制）。 */
.gov-doc-content li > p {
  font-family: inherit;
  font-size: inherit;
  line-height: inherit;
  text-indent: 0 !important;
}

.gov-doc-content.no-counter h2::before,
.gov-doc-content.no-counter h3::before,
.gov-doc-content.no-counter h4::before,
.gov-doc-content.no-counter h5::before {
  content: none;
}
`

// 标题多级编号计数样式——按格式模板规则生成（缺省回落 GB/T：一、（一）1.（1））。
// 与编辑器正文 CSS / 大纲 / 导出拼号同一份推导（numberingConfigFromRules），
// 保证「无编号」等模板选择在打印端同样生效。
function buildHeadingCounterCss(rules: FormatStyleRules): string {
  const config = numberingConfigFromRules(rules)
  const rule = (level: 2 | 3 | 4 | 5) => {
    const counter = `gov-h${level}`
    const format = config[level] ?? DEFAULT_NUMBERING[level] ?? 'none'
    const content = numberingContentCss(format, counter)
    const resets = ({ 2: 'gov-h3 gov-h4 gov-h5', 3: 'gov-h4 gov-h5', 4: 'gov-h5', 5: '' } as const)[level]
    const resetDecl = resets ? `counter-reset: ${resets};` : ''
    return `.gov-doc-content h${level} { counter-increment: ${counter}; ${resetDecl} }\n.gov-doc-content h${level}::before { content: ${content}; }`
  }
  return `
.gov-doc-content { counter-reset: gov-h2 gov-h3 gov-h4 gov-h5; }
${rule(2)}
${rule(3)}
${rule(4)}
${rule(5)}
.gov-doc-content.continue-numbering h2,
.gov-doc-content.continue-numbering h3,
.gov-doc-content.continue-numbering h4 { counter-reset: none; }
`
}

// 公文版头/版记要素段样式（与编辑器端同一套规格，两种打印模式共用）
const GOV_BLOCK_CSS = `
.gov-doc-content p[data-gov-role] { text-indent: 0; margin: 0; }
.gov-doc-content p[data-gov-role='secret'] { font-family: '黑体', 'SimHei', sans-serif; font-size: 16pt; text-align: left; }
.gov-doc-content p[data-gov-role='urgent'] { font-family: '黑体', 'SimHei', sans-serif; font-size: 16pt; text-align: right; }
.gov-doc-content p[data-gov-role='org'] { font-family: '长城小标宋体A', '宋体', 'SimSun', serif; font-size: 30pt; line-height: 1.3; text-align: center; color: #c00000; margin: 12pt 0 6pt; }
.gov-doc-content p[data-gov-role='docno'] { text-align: center; }
.gov-doc-content p[data-gov-role='signer'] { text-align: right; padding-right: 1em; }
.gov-doc-content p[data-gov-role='redline'] { height: 4pt; border-bottom: 2px solid #c00000; margin: 2pt 0 0; }
.gov-doc-content p[data-gov-role='copyto'],
.gov-doc-content p[data-gov-role='printinfo'] { font-size: 14pt; }
.gov-doc-content p[data-gov-role='blackline'] { height: 2pt; border-bottom: 1px solid #000; margin: 2pt 0; }
.gov-doc-content [data-gov-page-break],
.gov-doc-content [data-gov-section-break] { display: none !important; }
/* 图片行：与编辑器同一套换行语义——放不下换行、缩小回流、图间互不影响 */
.gov-doc-content .gov-image-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: flex-start;
}
.gov-doc-content .gov-image-row[data-align='left'] { justify-content: flex-start; }
.gov-doc-content .gov-image-row[data-align='right'] { justify-content: flex-end; }
.gov-doc-content figure.gov-image-figure[data-picture-border-style='solid'] img {
  box-sizing: border-box;
  border: var(--gov-image-border-width, 1px) solid var(--gov-image-border-color, #333f4e);
}
.gov-doc-content figure.gov-image-figure[data-picture-border-style='dashed'] img {
  box-sizing: border-box;
  border: var(--gov-image-border-width, 1px) dashed var(--gov-image-border-color, #333f4e);
}
.gov-doc-content figure.gov-image-figure[data-picture-border-style='dotted'] img {
  box-sizing: border-box;
  border: var(--gov-image-border-width, 1px) dotted var(--gov-image-border-color, #333f4e);
}
.gov-doc-content figure.gov-image-figure[data-picture-border-style='double'] img {
  box-sizing: border-box;
  border: var(--gov-image-border-width, 1px) double var(--gov-image-border-color, #333f4e);
}
/* 兼容旧文档：旧版只保存 data-picture-style="line"。 */
.gov-doc-content figure.gov-image-figure[data-picture-style='line'] img {
  box-sizing: border-box;
  border: 1px solid #e2e8f0;
}
.gov-doc-content figure.gov-image-figure[data-picture-style='shadow'] img {
  box-shadow: 0 2px 8px rgba(24, 36, 51, 0.18);
}
.gov-doc-content figure.gov-image-figure[data-wrap='left'] {
  float: left;
  margin-right: 16px !important;
  clear: none;
}
.gov-doc-content figure.gov-image-figure[data-wrap='right'] {
  float: right;
  margin-left: 16px !important;
  clear: none;
}
.gov-doc-content figure.gov-image-figure[data-wrap='none'] {
  clear: both;
}
.gov-doc-content .gov-image-row[data-wrap='left'] {
  float: left;
  margin-right: 16px;
  clear: none;
}
.gov-doc-content .gov-image-row[data-wrap='right'] {
  float: right;
  margin-left: 16px;
  clear: none;
}
.gov-doc-content .gov-image-row[data-wrap='none'] { clear: both; }
.gov-doc-content .gov-image-row figure.gov-image-figure {
  flex: 0 0 auto;
  margin: 4px 14px 4px 0 !important;
}
.gov-doc-content .gov-image-row figure.gov-image-figure:last-child { margin-right: 0 !important; }
`

// 表格打印样式：编辑器端边框是 scoped CSS，打印窗口不携带，必须显式补齐；
// 跨页拆分段（continuation）各自成表，首行若是克隆表头则随段打印（Word 续表语义）
const TABLE_PRINT_CSS = `
.gov-doc-content table { border-collapse: collapse; width: 100%; margin: 8px 0; table-layout: fixed; }
.gov-doc-content td,
.gov-doc-content th { border: 1px solid #000; padding: 4px 6px; vertical-align: top; font-size: 14pt; line-height: 1.4; overflow-wrap: break-word; }
.gov-doc-content th { font-weight: 600; }
/* 空单元格补一个行盒：td 无内联内容且空 p 无行盒时，整行只剩 padding 高度，
   打印/PDF/OFD 里空行表格塌成细条（编辑器内正常，打印阶段丢失） */
.gov-doc-content td:empty::after,
.gov-doc-content th:empty::after,
.gov-doc-content td p:empty::after,
.gov-doc-content th p:empty::after { content: "\\00a0"; }
.gov-doc-content table[data-pagination-table-continuation] { margin-top: 0; }
`

/**
 * 分页稿打印样式：编辑器已物理分页，打印窗口按同样几何逐页还原。
 * 纸张尺寸取首节几何（paper 参数），缺省 A4。
 * 页眉/页脚由 decoratePagedHtml 注入真实槽位元素（gov-print-chrome），
 * 文字与页码三槽位独立定位，与编辑区覆盖层同一套语义。
 */
function buildPagedPrintCss(m: { top: number; right: number; bottom: number; left: number }, paper?: { widthMm: number; heightMm: number }): string {
  const widthMm = paper?.widthMm || PAGE_SIZE_PRESETS.A4.widthMm
  const heightMm = paper?.heightMm || PAGE_SIZE_PRESETS.A4.heightMm
  return `
@page { size: ${widthMm}mm ${heightMm}mm; margin: 0; }
body { margin: 0; padding: 0; }
.gov-doc-content { display: block; margin: 0; padding: 0; counter-reset: gov-page; }
.gov-doc-content section[data-pagination-page] {
  position: relative;
  display: block;
  width: ${widthMm}mm;
  height: ${heightMm}mm;
  margin: 0;
  border: 0;
  box-shadow: none;
  background: #fff;
  overflow: hidden;
  page-break-after: always;
  break-after: page;
  box-sizing: border-box;
  padding: ${m.top}mm ${m.right}mm ${m.bottom}mm ${m.left}mm;
  counter-increment: gov-page;
}
.gov-doc-content section[data-pagination-page]:last-child { page-break-after: auto; break-after: auto; }
.gov-doc-content li:has(> [data-pagination-continuation="true"])::marker { content: none; }
.gov-print-chrome {
  position: absolute;
  display: block;
  left: ${m.left}mm;
  right: ${m.right}mm;
  height: auto;
  font-family: '宋体', 'SimSun', serif;
  font-size: 14pt;
  line-height: 1.3;
  color: #000;
  white-space: pre-wrap;
  overflow: hidden;
}
.gov-print-chrome--header { top: var(--gov-chrome-distance, 15mm); }
.gov-print-chrome--footer { bottom: var(--gov-chrome-distance, 15mm); }
.gov-print-chrome.has-rule { padding-bottom: 6px; border-bottom: 1px solid #cbd5e1; }
.gov-print-chrome__slot { display: inline-block; max-width: 46%; overflow: hidden; text-overflow: clip; }
.gov-print-chrome__slot--center {
  position: absolute;
  left: 0;
  right: 0;
  max-width: none;
  text-align: center;
}
.gov-print-chrome__slot--left { text-align: left; }
.gov-print-chrome__slot--right { float: right; text-align: right; }
.gov-doc-content [data-gov-page-break],
.gov-doc-content [data-gov-section-break] { display: none !important; }
`
}

/**
 * 构建完整打印文档 HTML（与打印窗口所写完全一致）：供打印窗口与
 * 「导出 PDF/OFD」（后端 Chromium 按同 HTML 渲染，保证多端同源）共用。
 *
 * paged=true 时 html 应为编辑器的分页稿（含 section[data-pagination-page]），
 * 按编辑器所见逐页打印并渲染页码；否则按传统平文 + 浏览器自动分页。
 */
export function buildPrintDocumentHtml(html: string, title: string, margins?: { top: number; right: number; bottom: number; left: number }, formatRules?: FormatStyleRules, paged = false, numberingMode: 'restart' | 'continue' = 'restart', paper?: { widthMm: number; heightMm: number; orientation?: 'portrait' | 'landscape' }): string {
  const m = margins || { ...DEFAULT_MARGINS }
  // 横向打印交换宽高（与编辑器纸张方向一致）
  const normalizedPaper = paper ? resolvePaperDimensions(paper.widthMm, paper.heightMm, paper.orientation) : undefined

  // Use template-driven CSS if rules provided, otherwise fallback to hardcoded.
  // 编号计数样式同样按模板规则生成（此前硬编码 GB/T，选「无编号」打印仍带号）。
  const baseStyles = formatRules ? buildPrintCss(formatRules, m) + buildHeadingCounterCss(formatRules) : PRINT_STYLES
  const marginStyle = `padding: ${m.top}mm ${m.right}mm ${m.bottom}mm ${m.left}mm;`
  const styles = (paged ? baseStyles + buildPagedPrintCss(m, normalizedPaper) : `${baseStyles}\n@page { size: ${normalizedPaper ? `${normalizedPaper.widthMm}mm ${normalizedPaper.heightMm}mm` : 'A4'}; margin: 0; }\n.gov-doc-content { ${marginStyle} }`) + GOV_BLOCK_CSS + TABLE_PRINT_CSS + MULTI_LEVEL_LIST_CSS
  const contentClass = `gov-doc-content${numberingMode === 'continue' ? ' continue-numbering' : ''}`

  return `<!DOCTYPE html><html><head><title>${esc(title)}</title>
<style>
${styles}
</style></head><body>
<div class="${contentClass}">${html}</div>
</body></html>`
}

/**
 * Print an HTML document using a new window with full gov document styles.
 * Uses a top-level window (not iframe) so @page margins apply correctly on every page.
 *
 * paged=true 时 html 应为编辑器的分页稿（含 section[data-pagination-page]），
 * 按编辑器所见逐页打印并渲染页码；否则按传统平文 + 浏览器自动分页。
 */
export function printGovDocument(html: string, title: string, margins?: { top: number; right: number; bottom: number; left: number }, formatRules?: FormatStyleRules, paged = false, numberingMode: 'restart' | 'continue' = 'restart', paper?: { widthMm: number; heightMm: number; orientation?: 'portrait' | 'landscape' }, autoPrint = true) {
  const fullHtml = buildPrintDocumentHtml(html, title, margins, formatRules, paged, numberingMode, paper)

  const win = window.open('', '_blank')!
  if (!win) {
    alert('请允许弹出窗口以使用打印功能')
    return
  }

  const doc = win.document
  doc.open()
  doc.write(fullHtml)
  doc.close()

  // 打印预览（autoPrint=false）：只渲染分页稿不触发打印不关窗，用户看完自行 Ctrl+P
  if (!autoPrint) {
    win.focus()
    return
  }

  // Wait for fonts to load, then print
  if (doc.fonts && doc.fonts.ready) {
    doc.fonts.ready.then(() => {
      setTimeout(() => {
        win.focus()
        win.print()
        win.close()
      }, 300)
    })
  } else {
    setTimeout(() => {
      win.focus()
      win.print()
      win.close()
    }, 1000)
  }
}

function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

/** 多级列表（公文式）打印稿：与 govDocContent.css 的 ol.gov-ml 同款 */
const MULTI_LEVEL_LIST_CSS = `
.gov-doc-content ol.gov-ml, .gov-doc-content ol.gov-ml ol { list-style-type: none !important; }
.gov-doc-content ol.gov-ml > li { position: relative; counter-increment: gml-l1; counter-reset: gml-l2 gml-l3 gml-l4; }
.gov-doc-content ol.gov-ml > li::before { content: counter(gml-l1, cjk-ideographic) '、'; position: absolute; left: -1.8em; }
.gov-doc-content ol.gov-ml ol > li { counter-increment: gml-l2; counter-reset: gml-l3 gml-l4; }
.gov-doc-content ol.gov-ml ol > li::before { content: '（' counter(gml-l2, cjk-ideographic) '）'; position: absolute; left: -2.2em; }
.gov-doc-content ol.gov-ml ol ol > li { counter-increment: gml-l3; counter-reset: gml-l4; }
.gov-doc-content ol.gov-ml ol ol > li::before { content: counter(gml-l3) '.'; position: absolute; left: -1.4em; }
.gov-doc-content ol.gov-ml ol ol ol > li { counter-increment: gml-l4; }
.gov-doc-content ol.gov-ml ol ol ol > li::before { content: '（' counter(gml-l4) '）'; position: absolute; left: -2.2em; }
`
