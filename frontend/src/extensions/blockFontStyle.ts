import { Extension } from '@tiptap/core'

/**
 * 块级字体属性（对标 WPS「字体作用于整段」的语义）。
 *
 * 此前 fontFamily/fontSize/fontWeight 只存在于字符级 TextStyle mark：一键排版
 * 把模板样式以 inline style 写在 p/h 的 style 上，setContent 解析时这三项被
 * schema 直接丢弃——字体从未真正生效（恰与编辑器内置默认字体同值而未被察觉，
 * 换字体后「无反应」）。与 lineHeight/textAlign 同构挂在块节点上，
 * parse/render 对称，随文档持久化；列表/表格段位的模板样式同样依赖这里。
 */
export const GovBlockFontStyle = Extension.create({
  name: 'govBlockFontStyle',

  addGlobalAttributes() {
    return [
      {
        // table：resizable 模式由 columnResizing 的 TableView 手工构建 DOM，
        // 不走节点 renderHTML——表格字体样式实际下放到 td/th 生效（见
        // applyFormatTemplate），table 节点上保留仅为序列化完整性。
        // ⚠️ 同组属性共享 renderHTML 的 style 键（tiptap 按定义序覆盖）：
        // fontFamily/fontSize/fontWeight 只做 parse 接收，输出由末位 color
        // 属性合成整串——否则「字体+字号」只能存活一个。
        types: ['paragraph', 'heading', 'listItem', 'table', 'tableCell', 'tableHeader', 'bulletList', 'orderedList'],
        attributes: {
          fontFamily: {
            default: null,
            parseHTML: element => (element.style.fontFamily || '').replace(/^["']+|["']+$/g, '') || null,
            renderHTML: () => ({}),
          },
          fontSize: {
            default: null,
            parseHTML: element => element.style.fontSize || null,
            renderHTML: () => ({}),
          },
          fontWeight: {
            default: null,
            parseHTML: element => element.style.fontWeight || null,
            renderHTML: () => ({}),
          },
          // 块级颜色：标题序号/列表前缀（::before/::marker 伪元素）从块继承，
          // 框选整段改色时同步到块，前缀即随文字变色
          color: {
            default: null,
            parseHTML: element => element.style.color || null,
            renderHTML: attributes => {
              const parts: string[] = []
              if (attributes.color) parts.push(`color: ${attributes.color}`)
              if (attributes.fontFamily) parts.push(`font-family: ${attributes.fontFamily}`)
              if (attributes.fontSize) parts.push(`font-size: ${attributes.fontSize}`)
              if (attributes.fontWeight) parts.push(`font-weight: ${attributes.fontWeight}`)
              return parts.length ? { style: parts.join('; ') } : {}
            },
          },
        },
      },
      {
        // 单元格行高：applyFormatTemplate 的表格分支会把模板行高 merge 进
        // td/th 的 style，但 tableCell/tableHeader 无该属性会被解析丢弃，
        // 故与字体三件套分开按需挂到单元格节点上
        types: ['tableCell', 'tableHeader'],
        attributes: {
          lineHeight: {
            default: null,
            parseHTML: element => element.style.lineHeight || null,
            renderHTML: attributes => (attributes.lineHeight ? { style: `line-height: ${attributes.lineHeight}` } : {}),
          },
          // 单元格内边距：docx 的 tcMar（常见上下 0、左右 108 twips）。编辑器
          // CSS 默认上下 6px——不随文档保存会让导入表格重新虚高
          cellPadding: {
            default: null,
            parseHTML: element => {
              const value = (element as HTMLElement).style.padding
              return value || null
            },
            renderHTML: attributes => (attributes.cellPadding ? { style: `padding: ${attributes.cellPadding}` } : {}),
          },
          // 单元格边框：docx 导入按 tcBorders 物化的 per-side border 内联样式
          // （三线表等非满格边框）。无此属性时解析即丢，编辑器/再导出回落
          // 满格网格线。renderHTML 还原内联样式，逐边覆盖 CSS 网格默认。
          cellBorders: {
            default: null,
            parseHTML: element => {
              const style = (element as HTMLElement).style
              const parts: string[] = []
              for (const side of ['top', 'right', 'bottom', 'left'] as const) {
                const value = style.getPropertyValue(`border-${side}`)
                if (value) parts.push(`border-${side}: ${value}`)
              }
              return parts.length ? parts.join('; ') : null
            },
            renderHTML: attributes => (attributes.cellBorders ? { style: String(attributes.cellBorders) } : {}),
          },
        },
      },
      {
        // 段前/段后间距：段落已有 spaceBefore/spaceAfter（PaginationParagraph），
        // 标题补齐同款属性，让一键排版模板的段距对各级标题同样生效。
        // textIndent：段落已有 firstLineIndent，标题同样补齐——排版面板对
        // 标题的「首行缩进」设置此前被 schema 丢弃。
        types: ['heading'],
        attributes: {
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
          textIndent: {
            default: null,
            parseHTML: element => element.style.textIndent || null,
            renderHTML: attributes => (attributes.textIndent ? { style: `text-indent: ${attributes.textIndent}` } : {}),
          },
        },
      },
      {
        // 列表整体缩进：排版模板 list 规则的 padding-left 需落在 ul/ol 节点
        // 上持久化（此前无对应属性，一键排版后回落浏览器默认 40px）
        types: ['bulletList', 'orderedList'],
        attributes: {
          paddingLeft: {
            default: null,
            parseHTML: element => element.style.paddingLeft || null,
            renderHTML: attributes => (attributes.paddingLeft ? { style: `padding-left: ${attributes.paddingLeft}` } : {}),
          },
          // 公文多级列表编号样式（一、（一）、1.、（1））：挂在顶层 ol 上，
          // 嵌套子层经 CSS 后代选择器按深度取样式；结构仍是真列表（Tab 调层级、
          // docx 导出写 Word 多级编号），编号只是渲染层
          govMl: {
            default: false,
            parseHTML: element => element.classList.contains('gov-ml'),
            renderHTML: attributes => (attributes.govMl ? { class: 'gov-ml' } : {}),
          },
        },
      },
      {
        // 段落整体左内边距：一键排版的附件说明「左空二字」（padding-left）
        // 需在段落/标题上持久化——此前仅列表节点有该属性，段落样式解析即丢
        types: ['paragraph', 'heading'],
        attributes: {
          paddingLeft: {
            default: null,
            parseHTML: element => element.style.paddingLeft || null,
            renderHTML: attributes => (attributes.paddingLeft ? { style: `padding-left: ${attributes.paddingLeft}` } : {}),
          },
        },
      },
    ]
  },
})
