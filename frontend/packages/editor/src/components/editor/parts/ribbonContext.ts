// EditorRibbon 的 st 上下文类型：激活态/回显（值）+ 命令回调（函数）。
// GovTiptapEditor 以 reactive({ ...toRefs(props), ... }) 构造并经 :st 下发，
// 宿主级命令（保存/导出/右侧面板等）由 EditorRibbon 以同名事件 re-emit 回转发。
import type { CSSProperties } from 'vue'
import type { GovStructureProfile } from '../../../api/modules/formatTemplate'
import type { FormatCheckIssue } from '../formatCheck'
import type { PaginationStats } from '../../../extensions/paginationEngine'
import type { PageNumberSetting, PageSectionGeometry } from '../../../extensions/pageLayout'
import type { RibbonTabKey, ListStyle, MarginPresetKey, TableMenuKind, PasteVariant, ImageAlignment, ImageBorderStyle, ImageBorderWidth, TableBorderPreset } from './ribbonKit'

export interface RibbonContext {
  // ── 宿主 props 回显（经 toRefs 保持响应） ──
  activeRightPanel: 'review' | 'rewrite' | 'props' | 'versions' | null
  assistantDisabled: boolean | undefined
  diffMode: boolean | undefined
  docActive: boolean | undefined
  docTitle: string | undefined
  docTitleDisabled: boolean | undefined
  docassistFinalizable: boolean | undefined
  docassistFinalizing: boolean | undefined
  embedMode: boolean | undefined
  generating: boolean | undefined
  immersive: boolean | undefined
  /** 是否展示沉浸模式按钮（宿主无可收面板时为 false，按钮不渲染防死按钮） */
  showImmersive: boolean | undefined
  numberingMode: 'restart' | 'continue' | undefined
  outlineOn: boolean | undefined
  readonly: boolean | undefined
  redHeaderEnabled: boolean | undefined
  saveDisabled: boolean | undefined
  statusBarOn: boolean | undefined
  trackChanges: boolean | undefined
  viewMode: 'markup' | 'final' | undefined

  // ── 激活态与回显 ──
  activeTab: RibbonTabKey
  ribbonTabs: ReadonlyArray<{ key: RibbonTabKey; name: string }>
  isCollab: boolean
  fileBusy: boolean
  canEditDoc: boolean
  hasSelection: boolean
  canUndo: boolean
  canRedo: boolean
  formatPainterActive: boolean
  formatPainterLocked: boolean
  activeFontFamily: string
  activeFontSize: string
  activeHeading: string
  isBold: boolean
  isItalic: boolean
  isUnderline: boolean
  isStrike: boolean
  isSup: boolean
  isSub: boolean
  activeColor: string
  activeHighlight: string
  alignLeft: boolean
  alignCenter: boolean
  alignRight: boolean
  alignJustify: boolean
  alignDistribute: boolean
  isUL: boolean
  isOL: boolean
  activeListStyle: ListStyle | ''
  activeGovMl: boolean
  canLiftListItem: boolean
  canSinkListItem: boolean
  isLink: boolean
  canSetLink: boolean
  dateTimeSamples: Record<'cn-date' | 'iso-date' | 'cn-datetime', string>
  activeMarginPreset: MarginPresetKey | null
  activeSectionGeometry: PageSectionGeometry
  activePaperDims: { widthMm: number; heightMm: number }
  watermarkVisible: boolean
  activePageNumber: PageNumberSetting | null
  pageMenuMode: 'restart' | 'continue'
  pageMenuFormat: PageNumberSetting['format']
  canRequestComment: boolean
  trackChangeCount: number
  formatCheckOpen: boolean
  formatCheckProfile: GovStructureProfile
  formatCheckIssues: FormatCheckIssue[]
  docStatsOpen: boolean
  layoutStats: PaginationStats
  docStats: { chars: number; paragraphs: number }
  inTable: boolean
  tableSelectionMulti: boolean
  activeTableCellValign: 'top' | 'middle' | 'bottom'
  tableMenuOpen: TableMenuKind | null
  tableHeadRowIsHeader: boolean
  activeTableRepeatHeader: boolean
  activeTableCellShading: string | null
  activeTableCellBorderWidth: string | null
  activeTableCellBorderColor: string | null
  hasSelectedImage: boolean
  activeImageAlignment: ImageAlignment
  imageAlignLabel: string
  activeImageWrap: 'none' | 'left' | 'right'
  imageWrapLabel: string
  activeImageRotation: 0 | 90 | 180 | 270
  imageRotationLabel: string
  activeImageBorderStyle: ImageBorderStyle
  activeImageBorderWidth: ImageBorderWidth
  activeImageBorderColor: string
  imageBorderSummary: string
  activeImageFlip: 'none' | 'horizontal' | 'vertical' | 'both'
  activeImagePictureStyle: 'none' | 'line' | 'shadow'
  imagePictureStyleLabel: string

