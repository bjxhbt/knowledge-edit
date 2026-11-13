/**
 * 从文档 HTML 提取 h1 标题文本（用于文件名/文档标题自动同步）。
 *
 * 不能用「正则截 h1 + 剥标签」：粘贴自 Word/WPS 的标题常含 &nbsp; 等
 * 实体，剥标签后原样留在字符串里，文件名里显示成字面 "&nbsp;"。这里
 * 经 DOM 解码实体，再把不间断空格/连续空白归一为单个普通空格。
 */
export function extractH1Title(html: string): string {
  if (!html) return ''
  const match = html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)
  if (!match) return ''
  if (typeof document === 'undefined') {
    // SSR 兜底：常见实体手工解码
    return match[1]
      .replace(/<[^>]+>/g, '')
      .replace(/&nbsp;/g, ' ')
      .replace(/&amp;/g, '&')
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/\u00A0/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
  }
  const container = document.createElement('div')
  container.innerHTML = match[1]
  return (container.textContent || '')
    .replace(/\u00A0/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}
