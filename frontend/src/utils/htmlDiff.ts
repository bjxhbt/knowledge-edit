/**
 * Client-side HTML diff engine for change tracking.
 * Compares two HTML strings at block level, then character level within changed blocks.
 *
 * Key design: uses fuzzy matching (similarity score) so that paragraphs rewritten by AI
 * are detected as "replace" (showing inline char-level diff) rather than "delete + insert".
 */

export interface Block {
  tag: string
  text: string
  html: string
  index: number
}

export interface InlineDiff {
  type: 'equal' | 'insert' | 'delete' | 'replace'
  text: string
}

export interface BlockDiff {
  type: 'equal' | 'insert' | 'delete' | 'replace'
  changeId: string
  oldBlock?: Block
  newBlock?: Block
  inlineDiffs?: InlineDiff[]
  accepted?: boolean | null // null = pending, true = accepted, false = rejected
}

export interface DiffResult {
  blocks: BlockDiff[]
  stats: {
    total: number
    equal: number
    inserted: number
    deleted: number
    replaced: number
  }
}

let changeCounter = 0

function nextChangeId(): string {
  return `chg_${++changeCounter}_${Date.now()}`
}

/**
 * Parse HTML string into blocks (top-level elements).
 */
export function parseHtmlToBlocks(html: string): Block[] {
  const parser = new DOMParser()
  const doc = parser.parseFromString(`<div>${html}</div>`, 'text/html')
  const container = doc.body.firstChild as HTMLElement
  const blocks: Block[] = []

  container.childNodes.forEach((node, index) => {
    if (node.nodeType === Node.TEXT_NODE) {
      const text = node.textContent?.trim() || ''
      if (text) {
        blocks.push({ tag: 'p', text, html: `<p>${escapeHtml(text)}</p>`, index })
      }
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      const el = node as HTMLElement
      blocks.push({
        tag: el.tagName.toLowerCase(),
        text: el.textContent?.trim() || '',
        html: el.outerHTML,
        index,
      })
    }
  })

  return blocks
}

// ---- Similarity helpers ----

/**
 * Compute similarity ratio [0, 1] between two strings using bigram overlap.
 * Fast O(n) approximation — no need for full LCS here.
 */
function bigramSimilarity(a: string, b: string): number {
  if (a === b) return 1
  if (!a.length || !b.length) return 0

  const bigramsA = new Set<string>()
  for (let i = 0; i < a.length - 1; i++) {
    bigramsA.add(a.substring(i, i + 2))
  }
  let overlap = 0
  for (let i = 0; i < b.length - 1; i++) {
    if (bigramsA.has(b.substring(i, i + 2))) overlap++
  }
  return (2 * overlap) / (a.length - 1 + b.length - 1)
}

/**
 * True LCS length between two strings (character level).
 * Used for precise similarity when bigram says "close enough".
 */
function lcsLength(a: string, b: string): number {
  const m = a.length,
    n = b.length
  // Use rolling rows to save memory
  let prev = new Uint16Array(n + 1)
  let curr = new Uint16Array(n + 1)
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      curr[j] = a[i - 1] === b[j - 1] ? prev[j - 1] + 1 : Math.max(prev[j], curr[j - 1])
    }
    ;[prev, curr] = [curr, prev]
    curr.fill(0)
  }
  return prev[n]
}

/** Threshold above which two blocks are considered a "replace" (modify) rather than delete+insert */
const SIMILARITY_THRESHOLD = 0.35

/**
 * Precompute similarity matrix between old and new blocks.
 * Uses a two-pass approach: fast bigram filter, then precise LCS only for promising pairs.
 */
