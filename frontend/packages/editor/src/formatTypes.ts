/**
 * 排版规则类型定义（编辑器底座包的公开契约）。
 *
 * 自 src/api/modules/formatTemplate.ts 下沉：headingNumbering / templateCssBuilder
 * 等包内件依赖这些类型，类型必须住在包里，应用侧 formatTemplate.ts 反向
 * re-export 保持既有 import 路径不变。
 */

export interface ElementStyle {
  fontFamily?: string
  fontSize?: string
  lineHeight?: string
  textIndent?: string
  textAlign?: string
  fontWeight?: string
  numbering?: string
  margin?: string
  padding?: string
  width?: string
  paddingLeft?: string
  /** 段前间距（CSS 值，如 13pt）；一键排版写入块级 spaceBefore */
  marginTop?: string
  /** 段后间距（CSS 值，如 13pt）；一键排版写入块级 spaceAfter */
  marginBottom?: string
}

/** 文体结构分型：一键排版与格式校验按 profile 启用对应成分识别
 *  gov=公文（标题/序数小标题/主送/附件/落款/日期）；
 *  general=通用（标题+阿拉伯层级+正文）；academic=论文（通用+摘要/关键词/参考文献）。
 *  缺省按 gov 处理（兼容早期无 structure 的模板）。 */
export type GovStructureProfile = 'gov' | 'general' | 'academic'

export interface TemplateStructure {
  profile?: GovStructureProfile
}

export interface FormatStyleRules {
  /** 结构分型定义（一键排版/格式校验共用）；缺省 gov */
  structure?: TemplateStructure
  h1?: ElementStyle
  h2?: ElementStyle
  h3?: ElementStyle
  h4?: ElementStyle
  h5?: ElementStyle
  p?: ElementStyle
  li?: ElementStyle
  list?: ElementStyle
  table?: ElementStyle
}
