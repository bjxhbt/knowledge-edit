/**
 * Univer 实例装配模块（表格编辑器唯一装配入口）：
 * preset 全家桶（筛选/排序/条件格式/数据验证/超链接/批注/查找替换）+ 中文语言包 + CSS
 * 全部收口在本模块；组件（CollaborativeUniverSheet）只保留「协同与权限」职责
 * （桥接线 / 选区彩框 / 授权服务）。
 *
 * 装配方式采用官方 preset-mode（createUniver + presets 数组），替代旧的
 * new Univer() + registerPlugin 手工循环：preset 同时装配各功能的 core（无头数据层）
 * 与 UI（工具栏按钮/右键菜单/面板），缺一会导致「有数据无入口」。
 *
 * 时序注意：setCurrentUser 必须在本模块返回后、mountWorkbook 前调用（组件负责）。
 * 旧时序「先 setCurrentUser 再注册插件」防御的官方 mock AuthzIoLocalService 构造期
 * 快照问题已消失——SystemAuthzIoService 以 useValue 覆盖 IAuthzIoService 后官方 mock
 * 永不实例化，且其不做构造期快照（调用时实时读入参）。
 */
import type { DependencyOverride, IWorkbookData, Univer } from '@univerjs/core'
import { LocaleType, mergeLocales } from '@univerjs/core'
import { createUniver, FUniver } from '@univerjs/presets'
import { UniverSheetsCorePreset } from '@univerjs/preset-sheets-core'
import { UniverSheetsFilterPreset } from '@univerjs/preset-sheets-filter'
import { UniverSheetsSortPreset } from '@univerjs/preset-sheets-sort'
import { UniverSheetsConditionalFormattingPreset } from '@univerjs/preset-sheets-conditional-formatting'
import { UniverSheetsDataValidationPreset } from '@univerjs/preset-sheets-data-validation'
import { UniverSheetsHyperLinkPreset } from '@univerjs/preset-sheets-hyper-link'
import { UniverSheetsThreadCommentPreset } from '@univerjs/preset-sheets-thread-comment'
import { UniverSheetsFindReplacePreset } from '@univerjs/preset-sheets-find-replace'
// locale：每个 preset 包自带聚合好的 zh-CN（core+ui 两半词条已合并）
import coreZh from '@univerjs/preset-sheets-core/locales/zh-CN'
import filterZh from '@univerjs/preset-sheets-filter/locales/zh-CN'
import sortZh from '@univerjs/preset-sheets-sort/locales/zh-CN'
import cfZh from '@univerjs/preset-sheets-conditional-formatting/locales/zh-CN'
import dvZh from '@univerjs/preset-sheets-data-validation/locales/zh-CN'
import hlZh from '@univerjs/preset-sheets-hyper-link/locales/zh-CN'
import tcZh from '@univerjs/preset-sheets-thread-comment/locales/zh-CN'
import frZh from '@univerjs/preset-sheets-find-replace/locales/zh-CN'
// CSS：preset 的 ESM 产物不含 CSS 副作用导入（实测），必须手工引入。
// thread-comment 的样式全在 @univerjs/thread-comment-ui（sheets-thread-comment-ui 的 css 是空文件）；
// find-replace 的对话框样式在其基础包 @univerjs/find-replace。
import '@univerjs/preset-sheets-core/lib/index.css'
import '@univerjs/sheets-filter-ui/lib/index.css'
import '@univerjs/sheets-sort-ui/lib/index.css'
import '@univerjs/sheets-conditional-formatting-ui/lib/index.css'
import '@univerjs/sheets-data-validation-ui/lib/index.css'
import '@univerjs/sheets-hyper-link-ui/lib/index.css'
import '@univerjs/thread-comment-ui/lib/index.css'
import '@univerjs/find-replace/lib/index.css'

/**
 * 网格尺寸下限（对标腾讯文档默认 200 行 × A–Z）：存量快照/导入件只增不减——
 * 按下限校正 rowCount/columnCount，各端同规则结果一致；超出下限后以实际值为准
 * （用户经滚边追加的行列是同步 mutation，不受此影响）。
 * 协同（CollaborativeUniverSheet）与嵌入（EmbedSheetPage）共用。
 */