function precomputeSimilarity(oldBlocks: Block[], newBlocks: Block[]): number[][] {
  const m = oldBlocks.length
  const n = newBlocks.length
  const sim: number[][] = Array.from({ length: m }, () => new Array(n).fill(0))

  // Pass 1: cheap bigram similarity
  const candidates: Array<{ i: number; j: number; bigram: number }> = []
  for (let i = 0; i < m; i++) {
    for (let j = 0; j < n; j++) {
      const a = oldBlocks[i].text
      const b = newBlocks[j].text
      if (a === b) {
        sim[i][j] = 1
      } else if (a && b) {
        const lenRatio = Math.min(a.length, b.length) / Math.max(a.length, b.length)
        if (lenRatio >= 0.3) {
          const bg = bigramSimilarity(a, b)
          if (bg >= 0.25) {
            candidates.push({ i, j, bigram: bg })
          }
        }
      }
    }
  }

  // Pass 2: precise LCS only for candidates
  for (const c of candidates) {
    const a = oldBlocks[c.i].text
    const b = newBlocks[c.j].text
    // Skip if bigram is already very high (likely close to exact)
    if (c.bigram >= 0.85) {
      sim[c.i][c.j] = c.bigram // good enough
    } else {
      const lcs = lcsLength(a, b)
      sim[c.i][c.j] = (2 * lcs) / (a.length + b.length)
    }
  }

  return sim
}

/**
 * Compute diff between two block arrays using fuzzy matching.
 */
export function diffBlocks(oldBlocks: Block[], newBlocks: Block[]): DiffResult {
  const blocks: BlockDiff[] = []
  const m = oldBlocks.length
  const n = newBlocks.length

  // Precompute all pairwise similarities
  const simMatrix = precomputeSimilarity(oldBlocks, newBlocks)

  // Build DP matrix
  const dp: number[][] = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0))
  const match: (number | null)[][] = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(null))

  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      const sim = simMatrix[i - 1][j - 1]
      const matchScore = sim >= SIMILARITY_THRESHOLD ? sim : 0

      const matchVal = dp[i - 1][j - 1] + matchScore
      const delVal = dp[i - 1][j]
      const insVal = dp[i][j - 1]

      if (matchVal >= delVal && matchVal >= insVal && matchScore > 0) {
        dp[i][j] = matchVal
        match[i][j] = sim >= 0.95 ? 1 : 2 // 1 = equal, 2 = replace (fuzzy match)
      } else if (delVal >= insVal) {
        dp[i][j] = delVal
        match[i][j] = 0 // delete
      } else {
        dp[i][j] = insVal
        match[i][j] = 0 // insert
      }
    }
  }

  // Backtrack to get operations
  type Op = { type: 'equal' | 'replace' | 'delete' | 'insert'; oi: number; ni: number }
  const ops: Op[] = []
  let i = m,
    j = n
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && (match[i][j] === 1 || match[i][j] === 2)) {
      ops.unshift({
        type: match[i][j] === 1 ? 'equal' : 'replace',
        oi: i - 1,
        ni: j - 1,
      })
      i--
      j--
    } else if (i > 0 && (j === 0 || dp[i - 1][j] >= dp[i][j - 1])) {
      ops.unshift({ type: 'delete', oi: i - 1, ni: -1 })
      i--
    } else {
      ops.unshift({ type: 'insert', oi: -1, ni: j - 1 })
      j--
    }
  }

  // Build BlockDiff list
  for (const op of ops) {
    if (op.type === 'equal') {
      blocks.push({
        type: 'equal',
        changeId: '',
        oldBlock: oldBlocks[op.oi],
        newBlock: newBlocks[op.ni],
      })
    } else if (op.type === 'replace') {
      const oldB = oldBlocks[op.oi]
      const newB = newBlocks[op.ni]
      blocks.push({
        type: 'replace',
        changeId: nextChangeId(),
        oldBlock: oldB,
        newBlock: newB,
        inlineDiffs: diffInline(oldB.text, newB.text),
        accepted: null,
      })
    } else if (op.type === 'delete') {
      blocks.push({
        type: 'delete',
        changeId: nextChangeId(),
        oldBlock: oldBlocks[op.oi],
        accepted: null,
      })
    } else {
      blocks.push({
        type: 'insert',
        changeId: nextChangeId(),
        newBlock: newBlocks[op.ni],
        accepted: null,
      })
    }
  }

  const stats = {
    total: blocks.length,
    equal: blocks.filter(b => b.type === 'equal').length,
    inserted: blocks.filter(b => b.type === 'insert').length,
    deleted: blocks.filter(b => b.type === 'delete').length,
    replaced: blocks.filter(b => b.type === 'replace').length,
  }

  return { blocks, stats }
}

/**
 * Character-level inline diff using LCS.
 */
