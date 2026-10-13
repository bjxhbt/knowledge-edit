import { Extension } from '@tiptap/core'

/**
 * 段落级行距属性（对标 WPS「段落-行距」语义）。
 *
 * 此前行距误用 textStyle mark 实现：mark 是字符级格式，光标无选区时
 * setMark 只写入「待输入 mark」，既有段落完全不变，而下拉触发器却因
 * 读取到存储 mark 显示已切换——形成「假生效」。行距与 text-align 一样
 * 属于块级排版属性，必须挂在 paragraph/heading 节点上并渲染为
 * inline style，才能对整段（含空行、跨页拆分后的两半）生效。
 */
export interface LineHeightOptions {
  types: string[]
}

declare module '@tiptap/core' {
  interface Commands<ReturnType> {
    lineHeight: {
      setLineHeight: (value: string) => ReturnType
      unsetLineHeight: () => ReturnType
    }
  }
}

export const LineHeight = Extension.create<LineHeightOptions>({
  name: 'lineHeight',

  addOptions() {
    return {
      // listItem：排版模板 li 规则的行高需落在列表项节点上才随文档
      // 持久化（此前仅 p/h，一键排版对列表行高的设置被 schema 丢弃）
      types: ['paragraph', 'heading', 'listItem'],
    }
  },

  addGlobalAttributes() {
    return [
      {
        types: this.options.types,
        attributes: {
          lineHeight: {
            default: null,
            parseHTML: element => element.style.lineHeight || null,
            renderHTML: attributes => (attributes.lineHeight ? { style: `line-height: ${attributes.lineHeight}` } : {}),
          },
        },
      },
    ]
  },

  addCommands() {
    return {
      setLineHeight:
        (value: string) =>
        ({ commands }) =>
          this.options.types.map(type => commands.updateAttributes(type, { lineHeight: value })).some(Boolean),
      unsetLineHeight:
        () =>
        ({ commands }) =>
          this.options.types.map(type => commands.resetAttributes(type, 'lineHeight')).some(Boolean),
    }
  },
})