export function ensureMinGridSize(snapshot: IWorkbookData): IWorkbookData {
  const FLOOR_ROWS = 200
  const FLOOR_COLS = 26
  for (const sheet of Object.values(snapshot.sheets ?? {})) {
    const s = sheet as { rowCount?: number; columnCount?: number }
    if (!s.rowCount || s.rowCount < FLOOR_ROWS) s.rowCount = FLOOR_ROWS
    if (!s.columnCount || s.columnCount < FLOOR_COLS) s.columnCount = FLOOR_COLS
  }
  return snapshot
}

/** 各功能的 UI+数据装配开关（默认全开；面向模块化裁剪与降级预留） */
export interface SheetFeatureFlags {
  filter: boolean
  sort: boolean
  conditionalFormatting: boolean
  dataValidation: boolean
  hyperLink: boolean
  threadComment: boolean
  findReplace: boolean
}

const DEFAULT_FEATURES: SheetFeatureFlags = {
  filter: true,
  sort: true,
  conditionalFormatting: true,
  dataValidation: true,
  hyperLink: true,
  threadComment: true,
  findReplace: true,
}

/**
 * 批注持久化的 resource 名（官方 hook，见下方说明）。xlsx 导入导出侧构造/解析
 * 批注 resource 条目时共用（见 xlsx/importXlsx.ts、exportXlsx.ts）。
 */
export const THREAD_COMMENT_RESOURCE_NAME = 'SHEET_UNIVER_THREAD_COMMENT_PLUGIN' as const

export interface CreateSheetUniverOptions {
  /** DI 覆盖（如 IAuthzIoService → SystemAuthzIoService），原样透传 createUniver */
  override?: DependencyOverride
  /** 功能装配开关，缺省全开 */
  features?: Partial<SheetFeatureFlags>
}

/**
 * 创建表格编辑器的 Univer 实例：locale/preset/CSS/批注持久化 hook 一次配齐。
 * 返回 { univer, univerAPI }；调用方随后立即 setCurrentUser（保护权限判定用真实用户），
 * 再 createWorkbook（快照先行）→ 接协同桥（回放要等工作簿就绪）。
 */
export function createSheetUniver(container: HTMLElement, options: CreateSheetUniverOptions = {}): { univer: Univer; univerAPI: FUniver } {
  const features = { ...DEFAULT_FEATURES, ...options.features }

  // 每个功能 preset 同时装配 core+UI 两半插件；开关关闭则整块不注册
  //（数据层缺失 = 对应旧数据无法解析，故不留「只装数据层」的中间态）
  // header/toolbar 关闭：两个宿主（协同页/嵌入页）都自绘 tb-ribbon 工具栏
  //（与文档编辑器同款，见 SheetRibbon），Univer 只保留公式栏/右键菜单/底栏/状态栏
  const presets = [UniverSheetsCorePreset({ container, header: false, toolbar: false })]
  if (features.filter) presets.push(UniverSheetsFilterPreset())
  if (features.sort) presets.push(UniverSheetsSortPreset())
  if (features.conditionalFormatting) presets.push(UniverSheetsConditionalFormattingPreset())
  if (features.dataValidation) presets.push(UniverSheetsDataValidationPreset())
  if (features.hyperLink) presets.push(UniverSheetsHyperLinkPreset())
  if (features.threadComment) presets.push(UniverSheetsThreadCommentPreset())
  if (features.findReplace) presets.push(UniverSheetsFindReplacePreset())

  const { univer, univerAPI } = createUniver({
    locale: LocaleType.ZH_CN,
    locales: {
      [LocaleType.ZH_CN]: mergeLocales(coreZh, filterZh, sortZh, cfZh, dvZh, hlZh, tcZh, frZh),
    },
    override: options.override,
    presets,
  })

  return { univer, univerAPI }
}
