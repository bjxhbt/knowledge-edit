import { Extension } from '@tiptap/core'

export type TextAlignValue = 'left' | 'center' | 'right' | 'justify' | 'distribute'

export interface TextAlignOptions {
  types: string[]
}

declare module '@tiptap/core' {
  interface Commands<ReturnType> {
    govTextAlign: {
      setTextAlign: (value: TextAlignValue) => ReturnType
      unsetTextAlign: () => ReturnType
    }
  }
}

/**
 * 段落对齐（替代 @tiptap/extension-text-align）：
 * 在官方四值基础上增加「分散对齐」（distribute）——CSS 无 distribute 值，
 * 以 `text-align: justify + text-align-last: justify` 表达（末行也两端撑满），
 * GB/T 9704 的发文机关标志、抄送/印发行均为分散对齐。
 * parse/render 对称处理，文档保存/重载后分散状态不丢。
 */
export const GovTextAlign = Extension.create<TextAlignOptions>({
  name: 'textAlign',

  addOptions() {
    return {
      // listItem：排版模板/面板对列表项的对齐设置需落在节点上持久化
      types: ['heading', 'paragraph', 'listItem'],
    }
  },

  addGlobalAttributes() {
    return [
      {
        types: this.options.types,
        attributes: {
          textAlign: {
            default: null,
            parseHTML: element => {
              if (element.style.textAlignLast === 'justify' && element.style.textAlign === 'justify') return 'distribute'
              return element.style.textAlign || null
            },
            renderHTML: attributes => {
              if (!attributes.textAlign) return {}
              if (attributes.textAlign === 'distribute') {
                return { style: 'text-align: justify; text-align-last: justify' }
              }
              return { style: `text-align: ${attributes.textAlign}` }
            },
          },
        },
      },
    ]
  },

  addCommands() {
    return {
      setTextAlign:
        (value: TextAlignValue) =>
        ({ commands }) =>
          this.options.types.map(type => commands.updateAttributes(type, { textAlign: value })).some(Boolean),
      unsetTextAlign:
        () =>
        ({ commands }) =>
          this.options.types.map(type => commands.resetAttributes(type, 'textAlign')).some(Boolean),
    }
  },

  addKeyboardShortcuts() {
    // Word/WPS 惯例对齐快捷键（分散对齐无约定键位，不绑）
    return {
      'Mod-Shift-l': () => this.editor.commands.setTextAlign('left'),
      'Mod-Shift-e': () => this.editor.commands.setTextAlign('center'),
      'Mod-Shift-r': () => this.editor.commands.setTextAlign('right'),
      'Mod-Shift-j': () => this.editor.commands.setTextAlign('justify'),
    }
  },
})
