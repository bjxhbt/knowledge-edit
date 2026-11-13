import { Node, mergeAttributes } from '@tiptap/core'
import Paragraph from '@tiptap/extension-paragraph'

/**
 * A physical page in the editing view.
 *
 * This node is deliberately an editor-layout node. It is flattened before
 * content is persisted or exported, so a browser resize or a font change
 * never becomes a document edit.
 */
export const PaginationPage = Node.create({
  name: 'paginationPage',

  group: 'block',
  content: 'block+',
  defining: true,
  // A physical page must not be split by splitBlock: PM's splitBlock always
  // splits two levels (doc > block > textblock). With a page in between, the
  // Enter key inside the last paragraph of a page would split the *page*
  // itself — turning a trailing empty line into an empty page and making the
  // caret jump to the next page. isolating keeps split/lift inside the page.
  isolating: true,
  selectable: false,
  draggable: false,

  addAttributes() {
    return {
      sectionId: {
        default: 'section-1',
        parseHTML: element => element.getAttribute('data-gov-section-id') || 'section-1',
        renderHTML: attributes => ({ 'data-gov-section-id': attributes.sectionId || 'section-1' }),
      },
    }
  },

  parseHTML() {
    return [{ tag: 'section[data-pagination-page]' }]
  },

  renderHTML({ HTMLAttributes }) {
    return [
      'section',
      mergeAttributes(HTMLAttributes, {
        class: 'gov-pagination-page',
        'data-pagination-page': 'true',
      }),
      0,
    ]
  },
})

function breakAttributes(attributes: Record<string, unknown>, tag: string, label: string) {
  return {
    ...attributes,
    class: `gov-flow-break gov-flow-break--${tag}`,
    [`data-gov-${tag}`]: 'true',
    'aria-label': label,
  }
}

/** A persisted page break. `page-section` also starts a new logical section. */
export const GovPageBreak = Node.create({
  name: 'govPageBreak',
  group: 'block',
  atom: true,
  selectable: true,
  isolating: true,
  draggable: false,

  addAttributes() {
    return {
      kind: {
        default: 'page',
        parseHTML: element => (element.getAttribute('data-gov-break-kind') === 'page-section' ? 'page-section' : 'page'),
        renderHTML: attributes => ({ 'data-gov-break-kind': attributes.kind === 'page-section' ? 'page-section' : 'page' }),
      },
      sectionId: {
        default: 'section-1',
        parseHTML: element => element.getAttribute('data-gov-section-id') || 'section-1',
        renderHTML: attributes => ({ 'data-gov-section-id': attributes.sectionId || 'section-1' }),
      },
    }
  },

  parseHTML() {
    return [{ tag: 'div[data-gov-page-break]' }]
  },

  renderHTML({ HTMLAttributes }) {
    const kind = HTMLAttributes['data-gov-break-kind'] === 'page-section' ? 'page-section' : 'page'
    const label = kind === 'page-section' ? '分页分节符' : '分页符'
    // The label is rendered by the CSS pseudo-element so the divider only
    // displays one centered caption while aria-label remains available to
    // assistive technology.
    return ['div', breakAttributes(HTMLAttributes, 'page-break', label)]
  },
})

/** A persisted continuous section break; it does not force a physical page. */
export const GovSectionBreak = Node.create({
  name: 'govSectionBreak',
  group: 'block',
  atom: true,
  selectable: true,
  isolating: true,
  draggable: false,

  addAttributes() {
    return {
      sectionId: {
        default: 'section-1',
        parseHTML: element => element.getAttribute('data-gov-section-id') || 'section-1',
        renderHTML: attributes => ({ 'data-gov-section-id': attributes.sectionId || 'section-1' }),
      },
    }
  },

  parseHTML() {
    return [{ tag: 'div[data-gov-section-break]' }]
  },

  renderHTML({ HTMLAttributes }) {
    return ['div', breakAttributes(HTMLAttributes, 'section-break', '分节符')]
  },
})

/**
 * A paragraph fragment created only when one logical paragraph crosses a
 * physical page. It keeps the browser/editor tree valid while the flattened
 * HTML serializer joins it back to the preceding paragraph.
 */
export const PaginationParagraph = Paragraph.extend({
  name: 'paragraph',

  addAttributes() {
    return {
      ...(this.parent?.() ?? {}),
      paginationContinuation: {
        default: false,
        parseHTML: element => element.getAttribute('data-pagination-continuation') === 'true',
        renderHTML: attributes => (attributes.paginationContinuation ? { 'data-pagination-continuation': 'true' } : {}),
      },
      // 公文版头/版记要素角色（版头：secret/urgent/org/docno/signer/redline；版记：copyto/blackline/printinfo）。
      // 套红与版记以角色段插入正文，随文档保存/导出/打印。
      govRole: {
        default: null,
        parseHTML: element => element.getAttribute('data-gov-role') || null,
        renderHTML: attributes => (attributes.govRole ? { 'data-gov-role': attributes.govRole } : {}),
      },
      // 段落详细格式（段落表单入口）：段前/段后间距与首行缩进，随段落持久化
      spaceBefore: {
        default: null,
        parseHTML: element => element.style.marginTop || null,
        renderHTML: attributes => (attributes.spaceBefore ? { style: `margin-top: ${attributes.spaceBefore}` } : {}),
      },
      spaceAfter: {
        default: null,
        parseHTML: element => element.style.marginBottom || null,
        renderHTML: attributes => (attributes.spaceAfter ? { style: `margin-bottom: ${attributes.spaceAfter}` } : {}),
      },
      firstLineIndent: {
        default: null,
        parseHTML: element => element.style.textIndent || null,
        renderHTML: attributes => (attributes.firstLineIndent ? { style: `text-indent: ${attributes.firstLineIndent}` } : {}),
      },
      // 左右缩进（段落两侧整段缩进，WPS「缩进-左侧/右侧」）：em=字符随字号缩放
      indentLeft: {
        default: null,
        parseHTML: element => element.style.marginLeft || null,
        renderHTML: attributes => (attributes.indentLeft ? { style: `margin-left: ${attributes.indentLeft}` } : {}),
      },
      indentRight: {
        default: null,
        parseHTML: element => element.style.marginRight || null,
        renderHTML: attributes => (attributes.indentRight ? { style: `margin-right: ${attributes.indentRight}` } : {}),
      },
    }
  },
})
