import ExcelJS from 'exceljs'

/**
 * xlsx 导出转换器（Task 12）：Univer IWorkbookData 快照 → ExcelJS → Blob 下载。
 *
 * 与导入侧（importXlsx.ts，Task 11）构成往返对。关键形态约定：
 * - 样式是混合形态：导入残留格 cell.s 为内联 IStyleData 对象；用户编辑/新建格
 *   cell.s 为工作簿级 styles 表的 id 字符串。读取走双态兼容（对象直用 / 字符串
 *   查 snapshot.styles 表），参照 @univerjs/core Styles.getStyleByCell 实现。
 * - 公式存 f（'=B2*10' 形态）+ 缓存结果 v；导出还原 exceljs { formula, result }。
 * - freeze：Univer IFreeze.xSplit=固定列数、ySplit=固定行数，与 exceljs view
 *   的 xSplit/ySplit 同义（exceljs README：xSplit = how many columns to freeze），
 *   直接同名映射，不交换。
 * - 列宽/行高：Univer 与 exceljs 都按「自定义宽度/高度」原值写出，导入侧若
 *   产生该字段则原样保留；缺省不写（保持 exceljs 默认）。
 * - 插件数据（筛选/验证/条件格式/批注）不在 cellData，在快照 resources 数组
 *   （getSnapshot 经 ResourceLoaderService 合并）；导出解析对应 resource 条目映射，
 *   往返有损处（自定义筛选条件、iconSet 图标、批注回复串）诚实丢弃。
 */

/** 快照 resources 数组条目（IResourceLoaderService 产物形状） */
interface ResourceEntry {
  name: string
  data: string
}

/** resource 名常量（与各插件 0.25.1 源码逐一核对） */
const FILTER_RESOURCE = 'SHEET_FILTER_PLUGIN'
const DV_RESOURCE = 'SHEET_DATA_VALIDATION_PLUGIN'
const CF_RESOURCE = 'SHEET_CONDITIONAL_FORMATTING_PLUGIN'
const COMMENT_RESOURCE = 'SHEET_UNIVER_THREAD_COMMENT_PLUGIN'

/** 解析快照 resources：name → JSON.parse 后的载荷；缺失/脏数据跳过 */
function parseResources(snapshot: Record<string, unknown>): Map<string, any> {
  const out = new Map<string, any>()
  for (const entry of (snapshot.resources || []) as ResourceEntry[]) {
    if (!entry || typeof entry.name !== 'string' || typeof entry.data !== 'string') continue
    try {
      const parsed = JSON.parse(entry.data)
      if (parsed && typeof parsed === 'object') out.set(entry.name, parsed)
    } catch {
      // 脏 resource 条目不阻断导出
    }
  }
  return out
}

/** IRange（0 基）→ sqref 字符串（如 A1:B2）；非法范围返回 null */
function rangeToSqref(r: { startRow: number; startColumn: number; endRow: number; endColumn: number }): string | null {
  const nums = [r.startRow, r.startColumn, r.endRow, r.endColumn]
  if (nums.some(n => !Number.isInteger(n) || n < 0)) return null
  return `${colLetter(r.startColumn)}${r.startRow + 1}:${colLetter(r.endColumn)}${r.endRow + 1}`
}

/** Univer IStyleBase → exceljs 样式（复用 toExcelStyle；条件格式样式与单元格样式同构子集） */
function toCfStyle(styleBase: unknown): Partial<ExcelJS.Style> | undefined {
  if (!styleBase || typeof styleBase !== 'object') return undefined
  return toExcelStyle(styleBase as Record<string, any>)
}

/** IValueConfig（CFValueType 字符串枚举）→ exceljs Cfvo */
function toCfvo(v: { type?: unknown; value?: unknown }): ExcelJS.Cvfo | null {
  if (typeof v.type !== 'string') return null
  // min/max 与 exceljs CfvoTypes 同名直映；num/percent/percentile/formula 同名
  const t = v.type as string
  if (!['num', 'min', 'max', 'percent', 'percentile', 'formula'].includes(t)) return null
  const out: ExcelJS.Cvfo = { type: t as ExcelJS.CfvoTypes }
  if (typeof v.value === 'number') out.value = v.value
  return out
}

