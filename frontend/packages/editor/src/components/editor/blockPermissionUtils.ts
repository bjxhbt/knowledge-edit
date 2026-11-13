export type BlockWritePermissions = Record<string, boolean>

export function generateBlockId() {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID()
  return `b-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

export interface CanWriteBlockOptions {
  blockId: string | null | undefined
  blockOwner: string | null | undefined
  permissions: BlockWritePermissions
  readonly: boolean
  isOwner: boolean
  isAdmin: boolean
  currentUserId: string | null | undefined
}

export function canWriteBlock(options: CanWriteBlockOptions): boolean {
  if (options.readonly) return false
  if (options.isOwner || options.isAdmin) return true
  if (!options.blockId) return false
  if (options.blockOwner && options.currentUserId && options.blockOwner === options.currentUserId) return true
  return options.permissions[options.blockId] === true
}

export interface DocumentBlock {
  blockId: string
  text: string
  ownerId: string | null
  tag: string
  level: number | null
}

export function extractBlocksFromHtml(html: string): DocumentBlock[] {
  if (!html) return []
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const nodes = Array.from(doc.querySelectorAll('[data-block-id]'))
  const seen = new Set<string>()
  const blocks: DocumentBlock[] = []
  for (const node of nodes) {
    const blockId = node.getAttribute('data-block-id') || ''
    if (!blockId || seen.has(blockId)) continue
    seen.add(blockId)
    const tag = node.tagName.toLowerCase()
    const levelMatch = tag.match(/^h([1-6])$/)
    const level = levelMatch ? Number(levelMatch[1]) : null
    const text = (node.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 60)
    blocks.push({ blockId, text, ownerId: node.getAttribute('data-block-owner') || null, tag, level })
  }
  return blocks
}

export interface BlockTreeNode {
  blockId: string
  label: string
  level: number | null
  tag: string
  ownerId: string | null
  children: BlockTreeNode[]
}

/**
 * 把有序 block 列表按标题层级构造成树。
 * 维护"标题栈"：遇标题按 level 弹栈到栈顶 level 严格更小处，作为该处子节点并压栈；
 * 遇段落/列表项作为叶子挂到栈顶标题下（栈空则挂虚拟根）。
 * 层级一律按真实 tag level 计算。
 */
export function buildBlockTree(blocks: DocumentBlock[]): BlockTreeNode[] {
  const root: BlockTreeNode = { blockId: '', label: '', level: null, tag: '', ownerId: null, children: [] }
  const stack: BlockTreeNode[] = []
  for (const b of blocks) {
    const node: BlockTreeNode = {
      blockId: b.blockId,
      label: b.text || (b.level !== null ? '未命名标题' : '（空段落）'),
      level: b.level,
      tag: b.tag,
      ownerId: b.ownerId,
      children: [],
    }
    if (b.level !== null) {
      while (stack.length && (stack[stack.length - 1].level ?? 0) >= b.level) stack.pop()
      const parent = stack.length ? stack[stack.length - 1] : root
      parent.children.push(node)
      stack.push(node)
    } else {
      const parent = stack.length ? stack[stack.length - 1] : root
      parent.children.push(node)
    }
  }
  return root.children
}
