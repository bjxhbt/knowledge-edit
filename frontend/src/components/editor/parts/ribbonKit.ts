// 工具栏（ribbon）共享图标与常量：GovTiptapEditor 与 parts/EditorRibbon.vue 共用。
// svgIcon 手绘线性图标族（path 取自 Lucide 官方数据）在此唯一定义；Element/Lucide
// 直引图标由两个组件各自的 import 提供。选项常量与纯函数一并收口于此。

import { defineComponent, h } from 'vue'
import { DEFAULT_MARGINS, GB_T_MARGINS } from '@zhishu/editor'
import { PAGE_SIZE_PRESETS, type PageNumberFormat } from '../../../extensions/pageLayout'

export type RibbonTabKey = 'start' | 'insert' | 'page' | 'review' | 'view' | 'table' | 'image'

export type TableMenuKind = 'structure' | 'header' | 'shading' | 'border' | 'style' | 'autofit'

export type PasteVariant = 'rich' | 'merge' | 'text' | 'image'

export type SvgLine = { x1: number; y1: number; x2: number; y2: number }
type SvgAccent = { paths?: string[]; lines?: SvgLine[] }
/** accent（主记号）画主题主色、ink（需恒为墨色的部分，如大按钮里 currentColor
 *  已是主色时）画正文墨色，其余 currentColor——双色/三色图标统一入口 */
function svgIcon(paths: string[], lines: SvgLine[] = [], accent: SvgAccent = {}, ink: SvgAccent = {}) {
  return defineComponent({
    render() {
      return h(
        'svg',
        {
          class: 'tb-tool-icon',
          viewBox: '0 0 24 24',
          width: '16',
          height: '16',
          fill: 'none',
          stroke: 'currentColor',
          'stroke-width': '2',
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
          'aria-hidden': 'true',
        },
        [...paths.map(d => h('path', { d })), ...lines.map(line => h('line', line)), ...(ink.paths ?? []).map(d => h('path', { d, stroke: 'var(--color-text-primary)' })), ...(ink.lines ?? []).map(line => h('line', { ...line, stroke: 'var(--color-text-primary)' })), ...(accent.paths ?? []).map(d => h('path', { d, stroke: 'var(--color-primary)' })), ...(accent.lines ?? []).map(line => h('line', { ...line, stroke: 'var(--color-primary)' }))],
      )
    },
  })
}

