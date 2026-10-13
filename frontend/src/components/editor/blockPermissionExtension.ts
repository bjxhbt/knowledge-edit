import { Extension } from '@tiptap/core'
import { Plugin, PluginKey, type Transaction } from '@tiptap/pm/state'
import { Decoration, DecorationSet } from '@tiptap/pm/view'
import type { Node as ProseMirrorNode } from '@tiptap/pm/model'
import { ySyncPluginKey } from 'y-prosemirror'
import { canWriteBlock, generateBlockId, type BlockWritePermissions } from './blockPermissionUtils'

const BLOCK_TYPES = new Set(['paragraph', 'heading', 'listItem'])

function isBlockNode(node: ProseMirrorNode) {
  return BLOCK_TYPES.has(node.type.name)
}

interface BlockRef {
  blockId: string
  blockOwner: string | null
}

interface PermissionContext {
  permissions: BlockWritePermissions
  readonly: boolean
  isOwner: boolean
  isAdmin: boolean
  currentUserId: string | null
}

function addBlockRef(refs: Map<string, BlockRef>, node: ProseMirrorNode | null | undefined) {
  if (!node || !isBlockNode(node)) return
  const blockId = node.attrs.blockId as string | null | undefined
  if (!blockId) return
  if (!refs.has(blockId)) {
    refs.set(blockId, {
      blockId,
      blockOwner: (node.attrs.blockOwner as string | null | undefined) ?? null,
    })
  }
}

function mergeBlockRef(refs: Map<string, BlockRef>, ref: BlockRef) {
  if (!refs.has(ref.blockId)) refs.set(ref.blockId, ref)
}

function addAncestorBlockRefs(refs: Map<string, BlockRef>, doc: ProseMirrorNode, pos: number) {
  const resolved = doc.resolve(Math.max(0, Math.min(pos, doc.content.size)))
  for (let depth = resolved.depth; depth > 0; depth -= 1) {
    addBlockRef(refs, resolved.node(depth))
  }
}

function addBlockPositions(positions: Map<number, ProseMirrorNode>, doc: ProseMirrorNode, from: number, to: number) {
  const start = Math.max(0, Math.min(from, doc.content.size))
  const end = Math.max(0, Math.min(to, doc.content.size))
  for (const pos of [start, end]) {
    const resolved = doc.resolve(pos)
    for (let depth = resolved.depth; depth > 0; depth -= 1) {
      const node = resolved.node(depth)
      if (isBlockNode(node)) positions.set(resolved.before(depth), node)
    }
  }
  doc.nodesBetween(start, end, (node, pos) => {
    if (isBlockNode(node)) positions.set(pos, node)
  })
}

function blockIdIndex(doc: ProseMirrorNode) {
  const counts = new Map<string, number>()
  const firstPos = new Map<string, number>()
  doc.descendants((node, pos) => {
    if (!isBlockNode(node)) return
    const blockId = node.attrs.blockId as string | null | undefined
    if (!blockId) return
    counts.set(blockId, (counts.get(blockId) || 0) + 1)
    if (!firstPos.has(blockId)) firstPos.set(blockId, pos)
  })
  return { counts, firstPos }
}

function rangeBlockRefs(doc: ProseMirrorNode, from: number, to: number): Map<string, BlockRef> {
  const refs = new Map<string, BlockRef>()
  addAncestorBlockRefs(refs, doc, from)
  addAncestorBlockRefs(refs, doc, to)
  doc.nodesBetween(Math.max(0, from), Math.min(to, doc.content.size), node => {
    addBlockRef(refs, node)
  })
  return refs
}

/** 选区覆盖的块引用（含祖先）：供编辑器 UI 层做选区可写性预校验（划词 AI/右键菜单禁用态）。 */
export function selectionBlockRefs(doc: ProseMirrorNode, from: number, to: number) {
  return rangeBlockRefs(doc, from, to)
}