/**
 * Univer 条件格式规则配置 → exceljs ConditionalFormattingRule。
 * 支持映射：number→cellIs、formula→expression、text→containsText、average→aboveAverage、
 * rank→top10、timePeriod→timePeriod、colorScale、dataBar（色值 exceljs 表达不了，丢）。
 * uniqueValues/duplicateValues/iconSet exceljs 无对应类型，跳过（往返有损声明）。
 */
function toExcelCfRule(config: any, priority: number): ExcelJS.ConditionalFormattingRule | null {
  if (!config || typeof config !== 'object') return null
  const style = toCfStyle(config.style)
  const base = { priority, ...(style ? { style } : {}) }
  switch (config.type) {
    case 'highlightCell':
      switch (config.subType) {
        case 'number': {
          if (typeof config.operator !== 'string') return null
          const formulae = Array.isArray(config.value) ? (config.value as unknown[]).map(String) : [String(config.value ?? '')]
          return { ...base, type: 'cellIs', operator: config.operator, formulae } as ExcelJS.CellIsRuleType
        }
        case 'formula':
          return { ...base, type: 'expression', formulae: [String(config.value ?? '')] } as ExcelJS.ExpressionRuleType
        case 'text':
          return {
            ...base,
            type: 'containsText',
            operator: 'text',
            text: String(config.value ?? ''),
          } as unknown as ExcelJS.ContainsTextRuleType
        case 'average':
          return {
            ...base,
            type: 'aboveAverage',
            aboveAverage: String(config.operator || '').startsWith('greaterThan'),
          } as ExcelJS.AboveAverageRuleType
        case 'rank':
          return {
            ...base,
            type: 'top10',
            rank: Number(config.value) || 10,
            percent: config.isPercent === true,
            bottom: config.isBottom === true,
          } as ExcelJS.Top10RuleType
        case 'timePeriod':
          return { ...base, type: 'timePeriod', timePeriod: config.operator } as unknown as ExcelJS.TimePeriodRuleType
        default:
          return null
      }
    case 'colorScale': {
      const cfg = config.config
      if (!Array.isArray(cfg)) return null
      const cfvo: ExcelJS.Cvfo[] = []
      const color: Partial<ExcelJS.Color>[] = []
      for (const item of cfg) {
        const c = toCfvo(item.value || {})
        if (c) cfvo.push(c)
        if (typeof item.color === 'string' && item.color) {
          color.push({ argb: argbLikeToExcel(item.color) })
        }
      }
      if (!cfvo.length || !color.length) return null
      return { ...base, type: 'colorScale', cfvo, color } as ExcelJS.ColorScaleRuleType
    }
    case 'dataBar': {
      const cfg = config.config || {}
      const cfvo = [cfg.min, cfg.max].map(v => toCfvo(v || {})).filter((v): v is ExcelJS.Cvfo => v !== null)
      if (!cfvo.length) return null
      return {
        ...base,
        type: 'dataBar',
        cfvo,
        gradient: cfg.isGradient !== false,
        showValue: config.isShowValue !== false,
      } as ExcelJS.DataBarRuleType
    }
    default:
      return null
  }
}