export function diffInline(textA: string, textB: string): InlineDiff[] {
  if (textA === textB) {
    return [{ type: 'equal', text: textA }]
  }
  if (!textA) return [{ type: 'insert', text: textB }]
  if (!textB) return [{ type: 'delete', text: textA }]

  const diffs: InlineDiff[] = []
  const a = textA.split('')
  const b = textB.split('')

  const m = a.length,
    n = b.length
  const dp: number[][] = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0))

  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      if (a[i - 1] === b[j - 1]) {
        dp[i][j] = dp[i - 1][j - 1] + 1
      } else {
        dp[i][j] = Math.max(dp[i - 1][j], dp[i][j - 1])
      }
    }
  }

  // Backtrack
  let i = m,
    j = n
  const ops: Array<{ type: string; char: string }> = []

  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && a[i - 1] === b[j - 1]) {
      ops.unshift({ type: 'equal', char: a[i - 1] })
      i--
      j--
    } else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) {
      ops.unshift({ type: 'insert', char: b[j - 1] })
      j--
    } else {
      ops.unshift({ type: 'delete', char: a[i - 1] })
      i--
    }
  }

  // Merge consecutive same-type ops
  let currentType: string = ops[0]?.type || ''
  let currentText = ''
  for (const op of ops) {
    if (op.type === currentType) {
      currentText += op.char
    } else {
      if (currentText) {
        diffs.push({ type: currentType as InlineDiff['type'], text: currentText })
      }
      currentType = op.type
      currentText = op.char
    }
  }
  if (currentText) {
    diffs.push({ type: currentType as InlineDiff['type'], text: currentText })
  }

  return diffs
}

/**
 * Render diff result as HTML with change markers.
 */
export function renderDiffAsHtml(result: DiffResult): string {
  const parts: string[] = []

  for (const block of result.blocks) {
    if (block.type === 'equal') {
      parts.push(block.newBlock?.html || '')
    } else if (block.type === 'insert') {
      parts.push(`<div class="gov-diff-insert" data-change-id="${block.changeId}">${block.newBlock?.html || ''}</div>`)
    } else if (block.type === 'delete') {
      parts.push(`<div class="gov-diff-delete" data-change-id="${block.changeId}">${block.oldBlock?.html || ''}</div>`)
    } else if (block.type === 'replace') {
      const innerHtml = renderInlineDiffs(block.inlineDiffs || [])
      parts.push(`<div class="gov-diff-replace" data-change-id="${block.changeId}"><span class="gov-diff-content">${innerHtml}</span></div>`)
    }
  }

  return parts.join('\n')
}

function renderInlineDiffs(diffs: InlineDiff[]): string {
  return diffs
    .map(d => {
      if (d.type === 'equal') return escapeHtml(d.text)
      if (d.type === 'delete') return `<span class="gov-diff-old">${escapeHtml(d.text)}</span>`
      if (d.type === 'insert') return `<span class="gov-diff-new">${escapeHtml(d.text)}</span>`
      return escapeHtml(d.text)
    })
    .join('')
}

/**
 * Apply accept/reject for a single change.
 */
export function applyAcceptReject(result: DiffResult, changeId: string, action: 'accept' | 'reject'): DiffResult {
  const newBlocks = result.blocks.map(block => {
    if (block.changeId !== changeId) return block
    return { ...block, accepted: action === 'accept' }
  })
  return { ...result, blocks: newBlocks }
}

/**
 * Accept all changes.
 */
export function acceptAll(result: DiffResult): DiffResult {
  const newBlocks = result.blocks.map(block => {
    if (block.type === 'equal') return block
    return { ...block, accepted: true }
  })
  return { ...result, blocks: newBlocks }
}

/**
 * Reject all changes.
 */
export function rejectAll(result: DiffResult): DiffResult {
  const newBlocks = result.blocks.map(block => {
    if (block.type === 'equal') return block
    return { ...block, accepted: false }
  })
  return { ...result, blocks: newBlocks }
}

/**
 * Resolve the final HTML from a diff result after accept/reject decisions.
 */