// path 取自 Lucide 官方图标（bold / quote），此前手写 path 把加粗画成了“P”、
// 引号在 16px 下糊成“羽”，统一替换为官方数据。
export const BoldIcon = svgIcon(['M6 12h9a4 4 0 0 1 0 8H7a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h7a4 4 0 0 1 0 8'])
export const ItalicIcon = svgIcon(['M19 4h-9', 'M14 20H5', 'M15 4 9 20'])
export const UnderlineIcon = svgIcon(['M6 4v6a6 6 0 0 0 12 0V4'], [{ x1: 4, y1: 20, x2: 20, y2: 20 }])
export const StrikethroughIcon = svgIcon(['M16 4H9a3 3 0 0 0-2.83 4', 'M14 12a4 4 0 0 1 0 8H6'], [{ x1: 4, y1: 12, x2: 20, y2: 12 }])
export const QuoteIcon = svgIcon(['M16 3a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2 1 1 0 0 1 1 1v1a2 2 0 0 1-2 2 1 1 0 0 0-1 1v2a1 1 0 0 0 1 1 6 6 0 0 0 6-6V5a2 2 0 0 0-2-2z', 'M5 3a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2 1 1 0 0 1 1 1v1a2 2 0 0 1-2 2 1 1 0 0 0-1 1v2a1 1 0 0 0 1 1 6 6 0 0 0 6-6V5a2 2 0 0 0-2-2z'])
export const FormatPainterIcon = svgIcon(['m14.622 17.897-10.68-2.913', 'M18.376 2.622a1 1 0 1 1 3.002 3.002L17.36 9.643a.5.5 0 0 0 0 .707l.944.944a2.41 2.41 0 0 1 0 3.408l-.944.944a.5.5 0 0 1-.707 0L8.354 7.348a.5.5 0 0 1 0-.707l.944-.944a2.41 2.41 0 0 1 3.408 0l.944.944a.5.5 0 0 0 .707 0z', 'M9 8c-1.804 2.71-3.97 3.46-6.583 3.948a.507.507 0 0 0-.302.819l7.32 8.883a1 1 0 0 0 1.185.204C12.735 20.405 16 16.792 16 15'])
export const IndentDecreaseIcon = defineComponent({
  render() {
    return h(
      'svg',
      {
        class: 'tb-tool-icon',
        viewBox: '0 0 24 24',
        width: '16',
        height: '16',
        fill: 'none',
        stroke: 'currentColor',
        'stroke-width': '2',
        'stroke-linecap': 'round',
        'aria-hidden': 'true',
      },
      [h('line', { x1: '4', y1: '5', x2: '20', y2: '5' }), h('line', { x1: '4', y1: '12', x2: '20', y2: '12' }), h('line', { x1: '4', y1: '19', x2: '20', y2: '19' }), h('path', { d: 'm9 9-3 3 3 3', stroke: 'var(--color-primary)' })],
    )
  },
})
export const IndentIncreaseIcon = defineComponent({
  render() {
    return h(
      'svg',
      {
        class: 'tb-tool-icon',
        viewBox: '0 0 24 24',
        width: '16',
        height: '16',
        fill: 'none',
        stroke: 'currentColor',
        'stroke-width': '2',
        'stroke-linecap': 'round',
        'aria-hidden': 'true',
      },
      [h('line', { x1: '4', y1: '5', x2: '20', y2: '5' }), h('line', { x1: '4', y1: '12', x2: '20', y2: '12' }), h('line', { x1: '4', y1: '19', x2: '20', y2: '19' }), h('path', { d: 'm6 9 3 3-3 3', stroke: 'var(--color-primary)' })],
    )
  },
})
export const AlignLeftIcon = svgIcon(
  [],
  [
    { x1: 3, y1: 5, x2: 21, y2: 5 },
    { x1: 3, y1: 10, x2: 14, y2: 10 },
    { x1: 3, y1: 15, x2: 17, y2: 15 },
    { x1: 3, y1: 20, x2: 12, y2: 20 },
  ],
)
export const AlignCenterIcon = svgIcon(
  [],
  [
    { x1: 3, y1: 5, x2: 21, y2: 5 },
    { x1: 6, y1: 10, x2: 18, y2: 10 },
    { x1: 5, y1: 15, x2: 19, y2: 15 },
    { x1: 7, y1: 20, x2: 17, y2: 20 },
  ],
)
export const AlignRightIcon = svgIcon(
  [],
  [
    { x1: 3, y1: 5, x2: 21, y2: 5 },
    { x1: 10, y1: 10, x2: 21, y2: 10 },
    { x1: 7, y1: 15, x2: 21, y2: 15 },
    { x1: 12, y1: 20, x2: 21, y2: 20 },
  ],
)
export const AlignJustifyIcon = svgIcon(
  [],
  [
    { x1: 3, y1: 5, x2: 21, y2: 5 },
    { x1: 3, y1: 10, x2: 21, y2: 10 },
    { x1: 3, y1: 15, x2: 21, y2: 15 },
    { x1: 3, y1: 20, x2: 21, y2: 20 },
  ],
)
// 分散对齐：两端竖线 + 每行等宽居中（末行也撑满，与两端对齐的区别）
export const AlignDistributeIcon = svgIcon(
  [],
  [
    { x1: 4, y1: 4, x2: 4, y2: 20 },
    { x1: 20, y1: 4, x2: 20, y2: 20 },
    { x1: 8, y1: 6, x2: 16, y2: 6 },
    { x1: 8, y1: 12, x2: 16, y2: 12 },
    { x1: 8, y1: 18, x2: 16, y2: 18 },
  ],
)
export const NumberedListIcon = defineComponent({
  render() {
    return h(
      'svg',
      {
        class: 'tb-tool-icon',
        viewBox: '0 0 24 24',
        width: '16',
        height: '16',
        fill: 'none',
        'aria-hidden': 'true',
      },
      [
        h('text', { x: '2', y: '7', fill: 'currentColor', 'font-size': '6', 'font-weight': '700' }, '1'),
        h('text', { x: '2', y: '13.5', fill: 'currentColor', 'font-size': '6', 'font-weight': '700' }, '2'),
        h('text', { x: '2', y: '20', fill: 'currentColor', 'font-size': '6', 'font-weight': '700' }, '3'),
        h('line', { x1: '9', y1: '5', x2: '22', y2: '5', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round' }),
        h('line', { x1: '9', y1: '12', x2: '22', y2: '12', stroke: 'var(--color-primary)', 'stroke-width': '2', 'stroke-linecap': 'round' }),
        h('line', { x1: '9', y1: '19', x2: '22', y2: '19', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round' }),
      ],
    )
  },
})
export const BulletListIcon = defineComponent({
  render() {
    return h(
      'svg',
      {
        class: 'tb-tool-icon',
        viewBox: '0 0 24 24',
        width: '16',
        height: '16',
        fill: 'none',
        'aria-hidden': 'true',
      },
      [
        h('circle', { cx: '4', cy: '5', r: '1.5', fill: 'currentColor' }),
        h('circle', { cx: '4', cy: '12', r: '1.5', fill: 'var(--color-primary)' }),
        h('circle', { cx: '4', cy: '19', r: '1.5', fill: 'currentColor' }),
        h('line', { x1: '9', y1: '5', x2: '22', y2: '5', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round' }),
        h('line', { x1: '9', y1: '12', x2: '22', y2: '12', stroke: 'var(--color-primary)', 'stroke-width': '2', 'stroke-linecap': 'round' }),
        h('line', { x1: '9', y1: '19', x2: '22', y2: '19', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round' }),
      ],
    )
  },
})

export const TableGridIcon = svgIcon(
  [],
  [
    { x1: 4, y1: 4, x2: 20, y2: 4 },
    { x1: 4, y1: 10, x2: 20, y2: 10 },
    { x1: 4, y1: 16, x2: 20, y2: 16 },
    { x1: 4, y1: 22, x2: 20, y2: 22 },
    { x1: 4, y1: 4, x2: 4, y2: 22 },
    { x1: 10, y1: 4, x2: 10, y2: 22 },
    { x1: 16, y1: 4, x2: 16, y2: 22 },
    { x1: 20, y1: 4, x2: 20, y2: 22 },
  ],
)
export const TableToolsIcon = svgIcon(
  ['M4 4h16v16H4z'],
  [
    { x1: 4, y1: 10, x2: 20, y2: 10 },
    { x1: 12, y1: 4, x2: 12, y2: 20 },
  ],
)
export const TableHeaderIcon = svgIcon(['M4 5h16', 'M4 12h16', 'M4 19h16'], [{ x1: 4, y1: 5, x2: 20, y2: 5 }])
// 行列插入/删除六键：主记号（加号=插入、叉=删除）独占留白区，表格剪影只画
// 两条线——记号与线条零重叠、主次分明；方向由记号在上下左右的方位表达
// （此前删除键误画加号、第三条线与记号粘连，16px 下糊成一团）。
export const TableRowAddAboveIcon = svgIcon(
  ['M12 2v6', 'M9 5h6'],
  [
    { x1: 4, y1: 13, x2: 20, y2: 13 },
    { x1: 4, y1: 19, x2: 20, y2: 19 },
  ],
)
export const TableRowAddBelowIcon = svgIcon(
  ['M12 16v6', 'M9 19h6'],
  [
    { x1: 4, y1: 5, x2: 20, y2: 5 },
    { x1: 4, y1: 11, x2: 20, y2: 11 },
  ],
)
export const TableColumnAddLeftIcon = svgIcon(
  ['M2 12h6', 'M5 9v6'],
  [
    { x1: 13, y1: 4, x2: 13, y2: 20 },
    { x1: 19, y1: 4, x2: 19, y2: 20 },
  ],
)
export const TableColumnAddRightIcon = svgIcon(
  ['M16 12h6', 'M19 9v6'],
  [
    { x1: 5, y1: 4, x2: 5, y2: 20 },
    { x1: 11, y1: 4, x2: 11, y2: 20 },
  ],
)
export const TableRowDeleteIcon = svgIcon(
  ['M9 15l6 6', 'M15 15l-6 6'],
  [
    { x1: 4, y1: 5, x2: 20, y2: 5 },
    { x1: 4, y1: 11, x2: 20, y2: 11 },
  ],
)
export const TableColumnDeleteIcon = svgIcon(
  ['M15 9l6 6', 'M21 9l-6 6'],
  [
    { x1: 5, y1: 4, x2: 5, y2: 20 },
    { x1: 11, y1: 4, x2: 11, y2: 20 },
  ],
)
// 单元格垂直对齐（上/中/下）：格内短线的位置即对齐线
export const CellAlignTopIcon = svgIcon(['M5 4h14v16H5z'], [{ x1: 8, y1: 8, x2: 16, y2: 8 }])
export const CellAlignMiddleIcon = svgIcon(['M5 4h14v16H5z'], [{ x1: 8, y1: 12, x2: 16, y2: 12 }])
export const CellAlignBottomIcon = svgIcon(['M5 4h14v16H5z'], [{ x1: 8, y1: 16, x2: 16, y2: 16 }])
// 平均分布：行（右侧纵向双向箭头）/ 列（底部横向双向箭头）；行列表线用墨色、
// 箭头用主色，两者之间留足空白（≥4 单位），16px 下不粘连
export const DistributeRowsIcon = svgIcon(
  [],
  [
    { x1: 3, y1: 5, x2: 12, y2: 5 },
    { x1: 3, y1: 12, x2: 12, y2: 12 },
    { x1: 3, y1: 19, x2: 12, y2: 19 },
  ],
  {
    paths: ['M17 8l2-2l2 2', 'M17 16l2 2l2-2'],
    lines: [{ x1: 19, y1: 6, x2: 19, y2: 18 }],
  },
)
export const DistributeColsIcon = svgIcon(
  [],
  [
    { x1: 4, y1: 3, x2: 4, y2: 12 },
    { x1: 12, y1: 3, x2: 12, y2: 12 },
    { x1: 20, y1: 3, x2: 20, y2: 12 },
  ],
  {
    paths: ['M2 16l2-2l2 2', 'M18 16l2 2l2-2'],
    lines: [{ x1: 4, y1: 18, x2: 20, y2: 18 }],
  },
)
// 根据窗口自动调整：三列两行宽表（墨色）+ 上方宽度双向箭头（箭头朝外=撑满版心，主色）
export const AutofitWindowIcon = svgIcon(
  [],
  [],
  {
    paths: ['M6 1L3 4l3 3', 'M18 1l3 3l-3 3'],
    lines: [{ x1: 3, y1: 4, x2: 21, y2: 4 }],
  },
  {
    paths: ['M2 10h20v12H2z'],
    lines: [
      { x1: 8.67, y1: 10, x2: 8.67, y2: 22 },
      { x1: 15.33, y1: 10, x2: 15.33, y2: 22 },
      { x1: 2, y1: 16, x2: 22, y2: 16 },
    ],
  },
)
// 根据内容自动调整：双向箭头朝内（列宽收到内容宽度），主色记号
export const AutofitContentIcon = svgIcon(
  ['M7 11h10v8H7z'],
  [
    { x1: 12, y1: 11, x2: 12, y2: 19 },
    { x1: 7, y1: 15, x2: 17, y2: 15 },
  ],
  {
    paths: ['M4 4l3 3l-3 3', 'M20 4l-3 3l3 3'],
    lines: [{ x1: 7, y1: 7, x2: 17, y2: 7 }],
  },
)
// 行列互换：表格轮廓 + 对角双向箭头（行轴 ↔ 列轴），箭头为主色
export const TransposeIcon = svgIcon(['M5 5h14v14H5z'], [], {
  paths: ['M9 15l6-6', 'M15 12V9h-3', 'M9 12v3h3'],
})
export const LinkIcon = svgIcon(['M10 13a5 5 0 0 0 7.071 0l2-2a5 5 0 0 0-7.071-7.071l-1.146 1.146', 'M14 11a5 5 0 0 0-7.071 0l-2 2A5 5 0 0 0 12 20.071l1.146-1.146'])
export const CodeBlockIcon = svgIcon(['M8 7 3 12l5 5', 'M16 7l5 5-5 5', 'M14 4l-4 16'])
export const CommentIcon = svgIcon(['M20 11.5a7.5 7.5 0 0 1-7.5 7.5H8l-4 2v-4.5A7.5 7.5 0 1 1 20 11.5Z'])

export const SaveIcon = svgIcon(['M5 3h11l3 3v15H5z', 'M8 3v6h7V3', 'M8 21v-6h8v6'])
export const SelectAllIcon = svgIcon(
  ['M4 4h16v16H4z'],
  [
    { x1: 8, y1: 12, x2: 11, y2: 15 },
    { x1: 11, y1: 15, x2: 16, y2: 9 },
  ],
)
export const BottomBarIcon = svgIcon(['M4 5h16v14H4z'], [{ x1: 4, y1: 15, x2: 20, y2: 15 }])
export const HeaderFooterIcon = svgIcon(
  ['M4 4h16v16H4z'],
  [
    { x1: 6, y1: 7, x2: 18, y2: 7 },
    { x1: 6, y1: 17, x2: 18, y2: 17 },
    { x1: 7, y1: 11, x2: 17, y2: 11 },
  ],
)
export const RedHeaderIcon = svgIcon(
  ['M4 4h16v16H4z', 'M8 11h8'],
  [
    { x1: 6, y1: 7, x2: 18, y2: 7 },
    { x1: 6, y1: 15, x2: 18, y2: 15 },
  ],
)
// 页码：纸面 + 井号（页码格式隐喻），与 HeaderFooterIcon 同族线稿
export const PageNumberIcon = svgIcon(
  ['M5 3h11l3 3v15H5z'],
  [
    { x1: 9, y1: 10, x2: 15, y2: 10 },
    { x1: 9, y1: 14, x2: 15, y2: 14 },
    { x1: 10.5, y1: 8.5, x2: 10.5, y2: 15.5 },
    { x1: 13.5, y1: 8.5, x2: 13.5, y2: 15.5 },
  ],
)
export const ReviewIcon = svgIcon(['M4 12.5l5 5L20 6.5'])
// AI 改写用 Lucide Bot、格式排版用 Lucide WandSparkles，与 EditorPage 右侧栏共用标准图标
export const VersionHistoryIcon = svgIcon(['M12 7v5l3 2', 'M4 12a8 8 0 1 0 2.3-5.7', 'M4 4v3.5h3.5'])
export const ArrowRightDownIcon = svgIcon(['M7 7l10 10', 'M11 17h6v-6'])
export const OutlineIcon = svgIcon(
  ['M6 6h1', 'M6 12h1', 'M6 18h1'],
  [
    { x1: 10, y1: 6, x2: 20, y2: 6 },
    { x1: 10, y1: 12, x2: 20, y2: 12 },
    { x1: 10, y1: 18, x2: 20, y2: 18 },
  ],
)

export const BULLET_LIST_STYLES = [
  { label: '实心圆点', value: 'disc', preview: '•' },
  { label: '空心圆点', value: 'circle', preview: '◦' },
  { label: '方块', value: 'square', preview: '▪' },
] as const
export const ORDERED_LIST_STYLES = [
  { label: '数字编号', value: 'decimal', preview: '1.' },
  { label: '小写字母', value: 'lower-alpha', preview: 'a.' },
  { label: '大写字母', value: 'upper-alpha', preview: 'A.' },
  { label: '小写罗马', value: 'lower-roman', preview: 'i.' },
  { label: '大写罗马', value: 'upper-roman', preview: 'I.' },
] as const
export type ListStyle = (typeof BULLET_LIST_STYLES)[number]['value'] | (typeof ORDERED_LIST_STYLES)[number]['value']

export const PAGE_NUMBER_FORMAT_OPTIONS: Array<{ value: PageNumberFormat; label: string }> = [
  { value: 'arabic', label: '1, 2, 3' },
  { value: 'circle', label: '① ② ③' },
  { value: 'dash', label: '- 1 -' },
  { value: 'chinese', label: '一, 二, 三' },
  { value: 'upper-roman', label: 'Ⅰ, Ⅱ, Ⅲ' },
  { value: 'lower-roman', label: 'ⅰ, ⅱ, ⅲ' },
]

export type TableBorderPreset = 'all' | 'outer' | 'inner' | 'top' | 'bottom' | 'left' | 'right' | 'none'
export const TABLE_BORDER_PRESETS: Array<{ value: TableBorderPreset; label: string; title: string }> = [
  { value: 'all', label: '全部', title: '为选区绘制全部框线' },
  { value: 'outer', label: '外框', title: '只保留选区外框线' },
  { value: 'inner', label: '内框', title: '只绘制选区内部框线' },
  { value: 'top', label: '上', title: '只绘制选区上框线' },
  { value: 'bottom', label: '下', title: '只绘制选区下框线' },
  { value: 'left', label: '左', title: '只绘制选区左框线' },
  { value: 'right', label: '右', title: '只绘制选区右框线' },
  { value: 'none', label: '无', title: '清除选区框线' },
]

export const TABLE_SHADE_COLORS = ['#f2f2f2', '#e8eef7', '#d6e4f5', '#fdf2d0', '#fbe5e5', '#e6f4ea', '#ece6f5', '#d9d9d9', '#bfbfbf', '#a6a6a6']
/** 框线线宽档位（对标 WPS 磅值） */
export const TABLE_BORDER_WIDTHS: Array<{ label: string; value: string }> = [
  { label: '½磅', value: '0.5pt' },
  { label: '1磅', value: '1pt' },
  { label: '1½磅', value: '1.5pt' },
  { label: '2¼磅', value: '2.25pt' },
  { label: '无线', value: '0px' },
]
/** 框线色板 */
export const TABLE_BORDER_COLORS = ['#333f4e', '#000000', '#c00000', '#1f4e79', '#548235', '#7f6000', '#808080']

export type ImageAlignment = 'left' | 'center' | 'right'
export type ImageWrapMode = 'none' | 'left' | 'right'
export type ImageRotation = 0 | 90 | 180 | 270
export type ImagePictureStyle = 'none' | 'line' | 'shadow'
export type ImageBorderStyle = 'none' | 'solid' | 'dashed' | 'dotted' | 'double'
export type ImageBorderWidth = '0.5px' | '1px' | '2px' | '3px'
export type ImageFlip = 'none' | 'horizontal' | 'vertical' | 'both'

export const IMAGE_BORDER_DEFAULT_WIDTH: ImageBorderWidth = '1px'
export const IMAGE_BORDER_DEFAULT_COLOR = '#333f4e'
export const IMAGE_BORDER_STYLES: Array<{ value: ImageBorderStyle; label: string; title: string }> = [
  { value: 'none', label: '无边框', title: '移除图片边框' },
  { value: 'solid', label: '实线', title: '使用实线边框' },
  { value: 'dashed', label: '虚线', title: '使用虚线边框' },
  { value: 'dotted', label: '点线', title: '使用点线边框' },
  { value: 'double', label: '双线', title: '使用双线边框' },
]
export const IMAGE_BORDER_WIDTHS: Array<{ value: ImageBorderWidth; label: string }> = [
  { value: '0.5px', label: '细' },
  { value: '1px', label: '标准' },
  { value: '2px', label: '中' },
  { value: '3px', label: '粗' },
]
export const IMAGE_BORDER_COLORS = ['#333f4e', '#000000', '#2c73c3', '#c00000', '#548235', '#7f6000', '#808080']

export const MARGIN_PRESETS = {
  normal: { label: '常规', desc: '上下 2.54cm · 左右 3.17cm', value: { ...DEFAULT_MARGINS } },
  moderate: { label: '适中', desc: '上下 2.54cm · 左右 1.91cm', value: { top: 25.4, right: 19.1, bottom: 25.4, left: 19.1 } },
  narrow: { label: '窄', desc: '上下 1.27cm · 左右 1.27cm', value: { top: 12.7, right: 12.7, bottom: 12.7, left: 12.7 } },
  wide: { label: '宽', desc: '上下 2.54cm · 左右 5.08cm', value: { top: 25.4, right: 50.8, bottom: 25.4, left: 50.8 } },
  gov: { label: '公文版式', desc: 'GB/T 9704：上 3.7 下 3.5 左 2.8 右 2.6cm', value: { ...GB_T_MARGINS } },
} as const
export type MarginPresetKey = keyof typeof MARGIN_PRESETS

// 纸张预设唯一源在 pageLayout.ts（打印/导入归一化共用同一份）
export const PAPER_SIZE_PRESETS = Object.entries(PAGE_SIZE_PRESETS).map(([size, dim]) => ({ size, ...dim }))
export const PAGE_BACKGROUND_COLORS = [
  { value: '#FFF9E6', label: '羊皮纸黄' },
  { value: '#F0F9EB', label: '护眼绿' },
  { value: '#ECF5FF', label: '淡海蓝' },
  { value: '#FDF0F0', label: '樱花粉' },
  { value: '#F4F4F5', label: '浅灰' },
] as const

// 页边距数值框（cm，precision=2 固定两位小数）：mm↔cm 换算
export function cmFromMm(mm: number) {
  return Math.round((mm / 10) * 100) / 100
}