function changedRangeBlockRefs(before: ProseMirrorNode, after: ProseMirrorNode, oldStart: number, oldEnd: number, newStart: number, newEnd: number): Map<string, BlockRef> {
  const refs = new Map<string, BlockRef>()
  for (const ref of rangeBlockRefs(before, oldStart, oldEnd).values()) mergeBlockRef(refs, ref)
  for (const ref of rangeBlockRefs(after, newStart, newEnd).values()) mergeBlockRef(refs, ref)
  return refs
}

function isAllowed(refs: Map<string, BlockRef>, ctx: PermissionContext): boolean {
  if (!refs.size) return true
  for (const ref of refs.values()) {
    if (!canWriteBlock({ blockId: ref.blockId, blockOwner: ref.blockOwner, ...ctx })) return false
  }
  return true
}

function markMissingOrDuplicateBlockIds(transaction: Transaction, doc: ProseMirrorNode, from: number, to: number, isLocal: boolean, userId: string | null) {
  let changed = false
  const positions = new Map<number, ProseMirrorNode>()
  addBlockPositions(positions, doc, from, to)
  const { counts, firstPos } = blockIdIndex(doc)
  for (const [pos, node] of positions.entries()) {
    const blockId = node.attrs.blockId as string | null | undefined
    const blockOwner = node.attrs.blockOwner as string | null | undefined
    let nextBlockId: string | null = null
    // splitOffDuplicate：原段落被回车/复制拆分出的「第二个」重复 blockId 节点，
    // 需要另起 blockId 并改盖 owner——否则它会继承原段落的 owner，让回车者丧失编辑权。
    let splitOffDuplicate = false
    if (!blockId) nextBlockId = generateBlockId()
    else if ((counts.get(blockId) || 0) > 1 && firstPos.get(blockId) !== pos) {
      nextBlockId = generateBlockId()
      splitOffDuplicate = true
    }
    if (!nextBlockId) continue
    const attrs: Record<string, unknown> = { ...node.attrs, blockId: nextBlockId }
    if (isLocal && userId && (splitOffDuplicate || !blockOwner)) attrs.blockOwner = userId
    transaction.setNodeMarkup(pos, undefined, attrs)
    changed = true
  }
  return changed
}

function createReadonlyDecorations(doc: ProseMirrorNode, ctx: PermissionContext): DecorationSet {
  const decorations: Decoration[] = []
  doc.descendants((node, pos) => {
    if (!isBlockNode(node)) return
    const blockId = node.attrs.blockId as string | null | undefined
    const blockOwner = (node.attrs.blockOwner as string | null | undefined) ?? null
    if (!canWriteBlock({ blockId, blockOwner, ...ctx })) {
      decorations.push(Decoration.node(pos, pos + node.nodeSize, { class: 'block-readonly', title: '当前用户无该段落编辑权限' }))
    }
  })
  return DecorationSet.create(doc, decorations)
}

function permissionSignature(ctx: PermissionContext) {
  return JSON.stringify(ctx)
}

interface BlockPermissionPluginState {
  decorations: DecorationSet
  signature: string
}

const blockPermissionPluginKey = new PluginKey<BlockPermissionPluginState>('blockPermissionGuard')

export const BlockAttributes = Extension.create({
  name: 'blockAttributes',
  addGlobalAttributes() {
    return [
      {
        types: ['paragraph', 'heading', 'listItem'],
        attributes: {
          blockId: {
            default: null,
            parseHTML: element => element.getAttribute('data-block-id'),
            renderHTML: attributes => (attributes.blockId ? { 'data-block-id': attributes.blockId } : {}),
          },
          blockOwner: {
            default: null,
            parseHTML: element => element.getAttribute('data-block-owner'),
            renderHTML: attributes => (attributes.blockOwner ? { 'data-block-owner': attributes.blockOwner } : {}),
          },
        },
      },
    ]
  },
})

