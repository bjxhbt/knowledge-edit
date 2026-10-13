import { Mark } from '@tiptap/core'
import { Plugin, PluginKey, TextSelection, type Transaction } from '@tiptap/pm/state'
import { AddMarkStep, ReplaceStep, RemoveMarkStep } from '@tiptap/pm/transform'
import { Fragment, type Node as ProseMirrorNode, type Schema, type Slice } from '@tiptap/pm/model'

export type TrackChangeType = 'inserted' | 'deleted' | 'restyled'

// 把留痕时间格式化为简洁的本地展示（YYYY-MM-DD HH:mm），用于悬浮 tooltip
function formatTrackTime(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export const TrackChange = Mark.create({
  name: 'trackChange',
  inclusive: false,
  addAttributes() {
    return {
      type: {
        default: 'inserted',
        parseHTML: element => element.getAttribute('data-track-change') || 'inserted',
        renderHTML: attributes => ({ 'data-track-change': attributes.type }),
      },
      authorId: {
        default: null,
        parseHTML: element => element.getAttribute('data-track-author-id'),
        renderHTML: attributes => (attributes.authorId ? { 'data-track-author-id': attributes.authorId } : {}),
      },
      authorName: {
        default: null,
        parseHTML: element => element.getAttribute('data-track-author'),
        renderHTML: attributes => (attributes.authorName ? { 'data-track-author': attributes.authorName } : {}),
      },
      time: {
        default: null,
        parseHTML: element => element.getAttribute('data-track-time'),
        renderHTML: attributes => (attributes.time ? { 'data-track-time': attributes.time } : {}),
      },
      // restyled 专用：修订前的行内格式（JSON 数组 [{ type, attrs }]），拒绝时据此还原
      oldMarks: {
        default: null,
        parseHTML: element => element.getAttribute('data-track-old-marks') || null,
        renderHTML: attributes => (attributes.oldMarks ? { 'data-track-old-marks': attributes.oldMarks } : {}),
      },
    }
  },
  parseHTML() {
    return [{ tag: 'span[data-track-change]' }]
  },
  renderHTML({ HTMLAttributes }) {
    const isDeleted = HTMLAttributes['data-track-change'] === 'deleted'
    const author = HTMLAttributes['data-track-author']
    const time = HTMLAttributes['data-track-time']
    // 遵循全站简洁原则：留痕统一样式，作者·时间用原生 title tooltip 承载，不做多色区分
    const title = author ? `${author}${time ? ' · ' + formatTrackTime(String(time)) : ''}` : undefined
    return [
      'span',
      {
        ...HTMLAttributes,
        ...(isDeleted ? { contenteditable: 'false' } : {}),
        ...(title ? { title } : {}),
      },
      0,
    ]
  },
})

// ── restyled 留痕的旧格式序列化 ─────────────────────────────────────────

export interface SerializedMark {
  type: string
  attrs?: Record<string, unknown>
}

/** 收集文档区间内的行内格式（排除修订标记本身），去重后序列化 */
function collectRangeMarks(doc: ProseMirrorNode, from: number, to: number): string {
  const found = new Map<string, SerializedMark>()
  doc.nodesBetween(from, to, node => {
    if (!node.isText) return
    for (const mark of node.marks) {
      if (mark.type.name === 'trackChange') continue
      found.set(mark.type.name + JSON.stringify(mark.attrs), { type: mark.type.name, attrs: mark.attrs })
    }
  })
  return JSON.stringify(Array.from(found.values()))
}

export function parseOldMarks(json: string | null | undefined): SerializedMark[] {
  if (!json) return []
  try {
    const parsed = JSON.parse(json)
    return Array.isArray(parsed) ? (parsed as SerializedMark[]) : []
  } catch {
    return []
  }
}

/** restyled 拒绝时还原旧格式：先清空已知格式 mark，再按序列化数据重放 */
export const FORMAT_MARK_TYPES = ['bold', 'italic', 'underline', 'strike', 'color', 'highlight', 'textStyle', 'link']

export function restoreOldMarks(tr: Transaction, schema: Schema, from: number, to: number, oldMarksJson: string | null | undefined) {
  for (const name of FORMAT_MARK_TYPES) {
    const type = schema.marks[name]
    if (type) tr.removeMark(from, to, type)
  }
  for (const m of parseOldMarks(oldMarksJson)) {
    const type = schema.marks[m.type]
    if (!type) continue
    tr.addMark(from, to, type.create((m.attrs as Record<string, any>) || {}))
  }
}

/** accept：删除“删除留痕”节点、脱去“插入留痕”外壳；reject：反之。用于导出/后端旁路，纯 HTML 处理。 */
export function resolveTrackedHtml(html: string, action: 'accept' | 'reject'): string {
  const root = document.createElement('div')
  root.innerHTML = html
  root.querySelectorAll<HTMLElement>('[data-track-change]').forEach(node => {
    const type = node.dataset.trackChange
    // 块级图片留痕：data-track-change 直挂 figure，接受/拒绝 = 删节点 / 清属性（不能 unwrap children）
    if (node.tagName === 'FIGURE') {
      const remove = action === 'accept' ? type === 'deleted' : type === 'inserted'
      if (remove) node.remove()
      else {
        delete node.dataset.trackChange
        delete node.dataset.trackAuthorId
        delete node.dataset.trackAuthor
        delete node.dataset.trackTime
      }
      return
    }
    if (type === 'restyled') {
      if (action === 'accept') {
        node.replaceWith(...Array.from(node.childNodes))
        return
      }
      // 拒绝格式修订：把旧格式以 HTML 包装回正文
      const inner = document.createElement('span')
      while (node.firstChild) inner.appendChild(node.firstChild)
      const wrapper = document.createElement('div')
      wrapper.innerHTML = applySerializedMarks(inner.innerHTML, parseOldMarks(node.dataset.trackOldMarks))
      node.replaceWith(...Array.from(wrapper.childNodes))
      return
    }
    const remove = action === 'accept' ? type === 'deleted' : type === 'inserted'
    if (remove) node.remove()
    else node.replaceWith(...Array.from(node.childNodes))
  })
  return root.innerHTML
}

/** 把序列化的旧格式映射为 HTML 包装（纯 DOM 场景：最终稿预览 / 后端旁路） */
function applySerializedMarks(html: string, marks: SerializedMark[]): string {
  let result = html
  const styleParts: string[] = []
  for (const m of marks) {
    const attrs = m.attrs || {}
    if (m.type === 'bold') result = `<strong>${result}</strong>`
    else if (m.type === 'italic') result = `<em>${result}</em>`
    else if (m.type === 'underline') result = `<u>${result}</u>`
    else if (m.type === 'strike') result = `<s>${result}</s>`
    else if (m.type === 'link') {
      const href = String(attrs.href || '').replace(/"/g, '&quot;')
      result = `<a href="${href}">${result}</a>`
    } else if (m.type === 'color') styleParts.push(`color: ${attrs.color}`)
    else if (m.type === 'highlight') styleParts.push(`background-color: ${attrs.color}`)
    else if (m.type === 'textStyle') {
      if (attrs.fontFamily) styleParts.push(`font-family: ${attrs.fontFamily}`)
      if (attrs.fontSize) styleParts.push(`font-size: ${attrs.fontSize}`)
      if (attrs.lineHeight) styleParts.push(`line-height: ${attrs.lineHeight}`)
    }
  }
  if (styleParts.length) result = `<span style="${styleParts.join('; ')}">${result}</span>`
  return result
}

export const trackChangeKey = new PluginKey('trackChangeAppend')

export interface TrackAuthor {
  id?: string | null
  name?: string | null
}

/** 留痕区间（编辑器内逐条/全部接受拒绝共用） */
export interface TrackRange {
  from: number
  to: number
  type: string
  oldMarks?: string | null
  /** 块级图片留痕（attrs 挂 figure，非文本 mark） */
  image?: boolean
}

/** 对单个留痕区间应用接受/拒绝（作用于传入事务，不 dispatch） */
export function applyTrackResolution(tr: Transaction, schema: Schema, range: TrackRange, action: 'accept' | 'reject') {
  if (range.type === 'restyled') {
    if (action === 'reject') restoreOldMarks(tr, schema, range.from, range.to, range.oldMarks)
    tr.removeMark(range.from, range.to, schema.marks.trackChange)
    return
  }
  const removeContent = action === 'accept' ? range.type === 'deleted' : range.type === 'inserted'
  if (removeContent) {
    tr.delete(range.from, range.to)
    return
  }
  if (range.image) {
    const node = tr.doc.nodeAt(range.from)
    if (node && node.type.name === 'image') {
      tr.setNodeMarkup(range.from, null, { ...node.attrs, trackType: null, trackAuthorId: null, trackAuthorName: null, trackTime: null })
    }
    return
  }
  tr.removeMark(range.from, range.to, schema.marks.trackChange)
}

/** 块级图片留痕：mark 对块节点无效，改写节点 attrs（渲染为 figure 的 data-track-*） */
function stampTrackedImage(node: ProseMirrorNode, type: 'inserted' | 'deleted', authorAttrs: Record<string, unknown>): ProseMirrorNode {
  return node.type.create({ ...node.attrs, trackType: type, trackAuthorId: authorAttrs.authorId ?? null, trackAuthorName: authorAttrs.authorName ?? null, trackTime: authorAttrs.time ?? null }, node.content, node.marks)
}

// 把被删除的行内片段重建为带“删除留痕”的 Fragment：
// - 已是“插入留痕”的内容（用户本次新增又删掉）→ 直接丢弃，真正删除；
// - 其余内容 → 去掉原有 trackChange 标记后统一打“删除留痕”（带当前作者与时间）。
function buildDeletedFragment(fragment: Fragment, schema: Schema, extraAttrs: Record<string, unknown>): Fragment {
  const nodes: ProseMirrorNode[] = []
  fragment.forEach(node => {
    if (node.isText) {
      const existing = node.marks.find(mark => mark.type.name === 'trackChange')
      if (existing?.attrs.type === 'inserted') return
      const marks = node.marks.filter(mark => mark.type.name !== 'trackChange')
      nodes.push(node.mark(marks.concat(schema.marks.trackChange.create({ type: 'deleted', ...extraAttrs }))))
    } else if (node.isLeaf) {
      // 行内叶子（图片等）同样打删除留痕 mark；块级叶子（分隔线等）原样保留
      if (!node.isInline) {
        nodes.push(node)
      } else {
        const existing = node.marks.find(mark => mark.type.name === 'trackChange')
        if (existing?.attrs.type === 'inserted') return
        const marks = node.marks.filter(mark => mark.type.name !== 'trackChange')
        nodes.push(node.mark(marks.concat(schema.marks.trackChange.create({ type: 'deleted', ...extraAttrs }))))
      }
    } else {
      const inner = buildDeletedFragment(node.content, schema, extraAttrs)
      if (inner.size > 0) nodes.push(node.copy(inner))
    }
  })
  return Fragment.fromArray(nodes)
}

/** 跨块删除时把被删的完整块重建为“整段删除留痕”段落，保留原块边界；非文本块原样带回 */
function buildDeletedBlocks(fragment: Fragment, schema: Schema, extraAttrs: Record<string, unknown>, startIndex: number): ProseMirrorNode[] {
  const blocks: ProseMirrorNode[] = []
  fragment.forEach((block, _offset, index) => {
    if (index < startIndex) return
    if (block.isTextblock) {
      const inline = buildDeletedFragment(block.content, schema, extraAttrs)
      if (inline.size > 0 && schema.nodes.paragraph) blocks.push(schema.nodes.paragraph.create({}, inline))
    } else if (block.type.name === 'image' && !block.attrs.trackType) {
      blocks.push(stampTrackedImage(block, 'deleted', extraAttrs))
    } else {
      blocks.push(block)
    }
  })
  return blocks
}

// prosemirror-history 首个实例的 meta 键为 "history$"，用于识别撤销/重做事务（不再二次留痕）。
function isHistoryTransaction(tr: { getMeta(key: string): unknown }): boolean {
  return tr.getMeta('history$') != null
}

const FORMAT_EXCLUDED_MARKS = new Set(['trackChange', 'comment'])

/**
 * 修订留痕单入口：在事务应用后统一补 mark，覆盖打字、输入法、粘贴、拖拽、退格/删除、选区替换，
 * 以及格式修改（加粗/字体/字号/行距等 AddMarkStep/RemoveMarkStep → restyled 留痕）。
 * 仅处理单个 docChanged 事务批次；结构性/多事务批次原样放行不留痕。
 * 跨块删除会重建“整段删除留痕”段落（保留块边界），拒绝时恢复原段落结构。
 */
export function createTrackChangePlugin(isEnabled: () => boolean, getAuthor: () => TrackAuthor = () => ({})) {
  return new Plugin({
    key: trackChangeKey,
    appendTransaction(transactions, _oldState, newState) {
      if (!isEnabled()) return null
      // 分页布局事务（pagination meta，如表格/段落跨页拆分重建）不是用户编辑，不留痕
      const relevant = transactions.filter(tr => tr.docChanged && tr.getMeta(trackChangeKey) !== 'skip' && tr.getMeta('pagination') !== true && !isHistoryTransaction(tr))
      if (relevant.length !== 1) return null
      const source = relevant[0]
      if (!source.steps.length) return null

      const schema = newState.schema
      const author = getAuthor()
      const authorAttrs = { authorId: author.id ?? null, authorName: author.name ?? null, time: new Date().toISOString() }

      // ── 格式修改留痕：加粗/字体/字号等 mark 增删 → restyled ──
      if (source.steps.every(step => step instanceof AddMarkStep || step instanceof RemoveMarkStep)) {
        const tr = newState.tr
        let modified = false
        source.steps.forEach((step, index) => {
          const markStep = step as AddMarkStep | RemoveMarkStep
          if (FORMAT_EXCLUDED_MARKS.has(markStep.mark.type.name)) return
          const forward = source.mapping.slice(index + 1)
          const from = tr.mapping.map(forward.map(markStep.from, -1), -1)
          const to = tr.mapping.map(forward.map(markStep.to, 1), 1)
          if (from >= to) return
          // 区间已有 restyled 留痕：保留最早的原始格式（多次格式化只记第一次之前的态）
          let existingOldMarks: string | null = null
          newState.doc.nodesBetween(from, to, node => {
            if (existingOldMarks !== null || !node.isText) return
            const existing = node.marks.find(m => m.type.name === 'trackChange' && m.attrs.type === 'restyled')
            if (existing) existingOldMarks = (existing.attrs.oldMarks as string) || collectRangeMarks(source.docs[index], markStep.from, markStep.to)
          })
          const oldMarks = existingOldMarks ?? collectRangeMarks(source.docs[index], markStep.from, markStep.to)
          tr.addMark(from, to, schema.marks.trackChange.create({ type: 'restyled', oldMarks, ...authorAttrs }))
          modified = true
        })
        if (!modified) return null
        tr.setMeta(trackChangeKey, 'skip')
        return tr
      }

      // ── 文本增删留痕：仅处理全部由 ReplaceStep 组成的事务 ──
      if (!source.steps.every(step => step instanceof ReplaceStep)) return null

      const insertedMark = schema.marks.trackChange.create({ type: 'inserted', ...authorAttrs })
      const tr = newState.tr
      let modified = false
      let caret: number | null = null

      source.steps.forEach((step, index) => {
        const replace = step as ReplaceStep
        const docBefore = source.docs[index]
        const from = replace.from
        const to = replace.to
        const slice: Slice = replace.slice
        const insertedSize = slice.size
        // 该 step 之后到最终文档（newState）的映射
        const forward = source.mapping.slice(index + 1)

        // 1) 插入：给新插入区间打“插入留痕”
        if (insertedSize > 0) {
          const start = tr.mapping.map(forward.map(from, -1), -1)
          const end = tr.mapping.map(forward.map(from + insertedSize, 1), 1)
          if (start < end) {
            tr.addMark(start, end, insertedMark)
            // 块级图片：mark 对块节点无效，直接写节点 attrs 挂 figure 留痕
            tr.doc.nodesBetween(start, end, (node, pos) => {
              if (node.type.name !== 'image' || node.attrs.trackType) return
              tr.setNodeMarkup(pos, null, { ...node.attrs, trackType: 'inserted', trackAuthorId: authorAttrs.authorId ?? null, trackAuthorName: authorAttrs.authorName ?? null, trackTime: authorAttrs.time ?? null })
              modified = true
            })
            modified = true
          }
        }

        // 2) 删除：把被删内容还原为“删除留痕”
        if (to > from) {
          const removed = docBefore.slice(from, to)
          const first = removed.content.firstChild
          if (!first || !first.isBlock) {
            // 行内删除：紧跟插入内容之后插回留痕片段（原逻辑）
            const deletedFragment = buildDeletedFragment(removed.content, schema, authorAttrs)
            if (deletedFragment.size > 0) {
              const insertPos = tr.mapping.map(forward.map(from + insertedSize, 1), 1)
              tr.insert(insertPos, deletedFragment)
              // 光标置于删除留痕之前：落在其后会让退格反复命中已删内容（光标跳动/删不动）
              caret = insertPos
              modified = true
            }
          } else {
            // 跨块删除：开放头段按行内留痕插回原块，其余完整块重建为整段删除段落
            if (removed.openStart > 0) {
              const leadFragment = buildDeletedFragment(removed.content.firstChild!.content, schema, authorAttrs)
              if (leadFragment.size > 0) {
                const insertPos = tr.mapping.map(forward.map(from + insertedSize, 1), 1)
                tr.insert(insertPos, leadFragment)
                caret = insertPos
                modified = true
              }
            }
            const startIndex = removed.openStart > 0 ? 1 : 0
            const blocks = buildDeletedBlocks(removed.content, schema, authorAttrs, startIndex)
            if (blocks.length) {
              const base = tr.mapping.map(forward.map(from + insertedSize, 1), 1)
              const resolved = tr.doc.resolve(base)
              // 插到光标所在文本块之后；光标不在文本块内时按块位置直接插入
              const blockPos = resolved.parent.isTextblock ? resolved.after() : base
              tr.insert(blockPos, blocks)
              if (caret == null) caret = blockPos
              modified = true
            }
          }
        }
      })

      if (!modified) return null
      // 光标落在删除留痕之前，避免退格键反复命中已删除内容；
      // near() 把光标吸附到最近的合法行内位置（整块删除后原位置可能落在块边界外）
      if (caret != null) tr.setSelection(TextSelection.near(tr.doc.resolve(Math.min(caret, tr.doc.content.size)), 1))
      tr.setMeta(trackChangeKey, 'skip')
      return tr
    },
  })
}
