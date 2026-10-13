/**
 * 把 Word/WPS 粘贴 HTML 里的"样式化标题段落"改写为语义化 <h1~6>。
 * 识别两类信号：
 *   1) inline style `mso-outline-level:N`
 *   2) class 名：拉丁 `HeadingN` / `MsoHeadingN` / `MsoTitle` / `TitleN`，中文 `标题N`
 * 仅处理 1~6 级；超出范围或无信号则原样保留。真 <h1~6> 不动。
 */
function normalizeLevel(n: number): number | null {
  return n >= 1 && n <= 6 ? n : null
}

function extractLevel(el: Element): number | null {
  const style = el.getAttribute('style') || ''
  const outline = style.match(/mso-outline-level:\s*(\d+)/i)
  if (outline) return normalizeLevel(Number(outline[1]))

  const tokens = (el.getAttribute('class') || '').split(/\s+/).filter(Boolean)
  for (const t of tokens) {
    const latin = t.match(/^(?:heading|msoheading|title|msotitle)(\d*)$/i)
    if (latin) return normalizeLevel(latin[1] ? Number(latin[1]) : 1)
    const zh = t.match(/^标题\s*(\d*)$/)
    if (zh) return normalizeLevel(zh[1] ? Number(zh[1]) : 1)
  }
  return null
}

export function normalizeWordHeadings(html: string): string {
  if (!html) return html
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const candidates = Array.from(doc.querySelectorAll('p,div'))
  for (const el of candidates) {
    const tag = el.tagName.toLowerCase()
    if (tag.startsWith('h')) continue // 已是标题
    const level = extractLevel(el)
    if (!level) continue
    const heading = doc.createElement(`h${level}`)
    const blockId = el.getAttribute('data-block-id')
    const blockOwner = el.getAttribute('data-block-owner')
    if (blockId) heading.setAttribute('data-block-id', blockId)
    if (blockOwner) heading.setAttribute('data-block-owner', blockOwner)
    while (el.firstChild) heading.appendChild(el.firstChild)
    el.replaceWith(heading)
  }
  return doc.body.innerHTML
}

/**
 * 把 Word/WPS 粘贴 HTML 里的 mso-list 列表段落还原为语义 <ul>/<ol> 嵌套。
 * Word 的列表项是 `<p style="mso-list:l0 level1 lfo1">`：项目符号/编号以
 * `<span style="mso-list:Ignore">`（或 Symbol/Wingdings 字体 run）写在段首，
 * 不剥掉会变成字面字符「·  1.」黏在正文前；不还原结构则列表降级为普通段落，
 * 层级缩进全丢。仅处理连续同源（mso-list 声明）的段落，跨块列表各归各。
 * 必须在 cleanPastedHtml 剥 class/mso 样式之前调用——信号只在那之前存在。
 */
const MARKER_FONT = /(Symbol|Wingdings|Webdings|Marlett)/i
const ORDERED_MARKER = /^[(（]?[0-9a-zA-Z一二三四五六七八九十]{1,6}\s*[.、)）]/

export function normalizeWordLists(html: string): string {
  if (!html || !/mso-list/i.test(html)) return html
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const matched = Array.from(doc.querySelectorAll('p,div')).filter(el => /mso-list\s*:\s*l\d+\s+level\d+/i.test(el.getAttribute('style') || ''))
  // 只取最外层命中（Word 偶发 div 套 p 双重命中，内层会重复装配）
  const blocks = matched.filter(el => !matched.some(other => other !== el && other.contains(el)))
  if (!blocks.length) return html

  // ① 逐块转 <li>：摘 marker span（项目符号/编号 run），类型凭 marker 文本判定。
  //    首块前放空文本占位（各块随后都会被摘走，直接记 nextSibling 会拿到
  //    同批被移除的兄弟而脱离父节点），装配完成后按占位插回。
  //    group 取 mso-list 的 l 编号：不同编号是 Word 里不同的列表，同级相邻
  //    （ul 组后接 ol 组）也必须断开重开，否则编号项被并进前一个符号列表
  const anchorParent = blocks[0].parentElement
  const placeholder = doc.createTextNode('')
  anchorParent?.insertBefore(placeholder, blocks[0])
  const items = blocks.map(block => {
    const mso = (block.getAttribute('style') || '').match(/mso-list\s*:\s*(l\d+)\s+level(\d+)/i)!
    const group = mso[1].toLowerCase()
    const level = Math.max(0, Number(mso[2]) - 1)
    const marker = Array.from(block.querySelectorAll('span')).find(sp => {
      const st = sp.getAttribute('style') || ''
      return /mso-list\s*:\s*Ignore/i.test(st) || MARKER_FONT.test(st)
    })
    const markerText = (marker?.textContent || '').trim()
    marker?.remove()
    const li = doc.createElement('li')
    while (block.firstChild) li.appendChild(block.firstChild)
    // marker 缺失时回落看正文前缀（WPS 部分版本无 Ignore span）
    const ordered = ORDERED_MARKER.test(markerText) || ORDERED_MARKER.test((li.textContent || '').trimStart())
    block.remove()
    return { li, level, ordered, group }
  })

  // ② 栈式装配嵌套：level 变深开子列表挂进上一层最后一个 li；变浅闭层；
  //    同级但列表组编号不同（Word 的不同列表）也闭层重开，类型随新组判定
  const root = doc.createDocumentFragment()
  const stack: { list: HTMLElement; lastLi: HTMLElement | null; level: number; group: string }[] = []
  for (const it of items) {
    while (stack.length && (stack[stack.length - 1].level > it.level || (stack[stack.length - 1].level === it.level && stack[stack.length - 1].group !== it.group))) stack.pop()
    if (!stack.length || stack[stack.length - 1].level < it.level) {
      const list = doc.createElement(it.ordered ? 'ol' : 'ul')
      const top = stack[stack.length - 1]
      if (top && top.lastLi) top.lastLi.appendChild(list)
      else root.appendChild(list)
      stack.push({ list, lastLi: null, level: it.level, group: it.group })
    }
    stack[stack.length - 1].list.appendChild(it.li)
    stack[stack.length - 1].lastLi = it.li
  }

  // ③ 装配结果按占位插回首块原位
  placeholder.parentElement?.insertBefore(root, placeholder)
  placeholder.remove()
  return doc.body.innerHTML
}