export function resolveDiff(result: DiffResult): string {
  const parts: string[] = []

  for (const block of result.blocks) {
    if (block.type === 'equal') {
      parts.push(block.newBlock?.html || '')
    } else if (block.accepted === true) {
      // Accepted: keep the new version
      if (block.type === 'insert' || block.type === 'replace') {
        parts.push(block.newBlock?.html || '')
      }
      // For delete, accepted means we remove it (skip)
    } else if (block.accepted === false) {
      // Rejected: keep the old version
      if (block.type === 'delete' || block.type === 'replace') {
        parts.push(block.oldBlock?.html || '')
      }
      // For insert, rejected means we don't add it (skip)
    } else {
      // Pending: treat as accepted by default
      if (block.type === 'insert' || block.type === 'replace') {
        parts.push(block.newBlock?.html || '')
      }
    }
  }

  return parts.join('\n')
}

function escapeHtml(text: string): string {
  const div = document.createElement('div')
  div.textContent = text
  return div.innerHTML
}

/**
 * Check if a block looks like a title (heading tag or short first paragraph).
 */
function isTitleLikeBlock(block: Block | undefined): boolean {
  if (!block) return false
  if (/^h[1-6]$/.test(block.tag)) return true
  if (block.tag === 'p' && block.text.length <= 60 && block.text.length > 0) return true
  return false
}

/**
 * Force the first block to stay as 'equal' (unchanged) in the diff result.
 * If the old first block looks like a title and it was changed, replace it back
 * with the original old block as 'equal'.
 */
export function preserveFirstBlockAsEqual(result: DiffResult, oldBlocks: Block[], newBlocks: Block[]): DiffResult {
  if (result.blocks.length === 0) return result

  const first = result.blocks[0]
  if (first.type === 'equal') return result

  const oldFirst = oldBlocks[0]
  if (!oldFirst || !isTitleLikeBlock(oldFirst)) return result

  // The first block was changed but looks like a title — force it to 'equal' using old version
  const forcedBlock: BlockDiff = {
    type: 'equal',
    changeId: '',
    oldBlock: oldFirst,
    newBlock: oldFirst,
  }

  const newBlocksList = [forcedBlock, ...result.blocks.slice(1)]

  const stats = {
    total: newBlocksList.length,
    equal: newBlocksList.filter(b => b.type === 'equal').length,
    inserted: newBlocksList.filter(b => b.type === 'insert').length,
    deleted: newBlocksList.filter(b => b.type === 'delete').length,
    replaced: newBlocksList.filter(b => b.type === 'replace').length,
  }

  return { blocks: newBlocksList, stats }
}

/**
 * Force all heading blocks (h1-h6) to stay as 'equal' in the diff result,
 * preserving the original heading text. Used when "保持大纲不变" is enabled.
 */
export function preserveAllHeadings(result: DiffResult, oldBlocks: Block[]): DiffResult {
  if (result.blocks.length === 0) return result

  // Check if there are any headings at all
  const hasHeadings = oldBlocks.some(b => /^h[1-6]$/.test(b.tag))
  if (!hasHeadings) return result

  const newBlocksList = result.blocks.map(block => {
    // Only preserve non-equal blocks whose oldBlock is a heading
    if (block.type === 'equal') return block
    const ob = block.oldBlock
    if (!ob || !/^h[1-6]$/.test(ob.tag)) return block
    // Force this heading to stay as original
    return {
      type: 'equal' as const,
      changeId: '',
      oldBlock: ob,
      newBlock: ob,
    }
  })

  const stats = {
    total: newBlocksList.length,
    equal: newBlocksList.filter(b => b.type === 'equal').length,
    inserted: newBlocksList.filter(b => b.type === 'insert').length,
    deleted: newBlocksList.filter(b => b.type === 'delete').length,
    replaced: newBlocksList.filter(b => b.type === 'replace').length,
  }

  return { blocks: newBlocksList, stats }
}

/**
 * Check if all non-equal blocks have been decided (accepted or rejected).
 */
export function allDecided(result: DiffResult): boolean {
  return result.blocks.every(b => b.type === 'equal' || b.accepted !== null)
}

/**
 * Count pending (undecided) blocks.
 */
export function pendingCount(result: DiffResult): number {
  return result.blocks.filter(b => b.type !== 'equal' && b.accepted === null).length
}
