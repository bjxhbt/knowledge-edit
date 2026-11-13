// Government document CSS for WangEditor content area
// These styles are injected into the editor's contenteditable area.
//
// 格式规范（GB/T 9704-2012）:
//   正文标题(h1): 长城小标宋体A 二号(22pt) 居中 不加粗
//   一级标题(h2): 黑体 三号(16pt) 不加粗 "一、二、三、..."
//   二级标题(h3): 楷体_GB2312 三号(16pt) 不加粗 "（一）（二）（三）..."
//   三级标题(h4): 仿宋_GB2312 三号(16pt) 不加粗 "1. 2. 3. ..."
//   四级标题(h5): 仿宋_GB2312 三号(16pt) 不加粗 "（1）（2）（3）..."
//   正文(p):     仿宋_GB2312 三号(16pt)
//   行间距:      固定值 28 磅

import type { FormatStyleRules } from '../../../api/modules/formatTemplate'

// ── GB/T 9704-2012 结构化规则数据 ──────────────────────────────────────

export const GBT9704_DEFAULT_RULES: FormatStyleRules = {
  structure: { profile: 'gov' },
  h1: {
    fontFamily: "'长城小标宋体A','宋体','SimSun',serif",
    fontSize: '22',
    textAlign: 'center',
    textIndent: '0',
    lineHeight: '28pt',
    fontWeight: 'normal',
    margin: '0',
    padding: '0',
  },
  h2: {
    fontFamily: "'黑体','SimHei',sans-serif",
    fontSize: '16',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '28pt',
    fontWeight: 'normal',
    numbering: 'cjk-comma',
    margin: '0',
    padding: '0',
  },
  h3: {
    fontFamily: "'楷体_GB2312','KaiTi_GB2312','楷体',serif",
    fontSize: '16',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '28pt',
    fontWeight: 'normal',
    numbering: 'cjk-paren',
    margin: '0',
    padding: '0',
  },
  h4: {
    fontFamily: "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
    fontSize: '16',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '28pt',
    fontWeight: 'normal',
    numbering: 'arabic-period',
    margin: '0',
    padding: '0',
  },
  h5: {
    fontFamily: "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
    fontSize: '16',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '28pt',
    fontWeight: 'normal',
    numbering: 'arabic-paren',
    margin: '0',
    padding: '0',
  },
  p: {
    fontFamily: "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
    fontSize: '16',
    lineHeight: '28pt',
    textAlign: 'justify',
    textIndent: '2em',
    fontWeight: 'normal',
    margin: '0',
    padding: '0',
  },
  li: {
    fontFamily: "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
    fontSize: '16',
    lineHeight: '28pt',
  },
  list: {
    lineHeight: '28pt',
    margin: '0',
    paddingLeft: '2em',
  },
  table: {
    width: '100%',
  },
}

// 字体文件经 utils/fontAssets 单点导入（社区版覆盖层置空 URL，回退系统字体族）
import { GOV_FONT_ASSETS } from '@zhishu/editor/utils/fontAssets'

const { xiaoBiaoSong: fontXiaoBiaoSong, hei: fontHei, kai: fontKai, fangSong: fontFangSong } = GOV_FONT_ASSETS

// ── 通用商务风（general 文体组默认）────────────────────────────────────
//
// 非公文文稿不套 GB/T 仿宋体系：黑体加粗标题 + 宋体小四正文 + 1.5 倍行距，
// 编号层级沿用「一、（一）1.（1）」。仅在文档应用排版后生效（行内样式
// 覆盖 govEditorStyles 的 GB/T 基底），docx 导出经 derive_font_defaults 跟随。
// ⚠ 与后端 format_templates.SYSTEM_SEEDS 中「现代商务 business-modern」种子
// 同源，两处修改需保持一致（该模板也是模板库中可选择的一套系统模板）。
export const GENERAL_DEFAULT_RULES: FormatStyleRules = {
  structure: { profile: 'general' },
  h1: {
    fontFamily: "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
    fontSize: '22',
    textAlign: 'center',
    textIndent: '0',
    lineHeight: '1.5',
    fontWeight: 'bold',
    margin: '0',
    padding: '0',
  },
  h2: {
    fontFamily: "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
    fontSize: '16',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '1.5',
    fontWeight: 'bold',
    numbering: 'cjk-comma',
    margin: '0',
    padding: '0',
  },
  h3: {
    fontFamily: "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
    fontSize: '15',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '1.5',
    fontWeight: 'bold',
    numbering: 'cjk-paren',
    margin: '0',
    padding: '0',
  },
  h4: {
    fontFamily: "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
    fontSize: '14',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '1.5',
    fontWeight: 'bold',
    numbering: 'arabic-period',
    margin: '0',
    padding: '0',
  },
  h5: {
    fontFamily: "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
    fontSize: '12',
    textAlign: 'left',
    textIndent: '0',
    lineHeight: '1.5',
    fontWeight: 'bold',
    numbering: 'arabic-paren',
    margin: '0',
    padding: '0',
  },
  p: {
    fontFamily: "'宋体','SimSun',serif",
    fontSize: '12',
    lineHeight: '1.5',
    textAlign: 'justify',
    textIndent: '2em',
    fontWeight: 'normal',
    margin: '0',
    padding: '0',
  },
  li: {
    fontFamily: "'宋体','SimSun',serif",
    fontSize: '12',
    lineHeight: '1.5',
  },
  list: {
    lineHeight: '1.5',
    margin: '0',
    paddingLeft: '2em',
  },
  table: {
    width: '100%',
  },
}

/** 按文体组取默认排版规则：公文/事务文书 → GB/T 9704；通用写作 → 商务风。 */
export function defaultFormatRulesForGroup(group: 'gov' | 'affairs' | 'general'): FormatStyleRules {
  return group === 'general' ? GENERAL_DEFAULT_RULES : GBT9704_DEFAULT_RULES
}

// ── 动态生成 CSS（从 GBT9704_DEFAULT_RULES 推导）──────────────────────
import { buildTemplateCss } from './templateCssBuilder'

/** 编辑器注入样式 — 始终等同于 buildTemplateCss(GBT9704_DEFAULT_RULES) */
export const govEditorStyles = buildTemplateCss(GBT9704_DEFAULT_RULES)
