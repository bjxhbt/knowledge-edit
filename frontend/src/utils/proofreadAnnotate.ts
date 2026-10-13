import type { ProofreadIssue } from '../api/modules/proofread'

export interface AnnotatedResult {
  annotatedHtml: string
  matched: ProofreadIssue[]
  unmatched: ProofreadIssue[]
}

interface NodeEntry {
  node: Text
  start: number
  end: number
}

/**
 * Annotate HTML document with proofread marks using DOM-based text node search.
 * Only matches inside actual text content — never inside tags, attributes, or existing annotations.
 */
export function annotateHtml(html: string, issues: ProofreadIssue[]): AnnotatedResult {
  if (!issues.length || !html) {
    return { annotatedHtml: html, matched: [], unmatched: [] }
  }

  const container = document.createElement('div')
  container.innerHTML = html

  const matched: ProofreadIssue[] = []
  const unmatched: ProofreadIssue[] = []

  const sorted = issues
    .map((issue, idx) => ({ issue, idx }))
    .filter(({ issue }) => {
      if (issue._status === 'adopted' || issue._status === 'ignored') return false
      return !!(issue.original && issue.suggestion)
    })
    .sort((a, b) => b.issue.original.length - a.issue.original.length)

  for (const { issue, idx } of sorted) {
    const original = issue.original.trim()
    if (!original) continue

    const found = annotateInContainer(container, original, issue.suggestion.trim(), idx)
    if (found) {
      issue._matched = true
      issue._idx = idx
      if (!issue._status) issue._status = 'pending'
      matched.push(issue)
    } else {
      issue._matched = false
      issue._idx = idx
      if (!issue._status) issue._status = 'pending'
      unmatched.push(issue)
    }
  }

  return { annotatedHtml: container.innerHTML, matched, unmatched }
}

function annotateInContainer(container: HTMLElement, original: string, suggestion: string, idx: number): boolean {
  const textNodes = collectTextNodes(container)
  if (!textNodes.length) return false

  const { fullText, nodeMap } = buildTextMap(textNodes)

  let pos = fullText.indexOf(original)
  let actualOriginal = original

  if (pos === -1) {
    const lowerFull = fullText.toLowerCase()
    const lowerPos = lowerFull.indexOf(original.toLowerCase())
    if (lowerPos === -1) return false
    pos = lowerPos
    actualOriginal = fullText.substring(pos, pos + original.length)
  }

  return replaceAtPosition(nodeMap, pos, actualOriginal, suggestion, idx)
}

function collectTextNodes(container: HTMLElement): Text[] {
  const nodes: Text[] = []
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT)
  while (walker.nextNode()) {
    const node = walker.currentNode as Text
    let el = node.parentElement
    let skip = false
    while (el && el !== container) {
      if (el.classList?.contains('pf-mark')) {
        skip = true
        break
      }
      el = el.parentElement
    }
    if (!skip && (node.textContent || '').length > 0) {
      nodes.push(node)
    }
  }
  return nodes
}

function buildTextMap(textNodes: Text[]): { fullText: string; nodeMap: NodeEntry[] } {
  let fullText = ''
  const nodeMap: NodeEntry[] = []
  for (const node of textNodes) {
    const start = fullText.length
    fullText += node.textContent || ''
    nodeMap.push({ node, start, end: fullText.length })
  }
  return { fullText, nodeMap }
}

function replaceAtPosition(nodeMap: NodeEntry[], pos: number, original: string, suggestion: string, idx: number): boolean {
  const endPos = pos + original.length

  let startEntry: NodeEntry | null = null
  let endEntry: NodeEntry | null = null

  for (const entry of nodeMap) {
    if (entry.start <= pos && entry.end > pos) startEntry = entry
    if (entry.start < endPos && entry.end >= endPos) endEntry = entry
  }

  if (!startEntry || !endEntry) return false
  // Cross-node matches are too complex, skip them
  if (startEntry !== endEntry) return false

  const node = startEntry.node
  const text = node.textContent || ''
  const localStart = pos - startEntry.start
  const localEnd = localStart + original.length

  const before = text.substring(0, localStart)
  const after = text.substring(localEnd)

  const mark = document.createElement('span')
  mark.className = 'pf-mark'
  mark.dataset.idx = String(idx)

  const del = document.createElement('span')
  del.className = 'pf-del'
  del.textContent = original

  const ins = document.createElement('span')
  ins.className = 'pf-ins'
  ins.textContent = suggestion

  mark.appendChild(del)
  mark.appendChild(ins)

  const parent = node.parentNode!
  if (before) parent.insertBefore(document.createTextNode(before), node)
  parent.insertBefore(mark, node)
  if (after) parent.insertBefore(document.createTextNode(after), node)
  parent.removeChild(node)

  return true
}

/**
 * Accept a suggestion: remove its annotation from HTML and replace original with suggestion.
 */
export function acceptAnnotation(html: string, issueIdx: number): string {
  const container = document.createElement('div')
  container.innerHTML = html

  const mark = container.querySelector(`.pf-mark[data-idx="${issueIdx}"]`)
  if (!mark) return html

  const ins = mark.querySelector('.pf-ins')
  const text = ins?.textContent || ''
  mark.replaceWith(document.createTextNode(text))

  return container.innerHTML
}

/**
 * Reject a suggestion: remove its annotation from HTML but keep the original text.
 */
export function rejectAnnotation(html: string, issueIdx: number): string {
  const container = document.createElement('div')
  container.innerHTML = html

  const mark = container.querySelector(`.pf-mark[data-idx="${issueIdx}"]`)
  if (!mark) return html

  const del = mark.querySelector('.pf-del')
  const text = del?.textContent || ''
  mark.replaceWith(document.createTextNode(text))

  return container.innerHTML
}