  // ── 可写 UI 状态（弹层开关/草稿，v-model 直写） ──
  textColorOpen: boolean
  highlightColorOpen: boolean
  linkPopoverOpen: boolean
  linkUrl: string
  imageBorderOpen: boolean

  // ── 命令回调 ──
  undo: () => void
  redo: () => void
  toggleFormatPainter: () => void
  cutSelection: () => void
  copySelection: () => void
  applyPasteVariant: (kind: PasteVariant) => void
  onPasteMenuVisible: (visible: boolean) => void
  onPasteMenuCommand: (command: string) => void
  selectAllDoc: () => void
  onFontFamily: (v: string) => void
  onFontSize: (v: string) => void
  stepFontSize: (direction: 1 | -1) => void
  toggleBold: () => void
  toggleItalic: () => void
  toggleUnderline: () => void
  toggleStrike: () => void
  toggleSup: () => void
  toggleSub: () => void
  selectTextColor: (color: string | null | undefined) => void
  selectHighlight: (color: string | null | undefined) => void
  clearFormat: () => void
  lockFormatPainter: () => void
  openFontDialog: () => void
  onHeading: (v: string) => void
  setAlign: (alignment: 'left' | 'center' | 'right' | 'justify' | 'distribute') => void
  onLineHeight: (v: string) => void
  toggleBulletList: () => void
  toggleOrderedList: () => void
  onListCommand: (command: string) => void
  toggleGovMl: () => void
  liftListItem: () => void
  sinkListItem: () => void
  openParaDialog: () => void
  toggleFindReplace: () => void
  insertImage: () => void
  chooseTableSize: (rows: number, cols: number) => void
  insertSymbol: (symbol: string) => void
  openLinkPopover: () => void
  applyLink: () => void
  closeLinkPopover: () => void
  unsetLink: () => void
  setHorizontalRule: () => void
  insertDateTimeKind: (kind: 'cn-date' | 'iso-date' | 'cn-datetime') => void
  toggleCodeBlock: () => void
  toggleBlockquote: () => void
  rememberFlowBreakSelection: () => void
  onBreakCommand: (command: string) => void
  onMarginCommand: (command: string) => void
  updateMarginCm: (side: 'top' | 'right' | 'bottom' | 'left', cm: number | null | undefined) => void
  onOrientationCommand: (command: string) => void
  onPaperSizeCommand: (size: string) => void
  onColumnsCommand: (count: number) => void
  onTextDirectionCommand: (command: string) => void
  onBackgroundCommand: (color: string) => void
  onWatermarkCommand: (command: string) => void
  onPageNumberMenu: (command: string) => void
  onFileCommand: (command: string) => void
  onSelectMenuCommand: (command: string) => void
  selectWholeTable: () => void
  onRibbonTabClick: (key: RibbonTabKey) => void
  onToolbarMouseDown: (event: MouseEvent) => void
  requestComment: () => void
  resolveToolbarCurrent: (action: 'accept' | 'reject') => void
  toolbarNavigateTrack: (delta: 1 | -1) => void
  setFormatCheckOpen: (open: boolean) => void
  locateFormatIssue: (issue: FormatCheckIssue) => void
  addRowBefore: () => void
  addRowAfter: () => void
  addColumnBefore: () => void
  addColumnAfter: () => void
  deleteRow: () => void
  deleteColumn: () => void
  deleteWholeTable: () => void
  mergeCells: () => void
  splitCell: () => void
  setCellVerticalAlign: (value: 'top' | 'middle' | 'bottom') => void
  setTableMenuVisible: (kind: TableMenuKind, visible: boolean) => void
  runTableMenuAction: (action: () => void, keepOpen?: boolean) => void
  autofitTableWindow: () => void
  autofitTableContent: () => void
  transposeTable: () => void
  distributeRows: () => void
  distributeColumns: () => void
  toggleHeaderRowCmd: () => void
  setTableRepeatHeader: (enabled: boolean) => void
  setCellShading: (color: string | null) => void
  setCellBorderWidth: (width: string | null) => void
  setCellBorderColor: (color: string | null) => void
  applyCellBorderPreset: (preset: TableBorderPreset) => void
  applyTableStylePreset: (kind: 'default' | 'none' | 'threeline') => void
  openTableProps: () => void
  replaceImage: () => void
  onImageAlignCommand: (command: string) => void
  onImageWrapCommand: (command: string) => void
  onImageRotateCommand: (command: string) => void
  setImageBorderStyle: (borderStyle: ImageBorderStyle) => void
  setImageBorderWidth: (width: ImageBorderWidth) => void
  setImageBorderColor: (color: string) => void
  imageBorderLineStyle: (style: ImageBorderStyle) => CSSProperties
  onImageFlipCommand: (command: string) => void
  onImageStyleCommand: (command: string) => void
  fitImageToPage: () => void
  restoreImageOriginalSize: () => void
  openImageProperties: () => void
  openImageCaptionProperties: () => void
  resetImageBorder: () => void
  resetImageLayout: () => void
  deleteImage: () => void
}
