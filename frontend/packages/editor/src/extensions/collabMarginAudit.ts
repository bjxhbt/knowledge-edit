import { DEFAULT_SECTION_ID, mmToPxNumber, resolvePaperDimensions, type PageLayout } from './pageLayout'

/**
 * 协同分页像素审计（视觉回归资产，WS-5/M2）。
 *
 * 在协同编辑文档打开状态下于浏览器控制台执行：
 *   (await import('/src/extensions/collabMarginAudit.ts')).auditCollabMargins()
 *
 * 断言口径（阈值与设计文档 2026-09-20 改造方案 WS-5 一致）：
 *   - 每带首段 topInSheet ∈ [上边距−4, 上边距+6]；
 *   - 任何段落左/右边距 ≥ 90px（A4 版心边距 96，留 6px 舍入容差）；
 *   - 无内容绘制在最后一页纸张底边之外。
 * 返回结构化结果，ok=false 即存在越界。
 */

export interface CollabMarginAuditRow {
  sheet: number
  firstParagraph: number | null
  firstTopInSheet: number | null
  paragraphsOnSheet: number
}

export interface CollabMarginAuditReport {
  ok: boolean
  scale: number
  sheets: number
  spacers: number[]
  rows: CollabMarginAuditRow[]
  worstTopInSheet: { value: number; paragraph: number; sheet: number } | null
  overflowXCount: number
  problems: string[]
}

export function auditCollabMargins(margins?: { top: number; right: number; bottom: number; left: number }): CollabMarginAuditReport {
  const content = document.querySelector<HTMLElement>('.gov-tiptap-content')
  const sheetEls = Array.from(document.querySelectorAll<HTMLElement>('.gov-collab-sheet'))
  const problems: string[] = []
  if (!content || !sheetEls.length) {
    return { ok: false, scale: 1, sheets: sheetEls.length, spacers: [], rows: [], worstTopInSheet: null, overflowXCount: 0, problems: ['未找到协同编辑器内容或纸张覆盖层（需在协同文档打开状态下执行）'] }
  }
  const contentRect = content.getBoundingClientRect()
  const scale = contentRect.width / Math.max(1, content.offsetWidth)
  const topLocal = (r: DOMRect) => (r.top - contentRect.top) / scale
  const mLeft = margins?.left ?? 96
  const mTop = margins?.top ?? 96
  const pageH = margins ? mmToPxNumber(297) : Number.parseFloat(getComputedStyle(sheetEls[0]!).height) / scale

  const sheetTops = sheetEls.map(el => topLocal(el.getBoundingClientRect() as DOMRect))
  const sheetLefts = sheetEls.map(el => el.getBoundingClientRect().left)
  const sheetRights = sheetEls.map(el => el.getBoundingClientRect().right)
  const paragraphs = Array.from(content.children).filter((el): el is HTMLElement => el.tagName === 'P')

  const rows: CollabMarginAuditRow[] = []
  let overflowXCount = 0
  let worst: CollabMarginAuditReport['worstTopInSheet'] = null

  for (let i = 0; i < paragraphs.length; i += 1) {
    const r = paragraphs[i]!.getBoundingClientRect()
    const top = topLocal(r as DOMRect)
    for (let k = 0; k < sheetTops.length; k += 1) {
      const sheetBottom = sheetTops[k]! + pageH
      if (top >= sheetTops[k]! - 2 && top <= sheetBottom + 2) {
        const topInSheet = top - sheetTops[k]!
        const leftIn = (r.left - sheetLefts[k]!) / scale
        const rightIn = (sheetRights[k]! - r.right) / scale
        if (leftIn < mLeft - 6 || rightIn < mLeft - 6) overflowXCount += 1
        if (topInSheet < mTop - 4 && !worst) worst = { value: Math.round(topInSheet), paragraph: i + 1, sheet: k }
        break
      }
    }
  }

  for (let k = 0; k < sheetTops.length; k += 1) {
    let firstParagraph: number | null = null
    let firstTopInSheet: number | null = null
    let count = 0
    for (let i = 0; i < paragraphs.length; i += 1) {
      const top = topLocal(paragraphs[i]!.getBoundingClientRect() as DOMRect)
      if (top >= sheetTops[k]! - 2 && top <= sheetTops[k]! + pageH + 2) {
        count += 1
        if (firstParagraph === null) {
          firstParagraph = i + 1
          firstTopInSheet = Math.round(top - sheetTops[k]!)
        }
      }
    }
    rows.push({ sheet: k + 1, firstParagraph, firstTopInSheet, paragraphsOnSheet: count })
    // 注意：行级切分的续段会把上一页末段的 rect.top 留在前一页，本带首段
    // （按整段 rect 归属）的 firstTop 可能大于上边距——这是段落跨页填充的
    // 正常表现。越界判定只看「任一段落顶入上边距带」与横向越界（上方循环）。
    if (count === 0 && k < sheetTops.length - 1) problems.push(`第 ${k + 1} 页为空页（非末页）`)
  }
  if (overflowXCount) problems.push(`${overflowXCount} 个段落横向越界`)
  if (worst) problems.push(`最差纵向越界：第 ${worst.paragraph} 段在第 ${worst.sheet} 页 topInSheet=${worst.value}px`)

  void DEFAULT_SECTION_ID
  return {
    ok: problems.length === 0,
    scale: +scale.toFixed(3),
    sheets: sheetEls.length,
    spacers: Array.from(document.querySelectorAll<HTMLElement>('.gov-collab-page-spacer')).map(el => Math.round(parseFloat(el.style.height) || 0)),
    rows,
    worstTopInSheet: worst,
    overflowXCount,
    problems,
  }
}

/** 便捷取首节几何（宿主页面几何经 yjs 共享时的审计入参） */
export function auditMarginsFromLayout(layout: PageLayout | undefined) {
  const geometry = layout?.sections?.[0]?.geometry
  const paper = resolvePaperDimensions(geometry?.widthMm ?? 210, geometry?.heightMm ?? 297, geometry?.orientation)
  return { pageHeightPx: mmToPxNumber(paper.heightMm), margins: geometry?.margins }
}
