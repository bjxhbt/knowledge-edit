import { Mark } from '@tiptap/core'

export const CommentMark = Mark.create({
  name: 'comment',
  inclusive: false,
  addAttributes() {
    return {
      commentId: {
        default: null,
        parseHTML: element => element.getAttribute('data-comment-id'),
        renderHTML: attributes => ({ 'data-comment-id': attributes.commentId }),
      },
      resolved: {
        default: false,
        parseHTML: element => element.getAttribute('data-comment-resolved') === 'true',
        renderHTML: attributes => ({ 'data-comment-resolved': String(Boolean(attributes.resolved)) }),
      },
    }
  },
  parseHTML() {
    return [{ tag: 'span[data-comment-id]' }]
  },
  renderHTML({ HTMLAttributes }) {
    return ['span', HTMLAttributes, 0]
  },
})
