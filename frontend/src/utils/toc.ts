export interface TocEntry {
  level: number
  text: string
  /** 来源类型：h（h1~h6）、strong（strong/b 标签）、text（纯文本编号） */
  source?: 'h' | 'strong' | 'text'
}

/* 检测文本是否匹配编号规则，返回对应层级（0 表示不匹配） */
function matchNumberedPattern(text: string): number {
  const patterns: [number, RegExp][] = [
    [1, /^\s*第[一二三四五六七八九十百千\d]+[章节条部篇编]/],
    [1, /^\s*[一二三四五六七八九十百千]+[、．.](?=\S)/],
    [2, /^\s*[（(][一二三四五六七八九十百千]+[）)]/],
    [3, /^\s*\d+[、．.](?=\S)/],
    [4, /^\s*[（(]\d+[）)]/],
  ]
  for (const [level, pattern] of patterns) {
    if (pattern.test(text)) return level
  }
  return 0
}

/* 三级递进提取目录：h1~h6 → strong/b 编号 → innerText 纯文本 */
export function smartExtractToc(html: string): TocEntry[] {
  const parser = new DOMParser()
  const doc = parser.parseFromString(html, 'text/html')
  const seenTexts = new Set<string>()
  const toc: TocEntry[] = []

  /* 优先级1：从 h1~h6 标签提取，保留原始层级 */
  for (let i = 1; i <= 6; i++) {
    const headings = doc.querySelectorAll(`h${i}`)
    headings.forEach(h => {
      const text = h.textContent?.trim()
      if (text && !seenTexts.has(text)) {
        seenTexts.add(text)
        toc.push({ level: i, text, source: 'h' })
      }
    })
  }
  if (toc.length) return toc

  /* 优先级2：从 <strong>/<b> 标签中提取带编号的标题 */
  const strongElements = doc.querySelectorAll('strong, b')
  strongElements.forEach(el => {
    const text = el.textContent?.trim()
    if (!text || seenTexts.has(text)) return
    const level = matchNumberedPattern(text)
    if (level) {
      seenTexts.add(text)
      toc.push({ level, text, source: 'strong' })
    } else if (/^\s*第?[一二三四五六七八九十百千]+\s*$/.test(text)) {
      // 纯中文数字也认（如 <strong>一</strong>）
      seenTexts.add(text)
      toc.push({ level: 1, text, source: 'strong' })
    }
  })
  if (toc.length) return toc

  /* 优先级3：剥离 HTML 标签后按纯文本编号规则提取 */
  const text = doc.body?.innerText || ''
  const lines = text.split('\n')
  for (const line of lines) {
    const stripped = line.trim()
    if (!stripped || seenTexts.has(stripped)) continue
    const level = matchNumberedPattern(stripped)
    if (level) {
      seenTexts.add(stripped)
      toc.push({ level, text: stripped, source: 'text' })
    }
  }
  return toc
}