/** Univer 条件格式颜色（#RRGGBB）→ exceljs Color（argb 形态） */
function argbLikeToExcel(rgb: string): string {
  const hex = rgb.replace(/^#/, '').toUpperCase()
  return /^[0-9A-F]{6}$/.test(hex) ? `FF${hex}` : hex
}

/** Univer BorderStyleTypes 枚举值 → exceljs 边框样式名（导入侧映射的逆表） */
const UNIVER_TO_EXCELJS_BORDER: Record<number, ExcelJS.BorderStyle> = {
  1: 'thin',
  2: 'hair',
  3: 'dotted',
  4: 'dashed',
  5: 'dashDot',
  6: 'dashDotDot',
  7: 'double',
  8: 'medium',
  9: 'mediumDashed',
  10: 'mediumDashDot',
  11: 'mediumDashDotDot',
  12: 'slantDashDot',
  13: 'thick',
}

/** Univer HorizontalAlign 枚举 → exceljs 水平对齐 */
const HORIZONTAL: Record<number, string> = {
  1: 'left',
  2: 'center',
  3: 'right',
  4: 'justify',
  5: 'justify', // BOTH 同按 justify 保真
  6: 'distributed',
}

/** Univer VerticalAlign 枚举 → exceljs 垂直对齐 */
const VERTICAL: Record<number, string> = {
  1: 'top',
  2: 'middle',
  3: 'bottom',
}

/** CustomRangeType.HYPERLINK（@univerjs/core 0.25.1 枚举值 0） */
const CUSTOM_RANGE_HYPERLINK = 0

/** Univer 富文本 body → 显示纯文本（dataStream 去尾部 \r\n） */
function bodyToPlainText(body: { dataStream?: unknown } | undefined): string {
  const ds = body?.dataStream
  if (typeof ds !== 'string') return ''
  return ds.replace(/[\r\n]+$/, '')
}

/** Univer ICellData（宽松形态）→ exceljs 单元格值 */
function fromCellValue(cv: any): ExcelJS.CellValue {
  if (!cv) return null
  if (typeof cv.f === 'string' && cv.f.startsWith('=')) {
    return {
      formula: cv.f.slice(1),
      result: cv.v ?? undefined,
    } as ExcelJS.CellFormulaValue
  }
  if (cv.v !== undefined) return cv.v as ExcelJS.CellValue
  if (typeof cv.p === 'object' && cv.p) {
    // 超链接：URL 存富文本 body.customRanges（rangeType=HYPERLINK，properties.url）——
    // 还原为 exceljs { text, hyperlink }，比 JSON 串降级保真
    const body = (cv.p as any).body
    const ranges = Array.isArray(body?.customRanges) ? body.customRanges : []
    const link = ranges.find((r: any) => r && r.rangeType === CUSTOM_RANGE_HYPERLINK && typeof r.properties?.url === 'string')
    if (link) {
      const text = bodyToPlainText(body)
      return { text: text || String(link.properties.url), hyperlink: link.properties.url } as ExcelJS.CellHyperlinkValue
    }
    return JSON.stringify(cv.p) // richText 宽松降级
  }
  return null
}

/**
 * 双态取样式：cell.s 为内联 IStyleData 对象直接返回；为字符串则查工作簿级
 * styles 表（SnapshotStylesKey → IStyleData）。取不到返回 undefined。
 */
function resolveStyle(cell: { s?: unknown }, stylesTable: Record<string, unknown> | undefined): Record<string, any> | undefined {
  const s = cell.s
  if (!s) return undefined
  if (typeof s === 'object') return s as Record<string, any>
  if (typeof s === 'string' && stylesTable) {
    const hit = stylesTable[s]
    if (hit && typeof hit === 'object') return hit as Record<string, any>
  }
  return undefined
}

/** Univer IColorStyle（#RRGGBB 或 rgb(r,g,b)）→ exceljs ARGB（FF 前缀 alpha） */
function toArgb(color: { rgb?: unknown } | undefined | null): { argb: string } | undefined {
  const rgb = color?.rgb
  if (typeof rgb !== 'string' || !rgb) return undefined
  if (/^#[0-9A-Fa-f]{6}$/.test(rgb)) return { argb: `FF${rgb.slice(1).toUpperCase()}` }
  // rgb(r, g, b) 形态：解析后重组
  const m = /^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/.exec(rgb)
  if (m) {
    const hex = [1, 2, 3].map(i => Number(m[i]).toString(16).toUpperCase().padStart(2, '0')).join('')
    return { argb: `FF${hex}` }
  }
  return undefined
}

/** Univer IStyleData → exceljs Partial<Style>；空样式返回 undefined */
function toExcelStyle(st: Record<string, any> | undefined): Partial<ExcelJS.Style> | undefined {
  if (!st || typeof st !== 'object') return undefined
  const out: Partial<ExcelJS.Style> = {}
  let touched = false

  // 字体：ff 字族 / fs 字号 / bl 粗体 / it 斜体 / ul·st 划线 / cl 字色
  const font: Partial<ExcelJS.Font> = {}
  if (typeof st.ff === 'string' && st.ff) {
    font.name = st.ff
    touched = true
  }
  if (typeof st.fs === 'number' && st.fs > 0) {
    font.size = st.fs
    touched = true
  }
  if (st.bl === 1) {
    font.bold = true
    touched = true
  }
  if (st.it === 1) {
    font.italic = true
    touched = true
  }
  if (st.ul && typeof st.ul === 'object' && st.ul.s === 1) {
    font.underline = true
    touched = true
  }
  if (st.st && typeof st.st === 'object' && st.st.s === 1) {
    font.strike = true
    touched = true
  }
  const cl = toArgb(st.cl)
  if (cl) {
    font.color = cl
    touched = true
  }
  if (Object.keys(font).length) out.font = font as ExcelJS.Font

  // 背景：bg → solid pattern fill
  const bg = toArgb(st.bg)
  if (bg) {
    out.fill = { type: 'pattern', pattern: 'solid', fgColor: bg }
    touched = true
  }

  // 边框：bd 的 t/r/b/l → exceljs 四边
  if (st.bd && typeof st.bd === 'object') {
    const border: Partial<ExcelJS.Borders> = {}
    const sides: [string, keyof ExcelJS.Borders][] = [
      ['t', 'top'],
      ['r', 'right'],
      ['b', 'bottom'],
      ['l', 'left'],
    ]
    let hasBorder = false
    for (const [univerSide, excelSide] of sides) {
      const edge = st.bd[univerSide]
      if (edge && typeof edge === 'object' && edge.s !== undefined) {
        const style = UNIVER_TO_EXCELJS_BORDER[edge.s as number]
        if (style) {
          const color = toArgb(edge.cl)
          border[excelSide] = { style, ...(color ? { color } : {}) }
          hasBorder = true
        }
      }
    }
    if (hasBorder) {
      out.border = border
      touched = true
    }
  }

  // 数字格式：n.pattern
  if (st.n && typeof st.n === 'object' && typeof st.n.pattern === 'string' && st.n.pattern) {
    if (st.n.pattern !== 'General') {
      out.numFmt = st.n.pattern
      touched = true
    }
  }

  // 对齐与换行：ht/vt/tb（WrapStrategy.WRAP=3）
  const alignment: Partial<ExcelJS.Alignment> = {}
  const h = HORIZONTAL[st.ht as number]
  if (h) {
    alignment.horizontal = h as ExcelJS.Alignment['horizontal']
    touched = true
  }
  const v = VERTICAL[st.vt as number]
  if (v) {
    alignment.vertical = v as ExcelJS.Alignment['vertical']
    touched = true
  }
  if (st.tb === 3) {
    alignment.wrapText = true
    touched = true
  }
  if (Object.keys(alignment).length) out.alignment = alignment

  return touched ? out : undefined
}

/** 列序号（0 基）→ A1 列字母（A→0 … Z→25, AA→26） */
function colLetter(idx: number): string {
  let s = ''
  let n = idx + 1
  while (n > 0) {
    const r = (n - 1) % 26
    s = String.fromCharCode(65 + r) + s
    n = Math.floor((n - 1) / 26)
  }
  return s
}

/**
 * Univer 快照 → ExcelJS.Workbook（不触发下载；测试与 downloadWorkbook 共用）。
 * 宽松读取：字段缺失即跳过对应能力，不抛错。
 */
export async function buildExcelJSFromSnapshot(snapshot: Record<string, unknown>): Promise<ExcelJS.Workbook> {
  const wb = new ExcelJS.Workbook()
  const sheets = (snapshot.sheets || {}) as Record<string, any>
  const order = (snapshot.sheetOrder || Object.keys(sheets)) as string[]
  const stylesTable = snapshot.styles as Record<string, unknown> | undefined
  const resources = parseResources(snapshot)
  const filterMap: Record<string, any> = resources.get(FILTER_RESOURCE) || {}
  const dvMap: Record<string, any> = resources.get(DV_RESOURCE) || {}
  const cfMap: Record<string, any> = resources.get(CF_RESOURCE) || {}
  const commentMap: Record<string, any> = resources.get(COMMENT_RESOURCE) || {}

  for (const sheetId of order) {
    const sh = sheets[sheetId]
    if (!sh) continue
    const ws = wb.addWorksheet(sh.name || sheetId)

    // 单元格：值 + 双态样式
    const cellData = (sh.cellData || {}) as Record<string, Record<string, any>>
    for (const rowKey of Object.keys(cellData)) {
      const rowIdx = Number(rowKey)
      if (!Number.isInteger(rowIdx) || rowIdx < 0) continue
      const row = cellData[rowKey]
      for (const colKey of Object.keys(row)) {
        const colIdx = Number(colKey)
        if (!Number.isInteger(colIdx) || colIdx < 0) continue
        const cell = row[colKey]
        if (!cell || typeof cell !== 'object') continue
        const target = ws.getCell(`${colLetter(colIdx)}${rowIdx + 1}`)
        const value = fromCellValue(cell)
        if (value !== null) target.value = value
        const style = toExcelStyle(resolveStyle(cell, stylesTable))
        if (style) target.style = style
      }
    }

    // 合并单元格：IRange（0 基）→ exceljs 1 基行列
    for (const merge of (sh.mergeData || []) as Array<{
      startRow: number
      startColumn: number
      endRow: number
      endColumn: number
    }>) {
      if (!Number.isInteger(merge?.startRow) || !Number.isInteger(merge?.startColumn) || !Number.isInteger(merge?.endRow) || !Number.isInteger(merge?.endColumn)) {
        continue
      }
      try {
        ws.mergeCells(merge.startRow + 1, merge.startColumn + 1, merge.endRow + 1, merge.endColumn + 1)
      } catch {
        // 交叠/越界的合并区间跳过，不阻断导出
      }
    }

    // 列宽：columnData[c].w（原值直写，exceljs 视为自定义宽度）
    const columnData = (sh.columnData || {}) as Record<string, { w?: unknown; hd?: unknown }>
    for (const colKey of Object.keys(columnData)) {
      const colIdx = Number(colKey)
      const col = columnData[colKey]
      if (!Number.isInteger(colIdx) || colIdx < 0 || !col) continue
      if (typeof col.w === 'number' && col.w > 0) ws.getColumn(colIdx + 1).width = col.w
      if (col.hd === 1) ws.getColumn(colIdx + 1).hidden = true
    }

    // 行高：rowData[r].h
    const rowData = (sh.rowData || {}) as Record<string, { h?: unknown; hd?: unknown }>
    for (const rowKey of Object.keys(rowData)) {
      const rowIdx = Number(rowKey)
      const row = rowData[rowKey]
      if (!Number.isInteger(rowIdx) || rowIdx < 0 || !row) continue
      if (typeof row.h === 'number' && row.h > 0) ws.getRow(rowIdx + 1).height = row.h
      if (row.hd === 1) ws.getRow(rowIdx + 1).hidden = true
    }

    // 冻结：Univer IFreeze 与 exceljs view 同义（xSplit=固定列数、ySplit=固定行数）
    const freeze = sh.freeze as { xSplit?: unknown; ySplit?: unknown } | undefined
    const xSplit = typeof freeze?.xSplit === 'number' ? freeze.xSplit : 0
    const ySplit = typeof freeze?.ySplit === 'number' ? freeze.ySplit : 0
    if (xSplit > 0 || ySplit > 0) {
      ws.views = [{ state: 'frozen', xSplit, ySplit }]
    }

    exportFilterForSheet(ws, sheetId, filterMap)
    exportDataValidationsForSheet(ws, sheetId, dvMap)
    exportConditionalFormattingForSheet(ws, sheetId, cfMap)
    exportCommentsForSheet(ws, sheetId, commentMap)
  }

  return wb
}

/** 筛选范围导出：resource 的 ref（0 基 IRange）→ exceljs autoFilter（1 基）。
 *  filterColumns（自定义筛选条件）exceljs 无表达力，丢弃。 */
function exportFilterForSheet(ws: ExcelJS.Worksheet, sheetId: string, filterMap: Record<string, any>): void {
  const filter = filterMap[sheetId]
  const ref = filter?.ref
  if (!ref || typeof ref !== 'object') return
  const { startRow, startColumn, endRow, endColumn } = ref
  if ([startRow, startColumn, endRow, endColumn].some(n => !Number.isInteger(n) || n < 0)) return
  ws.autoFilter = {
    from: { row: startRow + 1, column: startColumn + 1 },
    to: { row: endRow + 1, column: endColumn + 1 },
  }
}

/** 数据验证导出：规则的每个 range 一条 exceljs validation（同 payload 复用）。
 *  checkbox/listMultiple/none/any/time 类型 exceljs 无对应，跳过。 */
function exportDataValidationsForSheet(ws: ExcelJS.Worksheet, sheetId: string, dvMap: Record<string, any>): void {
  const rules = dvMap[sheetId]
  if (!Array.isArray(rules)) return
  // exceljs Worksheet 类型未声明 dataValidations（运行时存在，见 exceljs lib/doc/data-validations.js）
  const validations = (ws as unknown as { dataValidations: { add: (sqref: string, v: ExcelJS.DataValidation) => unknown } }).dataValidations
  for (const rule of rules) {
    if (!rule || typeof rule !== 'object' || typeof rule.type !== 'string') continue
    const dvType = rule.type as string
    if (!['list', 'whole', 'decimal', 'date', 'textLength', 'custom'].includes(dvType)) continue
    const sqrefs = ((Array.isArray(rule.ranges) ? rule.ranges : []) as any[]).map(r => rangeToSqref(r)).filter((s): s is string => s !== null)
    if (!sqrefs.length) continue
    const formulae = [rule.formula1, rule.formula2].filter(f => typeof f === 'string' && f !== '') as string[]
    const validation: ExcelJS.DataValidation = {
      type: dvType as ExcelJS.DataValidation['type'],
      formulae,
      ...(typeof rule.operator === 'string' ? { operator: rule.operator as ExcelJS.DataValidationOperator } : {}),
      ...(rule.allowBlank === true ? { allowBlank: true } : {}),
      ...(rule.showErrorMessage === true ? { showErrorMessage: true } : {}),
      ...(typeof rule.error === 'string' ? { error: rule.error } : {}),
      ...(typeof rule.errorTitle === 'string' ? { errorTitle: rule.errorTitle } : {}),
    }
    for (const sqref of sqrefs) validations.add(sqref, validation)
  }
}

/** 条件格式导出：规则数组 → exceljs addConditionalFormatting（ref=第一个 range；
 *  Univer 多 range 规则展开为多条 exceljs 规则共用同一 rule 配置）。 */
function exportConditionalFormattingForSheet(ws: ExcelJS.Worksheet, sheetId: string, cfMap: Record<string, any>): void {
  const rules = cfMap[sheetId]
  if (!Array.isArray(rules)) return
  let priority = 1
  for (const entry of rules) {
    if (!entry || typeof entry !== 'object') continue
    const ranges = (Array.isArray(entry.ranges) ? entry.ranges : []) as any[]
    const sqrefs = ranges.map(r => rangeToSqref(r)).filter((s): s is string => s !== null)
    if (!sqrefs.length) continue
    const excelRule = toExcelCfRule(entry.rule, priority)
    priority += 1
    if (!excelRule) continue
    for (const sqref of sqrefs) {
      try {
        ws.addConditionalFormatting({ ref: sqref, rules: [excelRule] })
      } catch {
        // exceljs 对非法 ref 抛错：跳过该条不阻断导出
      }
    }
  }
}

/** 批注导出：线程 root（含 ref 如 'A5'）→ cell.note 纯文本。
 *  回复串、resolve 状态、附件 exceljs 表达不了，丢弃（往返有损声明）。 */
function exportCommentsForSheet(ws: ExcelJS.Worksheet, sheetId: string, commentMap: Record<string, any>): void {
  const comments = commentMap[sheetId]
  if (!Array.isArray(comments)) return
  for (const comment of comments) {
    if (!comment || typeof comment.ref !== 'string' || comment.parentId) continue
    const m = /^([A-Z]+)(\d+)$/.exec(comment.ref)
    if (!m) continue
    const text = bodyToPlainText(comment.text)
    if (!text) continue
    const address = `${m[1]}${m[2]}`
    const target = ws.getCell(address)
    const existing = typeof target.note === 'string' ? target.note : ''
    target.note = existing ? `${existing}\n${text}` : text
  }
}

/**
 * Univer 快照 → xlsx 二进制（测试用）。返回 exceljs writeBuffer 产物
 * （Node Buffer / 浏览器 polyfill 同构，可作 BlobPart 与 xlsx.load 入参）。
 */
export async function downloadWorkbookBuffer(snapshot: Record<string, unknown>): Promise<Buffer> {
  const wb = await buildExcelJSFromSnapshot(snapshot)
  return wb.xlsx.writeBuffer() as unknown as Promise<Buffer>
}

/** Univer 快照 → xlsx Blob → 浏览器下载 <filename>.xlsx */
export async function downloadWorkbook(snapshot: Record<string, unknown>, filename: string): Promise<void> {
  const buffer = await downloadWorkbookBuffer(snapshot)
  const blob = new Blob([buffer as unknown as BlobPart], {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${filename}.xlsx`
  a.click()
  URL.revokeObjectURL(url)
}
