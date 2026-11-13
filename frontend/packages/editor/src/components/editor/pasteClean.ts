/** 粘贴清洗（Word/WPS/网页富文本 → 编辑器内容 HTML）：
 *  ① 剪掉非内容节点：style/script/meta/link/title、注释、命名空间标签
 *     （o:p、st1:*、w:* 等 Office 专有标签）
 *  ② class 全部剥离（MsoNormal 等无意义）；inline style 白名单保留，
 *     mso-* 声明一律剔除
 *  ③ 不携带有效内联格式的 span 解包（Word 用无意义 span 包裹每个 run）
 *  ④ Word/WPS 场景：空段落剔除（Word 以空段当行距）、不可达图片剔除
 *     （file:/cid: 等本机/邮件内引用粘贴后必然裂图）
 *
 * 纯文本路径：plainTextToHtml 把剪贴板纯文本按行转段落（Ctrl+Shift+V /
 * 粘贴选项「仅文本」共用）。 */

const KEEP_STYLE_PROPS = ['color', 'background-color', 'font-weight', 'font-style', 'text-decoration', 'text-align', 'font-size', 'font-family', 'text-indent', 'line-height', 'width', 'height', 'margin-top', 'margin-bottom', 'margin-left', 'margin-right']

export function isWordHtml(html: string): boolean {
  return /mso-|MsoNormal|w:WordDocument|<w:|<o:|xmlns:o=|WPSOffice/i.test(html)
}

export function cleanPastedHtml(raw: string): string {
  if (typeof document === 'undefined' || !raw) return raw
  const container = document.createElement('div')
  container.innerHTML = raw

  // ① 注释与命名空间/非内容标签
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_COMMENT)
  const comments: Node[] = []
  let node: Node | null
  while ((node = walker.nextNode())) comments.push(node)
  comments.forEach(c => c.parentNode?.removeChild(c))
  container.querySelectorAll('style, script, meta, link, title, xml').forEach(el => el.remove())
  container.querySelectorAll('*').forEach(el => {
    if (el.tagName.includes(':')) el.remove() // o:p / st1:place / w:sectPr …
  })

  // ② 图片：不可达来源剔除（Word 内嵌图粘贴后是 file:/cid:，必然裂图）
  container.querySelectorAll('img').forEach(img => {
    const src = img.getAttribute('src') || ''
    if (!src || /^(file|cid|attachment|res):/i.test(src)) {
      img.remove()
    }
  })

  // ③ span 解包：无有效内联格式即解包（Word 的 run 包裹壳）；含 img 不动
  container.querySelectorAll('span').forEach(span => {
    const style = span.getAttribute('style') || ''
    const keep = KEEP_STYLE_PROPS.some(p => new RegExp(`(^|;)\\s*${p}\\s*:`, 'i').test(style))
    if (!keep && !span.querySelector('img')) {
      span.replaceWith(...Array.from(span.childNodes))
    }
  })

  // ④ 全局：剥 class/dir/lang；style 只留白名单属性（mso-* 全部剔除）。
  //    表格单元格放行 border*：Word/WPS 表格线语义只在 inline border 上，
  //    不放行则粘贴表格全部裸格（无边框观感即「表坏了」）
  container.querySelectorAll('*').forEach(el => {
    el.removeAttribute('class')
    el.removeAttribute('dir')
    el.removeAttribute('lang')
    const isCell = el.tagName === 'TD' || el.tagName === 'TH'
    const style = el.getAttribute('style')
    if (style === null) return
    const cleaned = style
      .split(';')
      .map(decl => decl.trim())
      .filter(decl => {
        if (!decl) return false
        if (/^mso-/i.test(decl)) return false
        const prop = decl.split(':')[0].trim().toLowerCase()
        if (isCell && /^border(-[a-z]+)?$/.test(prop)) return true
        return KEEP_STYLE_PROPS.includes(prop)
      })
      .join('; ')
    if (cleaned) el.setAttribute('style', cleaned)
    else el.removeAttribute('style')
  })

  // ⑤ Word 空段剔除（Word 用空段当行距；正文内的真实空行也按间距语义剪掉）
  if (isWordHtml(raw)) {
    container.querySelectorAll('p, h1, h2, h3, h4, h5, h6').forEach(el => {
      if (!(el.textContent || '').trim() && !el.querySelector('img')) el.remove()
    })
  }

  return container.innerHTML
}

/** 纯文本按行转段落 HTML（空行丢弃；保留 &<> 转义） */
export function plainTextToHtml(text: string): string {
  const escape = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  return text
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .map(line => line.trim())
    .filter(line => line.length > 0)
    .map(line => `<p>${escape(line)}</p>`)
    .join('')
}