export function createBlockPermissionGuard(options: { getPermissions: () => BlockWritePermissions; getReadonly: () => boolean; getIsOwner: () => boolean; getUserId?: () => string | null; getIsAdmin?: () => boolean }) {
  const getUserId = options.getUserId ?? (() => null)
  const getIsAdmin = options.getIsAdmin ?? (() => false)
  const buildContext = (): PermissionContext => ({
    permissions: options.getPermissions(),
    readonly: options.getReadonly(),
    isOwner: options.getIsOwner(),
    isAdmin: getIsAdmin(),
    currentUserId: getUserId(),
  })
  return Extension.create({
    name: 'blockPermissionGuard',
    addProseMirrorPlugins() {
      return [
        new Plugin({
          key: blockPermissionPluginKey,
          appendTransaction(transactions, _oldState, newState) {
            const docChangedTransactions = transactions.filter(transaction => transaction.docChanged)
            if (!docChangedTransactions.length) return null
            // some()：批次只要含任意本地事务即视为本地批次，以便为新建段落盖章创建者；
            // 远程同步到达的段落已携带创建者端的 blockOwner，不会被此处错误认领。
            const isLocalBatch = docChangedTransactions.some(transaction => !transaction.getMeta(ySyncPluginKey))
            // 纯远程批次不补章：挂载期 _forceRerender 渲染空房间产生的 schema 默认空段落
            // 即纯远程批次（事务带 ySync meta），若在此补随机 blockId，会让 y-prosemirror
            // 判定「文档相对默认值发生变化」而把空段落写回空房间，随即 initialized 被误置、
            // 导入的初始内容永不灌入（打开即空白）。远程到达的无 blockId 段落（历史遗留）
            // 不在本地补章：并发补随机 UUID 会互相冲突，可写性由 owner/admin 直通兜底。
            if (!isLocalBatch) return null
            const userId = getUserId()
            const transaction = newState.tr
            let changed = false
            for (const sourceTransaction of docChangedTransactions) {
              for (const step of sourceTransaction.steps) {
                step.getMap().forEach((_oldStart, _oldEnd, newStart, newEnd) => {
                  changed = markMissingOrDuplicateBlockIds(transaction, newState.doc, newStart, newEnd, isLocalBatch, userId) || changed
                })
              }
            }
            return changed ? transaction : null
          },
          filterTransaction(transaction, state) {
            if (!transaction.docChanged) return true
            // 远程同步/undo/快照事务必须放行：这些事务把共享 Yjs 文档加载进本地编辑器；
            // 拦截它们会让协作者看不到内容，并导致 ProseMirror 与 Yjs 文档偏离，
            // y-prosemirror 随后会用（空的）本地状态覆盖共享文档，从而清空整个文档。
            // 段落权限拦截只作用于当前用户的本地编辑。
            if (transaction.getMeta(ySyncPluginKey)) return true
            const ctx = buildContext()
            let inspected = false
            for (const step of transaction.steps) {
              let stepAllowed = true
              step.getMap().forEach((oldStart, oldEnd, newStart, newEnd) => {
                inspected = true
                const refs = changedRangeBlockRefs(state.doc, transaction.doc, oldStart, oldEnd, newStart, newEnd)
                if (!isAllowed(refs, ctx)) stepAllowed = false
              })
              if (!stepAllowed) return false
            }
            if (!inspected && !isAllowed(rangeBlockRefs(state.doc, state.selection.from, state.selection.to), ctx)) return false
            return true
          },
          props: {
            decorations(state) {
              return this.getState(state)?.decorations || DecorationSet.empty
            },
          },
          state: {
            init(_, state): BlockPermissionPluginState {
              const ctx = buildContext()
              return { decorations: createReadonlyDecorations(state.doc, ctx), signature: permissionSignature(ctx) }
            },
            apply(transaction, value, _oldState, newState): BlockPermissionPluginState {
              const ctx = buildContext()
              const signature = permissionSignature(ctx)
              if (!transaction.docChanged && signature === value.signature) return value
              return { decorations: createReadonlyDecorations(newState.doc, ctx), signature }
            },
          },
        }),
      ]
    },
  })
}
