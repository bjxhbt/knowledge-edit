import ExcelJS from 'exceljs'

/**
 * xlsx 导入转换器（Task 11）：exceljs 解析 File → Univer IWorkbookData 快照形态。
 *
 * Schema 以 @univerjs/core 0.25.1 真实 typedef 为准（lib/types/sheets/typedef.d.ts）：
 * - 样式表是工作簿级 `styles: Record<string, IStyleData>`，cell 经 `cellData[r][c].s` 引用；
 *   Styles.getStyleByCell 同时接受「s 为内联 IStyleData 对象」的宽松形态（源码
 *   `if (cell && Tools.isObject(cell.s)) style = cell.s`），故本转换器按简明路径内联——
 *   每个 cell 自带完整 s，不去重入库。样式往返保真待 Task 12 导出侧与 Task 15 验收确认。
 * - 公式存 `f`（带 = 前缀的原始串），缓存结果存 `v`。
 * - mergeData 挂在 worksheet 级（IRange：startRow/startColumn/endRow/endColumn，0 基）。
 */
const MAX_BYTES = 10 * 1024 * 1024

const EXCELJS_TO_UNIVER_BORDER: Record<string, number> = {
  thin: 1, // BorderStyleTypes.THIN
  hair: 2, // BorderStyleTypes.HAIR
  dotted: 3, // BorderStyleTypes.DOTTED
  dashed: 4, // BorderStyleTypes.DASHED
  dashDot: 5, // BorderStyleTypes.DASH_DOT
  dashDotDot: 6, // BorderStyleTypes.DASH_DOT_DOT
  double: 7, // BorderStyleTypes.DOUBLE
  medium: 8, // BorderStyleTypes.MEDIUM
  mediumDashed: 9, // BorderStyleTypes.MEDIUM_DASHED
  mediumDashDot: 10, // BorderStyleTypes.MEDIUM_DASH_DOT
  mediumDashDotDot: 11, // BorderStyleTypes.MEDIUM_DASH_DOT_DOT
  slantDashDot: 12, // BorderStyleTypes.SLANT_DASH_DOT
  thick: 13, // BorderStyleTypes.THICK
}

/** exceljs ARGB（如 FFFFCC00）→ Univer IColorStyle.rgb（#RRGGBB）；alpha 丢弃 */
function argbToRgb(argb: string | undefined): string | undefined {
  if (!argb) return undefined
  const hex = argb.replace(/^#/, '')
  // exceljs 常给 8 位 ARGB；短值（如 theme 索引意外落到这里）不猜，跳过
  if (!/^[0-9A-Fa-f]{8}$/.test(hex) && !/^[0-9A-Fa-f]{6}$/.test(hex)) return undefined
  const six = hex.length === 8 ? hex.slice(2) : hex
  return `#${six.toUpperCase()}`
}

/** exceljs 单元格值 → Univer ICellData（v 值 / f 公式串） */
function toCellValue(cell: ExcelJS.Cell | undefined): Record<string, unknown> | undefined {
  if (!cell) return undefined
  const value = cell.value
  if (value === null || value === undefined) return undefined
  // 公式对象：{ formula, result? }；富文本对象与超链接对象按可取文本降级
  if (typeof value === 'object' && !(value instanceof Date)) {
    const v = value as {
      formula?: string
      sharedFormula?: string
      result?: unknown
      richText?: { text: string }[]
      text?: string
      hyperlink?: string
    }
    // 公式（含 sharedFormula 从属格）：cell.formula getter 内部对从属格做
    // slideFormula(master.formula, master.address, this.address) 平移换算，
    // 得到换算后的真实公式文本；对非公式格返回 null/undefined
    if (typeof v.formula === 'string' || typeof v.sharedFormula === 'string') {
      const formula = cell.formula
      if (typeof formula === 'string' && formula) {
        return { f: `=${formula}`, v: normalizeScalar(v.result ?? '') }
      }
    }
    if (Array.isArray(v.richText)) {
      return { v: v.richText.map(t => t.text).join('') }
    }
    if (typeof v.text === 'string') {
      // 超链接等 { text, hyperlink }——保显示文本
      return { v: v.text }
    }
    // 未知对象形态：不猜，置空
    return { v: '' }
  }
  if (value instanceof Date) {
    return { v: value.toISOString().slice(0, 10) }
  }
  return { v: value as string | number | boolean }
}

/** 公式缓存结果收敛到 Univer CellValue 能接受的标量 */
function normalizeScalar(result: unknown): string | number | boolean {
  if (result === null || result === undefined) return ''
  if (result instanceof Date) return result.toISOString().slice(0, 10)
  if (typeof result === 'object') return ''
  return result as string | number | boolean
}

/** exceljs font/fill/border/numFmt/align → Univer IStyleData（宽松：能带则带，取不到跳过） */
function toStyle(cell: ExcelJS.Cell): Record<string, unknown> | undefined {
  // exceljs 的 Cell extends Style，取值面为 Partial<Style>
  const source: Partial<ExcelJS.Style> = cell.style
  if (!source || typeof source !== 'object') return undefined
  const style: Record<string, unknown> = {}
  const { font, fill, border, numFmt, alignment } = source

  if (font && typeof font === 'object') {
    if (font.bold) style.bl = 1
    if (font.italic) style.it = 1
    if (typeof font.size === 'number' && font.size > 0) style.fs = font.size
    if (typeof font.name === 'string' && font.name) style.ff = font.name
    if (font.underline) style.ul = { s: 1 }
    if (font.strike) style.st = { s: 1 }
    const cl = argbToRgb(font.color?.argb)
    if (cl) style.cl = { rgb: cl }
  }
  if (fill && typeof fill === 'object' && fill.type === 'pattern') {
    // Fill 联合类型已按 type==='pattern' 收敛为 FillPattern
    const pf = fill as ExcelJS.FillPattern
    if (pf.pattern === 'solid') {
      const bg = argbToRgb(pf.fgColor?.argb)
      if (bg) style.bg = { rgb: bg }
    }
  }
  if (border && typeof border === 'object') {
    const bd: Record<string, unknown> = {}
    const sides: [keyof ExcelJS.Borders, string][] = [
      ['top', 't'],
      ['right', 'r'],
      ['bottom', 'b'],
      ['left', 'l'],
    ]
    for (const [excelSide, univerSide] of sides) {
      const edge = border[excelSide]
      if (edge && typeof edge === 'object' && edge.style) {
        const s = EXCELJS_TO_UNIVER_BORDER[edge.style]
        const cl = argbToRgb(edge.color?.argb)
        if (s !== undefined) bd[univerSide] = { s, ...(cl ? { cl: { rgb: cl } } : {}) }
      }
    }
    if (Object.keys(bd).length) style.bd = bd
  }
  if (typeof numFmt === 'string' && numFmt && numFmt !== 'General') {
    style.n = { pattern: numFmt }
  }
  if (alignment && typeof alignment === 'object') {
    const H: Record<string, number> = { left: 1, center: 2, right: 3, justify: 4 }
    const V: Record<string, number> = { top: 1, middle: 2, bottom: 3, distributed: 3 }
    if (alignment.horizontal && H[alignment.horizontal] !== undefined) style.ht = H[alignment.horizontal]
    if (alignment.vertical && V[alignment.vertical] !== undefined) style.vt = V[alignment.vertical]
    // WrapStrategy：OVERFLOW=1、CLIP=2、WRAP=3
    if (alignment.wrapText) style.tb = 3 // WrapStrategy.WRAP
  }
  return Object.keys(style).length ? style : undefined
}

/** A1 引用列（A→0，B→1，AA→26） */
function colRefToIndex(ref: string): number {
  return ref.split('').reduce((acc, ch) => acc * 26 + (ch.charCodeAt(0) - 64), 0) - 1
}

/** "A1:B2" 合并引用 → IRange（0 基）；解析失败返回 null */
function parseMergeRef(ref: string): Record<string, number> | null {
  const m = /^([A-Z]+)(\d+):([A-Z]+)(\d+)$/.exec(ref)
  if (!m) return null
  return {
    startRow: Number(m[2]) - 1,
    startColumn: colRefToIndex(m[1]),
    endRow: Number(m[4]) - 1,
    endColumn: colRefToIndex(m[3]),
  }
}

/** sqref（"A1" 或 "A1:B2"）→ IRange（0 基）；解析失败返回 null */
function parseSqref(sqref: string): Record<string, number> | null {
  if (!sqref.includes(':')) {
    const m = /^([A-Z]+)(\d+)$/.exec(sqref.trim())
    if (!m) return null
    const row = Number(m[2]) - 1
    const col = colRefToIndex(m[1])
    if (row < 0 || col < 0) return null
    return { startRow: row, startColumn: col, endRow: row, endColumn: col }
  }
  return parseMergeRef(sqref)
}

/** 规则/批注条目 uid：与 mutationBus.generateMutationId 同款守卫模式 */
function generateUid(prefix: string): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return `${prefix}-${crypto.randomUUID()}`
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
}

/** Univer 资源名常量（与各插件 0.25.1 源码及导出侧 exportXlsx.ts 一致） */
const FILTER_RESOURCE = 'SHEET_FILTER_PLUGIN'
const DV_RESOURCE = 'SHEET_DATA_VALIDATION_PLUGIN'
const CF_RESOURCE = 'SHEET_CONDITIONAL_FORMATTING_PLUGIN'
const COMMENT_RESOURCE = 'SHEET_UNIVER_THREAD_COMMENT_PLUGIN'

/** exceljs DataValidation.type → Univer DataValidationType（可映射子集） */
const DV_TYPE_TO_UNIVER: Record<string, string> = {
  list: 'list',
  whole: 'whole',
  decimal: 'decimal',
  date: 'date',
  textLength: 'textLength',
  custom: 'custom',
}

/** exceljs 条件格式样式（Partial<Style>）→ Univer IStyleBase（宽松子集） */
function cfStyleToUniver(style: Partial<ExcelJS.Style> | undefined): Record<string, unknown> | undefined {
  if (!style || typeof style !== 'object') return undefined
  const out: Record<string, unknown> = {}
  const font = style.font
  if (font && typeof font === 'object') {
    if (font.bold) out.bl = 1
    if (font.italic) out.it = 1
    if (typeof font.size === 'number' && font.size > 0) out.fs = font.size
    const cl = argbToRgb(font.color?.argb)
    if (cl) out.cl = { rgb: cl }
  }
  const fill = style.fill
  if (fill && typeof fill === 'object' && (fill as ExcelJS.FillPattern).pattern === 'solid') {
    const bg = argbToRgb((fill as ExcelJS.FillPattern).fgColor?.argb)
    if (bg) out.bg = { rgb: bg }
  }
  return Object.keys(out).length ? out : undefined
}

/** exceljs Cfvo → Univer IValueConfig */
function cfvoToUniver(cfvo: { type?: unknown; value?: unknown } | undefined): Record<string, unknown> {
  return { type: typeof cfvo?.type === 'string' ? cfvo.type : 'min', value: cfvo?.value }
}

/** #RRGGBB 缺省兜底（exceljs 不携带 dataBar 色值时的 Excel 默认蓝） */
const DATABAR_DEFAULT_COLOR = '#638EC6'

/**
 * exceljs 条件格式规则 → Univer 条件格式规则配置（IConditionalFormattingRuleConfig）。
 * 映射 cellIs/expression/containsText/aboveAverage/top10/timePeriod/colorScale/dataBar；
 * iconSet 的图标集映射复杂且低频，导入侧跳过（往返有损声明见设计 §6.3）。
 */
function excelCfRuleToUniver(rule: Record<string, any>): Record<string, unknown> | null {
  const style = cfStyleToUniver(rule.style)
  const base = style ? { style } : {}
  switch (rule.type) {
    case 'cellIs': {
      const operator = typeof rule.operator === 'string' ? rule.operator : 'greaterThan'
      const nums = (Array.isArray(rule.formulae) ? rule.formulae : [rule.formulae]).map((f: unknown) => {
        const n = Number(f)
        return Number.isFinite(n) ? n : 0
      })
      // Univer INumberHighlightCell：between/notBetween 是二元组，其余是单值
      const value = operator === 'between' || operator === 'notBetween' ? [nums[0] ?? 0, nums[1] ?? 0] : (nums[0] ?? 0)
      return {
        ...base,
        type: 'highlightCell',
        subType: 'number',
        operator,
        value,
      }
    }
    case 'expression':
      return { ...base, type: 'highlightCell', subType: 'formula', value: String(rule.formulae?.[0] ?? '') }
    case 'containsText':
      return { ...base, type: 'highlightCell', subType: 'text', operator: 'containsText', value: String(rule.text ?? '') }
    case 'aboveAverage':
      return { ...base, type: 'highlightCell', subType: 'average', operator: rule.aboveAverage === false ? 'lessThan' : 'greaterThan' }
    case 'top10':
      return {
        ...base,
        type: 'highlightCell',
        subType: 'rank',
        value: Number(rule.rank) || 10,
        isPercent: rule.percent === true,
        isBottom: rule.bottom === true,
      }
    case 'timePeriod':
      return { ...base, type: 'highlightCell', subType: 'timePeriod', operator: String(rule.timePeriod ?? 'today') }
    case 'colorScale': {
      const cfvo = Array.isArray(rule.cfvo) ? rule.cfvo : []
      const colors = Array.isArray(rule.color) ? rule.color : []
      const config = colors.map((c: { argb?: unknown }, i: number) => ({
        index: i,
        color: argbToRgb(typeof c.argb === 'string' ? c.argb : undefined) || '#000000',
        value: cfvoToUniver(cfvo[i]),
      }))
      return config.length >= 2 ? { type: 'colorScale', config } : null
    }
    case 'dataBar': {
      const cfvo = Array.isArray(rule.cfvo) ? rule.cfvo : []
      return {
        type: 'dataBar',
        isShowValue: rule.showValue !== false,
        config: {
          min: cfvoToUniver(cfvo[0]),
          max: cfvoToUniver(cfvo[cfvo.length - 1]),
          isGradient: rule.gradient !== false,
          // exceljs 不携带 dataBar 色值，用 Excel 默认蓝兜底
          positiveColor: DATABAR_DEFAULT_COLOR,
          nativeColor: DATABAR_DEFAULT_COLOR,
        },
      }
    }
    default:
      return null
  }
}

/**
 * 同列单格范围合并：exceljs 读回端把 E1:E6 展开成 E1…E6 逐格条目，分组后按
 * 「同列（或同行）且连续」合并回矩形，还原最常见的下拉列表整列范围。
 * 一般形状（L 形/散点）不合并，逐格表达语义等价。
 */
function mergeSingleCellColumns(ranges: Array<Record<string, number>>): Array<Record<string, number>> {
  const singles = ranges.filter(r => r.startRow === r.endRow && r.startColumn === r.endColumn)
  if (singles.length < 2 || singles.length !== ranges.length) return ranges

  const byColumn = new Map<number, number[]>()
  for (const r of singles) {
    const rows = byColumn.get(r.startColumn) ?? []
    rows.push(r.startRow)
    byColumn.set(r.startColumn, rows)
  }
  const byRow = new Map<number, number[]>()
  for (const r of singles) {
    const cols = byRow.get(r.startRow) ?? []
    cols.push(r.startColumn)
    byRow.set(r.startRow, cols)
  }

  const merged: Array<Record<string, number>> = []
  let rest = singles.slice()
  // 竖向：同列连续行
  for (const [col, rows] of byColumn) {
    if (rows.length < 2) continue
    rows.sort((a, b) => a - b)
    let start = rows[0]
    let prev = rows[0]
    const flush = () => merged.push({ startRow: start, startColumn: col, endRow: prev, endColumn: col })
    for (const row of rows.slice(1)) {
      if (row === prev + 1) {
        prev = row
      } else {
        flush()
        start = row
        prev = row
      }
    }
    flush()
    rest = rest.filter(r => r.startColumn !== col)
  }
  // 横向：同行连续列
  for (const [row, cols] of byRow) {
    if (cols.length < 2) continue
    const stillSingle = rest.filter(r => r.startRow === row)
    if (stillSingle.length !== cols.length) continue
    cols.sort((a, b) => a - b)
    let start = cols[0]
    let prev = cols[0]
    const flush = () => merged.push({ startRow: row, startColumn: start, endRow: row, endColumn: prev })
    for (const col of cols.slice(1)) {
      if (col === prev + 1) {
        prev = col
      } else {
        flush()
        start = col
        prev = col
      }
    }
    flush()
    rest = rest.filter(r => r.startRow !== row)
  }
  return [...merged, ...rest]
}

/**
 * ExcelJS.Workbook → Univer IWorkbookData 形态（宽松 Record<string, unknown>，
 * 供 univerAPI.createWorkbook 消费）。worksheet 用 `sheet-{序号}` 作 id（Univer
 * 默认同款形态），顺序即 sheetOrder。
 *
 * 插件数据回灌（设计 §6.2）：筛选/数据验证/条件格式/批注转成 resource 条目
 * （{ name: 插件资源名, data: JSON 字符串 }）挂快照 resources 数组——createWorkbook
 * 的 ResourceLoaderService 会按 resource 名回灌各插件 Model。往返有损处
 * （自定义筛选条件、iconSet 图标集、批注回复串/resolve 状态）诚实丢弃。
 */
export async function buildWorkbookDataFromExcelJS(wb: ExcelJS.Workbook): Promise<Record<string, unknown>> {
  const sheets: Record<string, Record<string, unknown>> = {}
  const sheetOrder: string[] = []
  const resources: Array<{ name: string; data: string }> = []
  const filterMap: Record<string, unknown> = {}
  const dvMap: Record<string, unknown> = {}
  const cfMap: Record<string, unknown> = {}
  const commentMap: Record<string, unknown> = {}

  // 遍历用 wb.worksheets（0 基数组，按 orderNo 排序）而非 eachSheet——后者的回调第二参是
  // sheet.id（从 1 起），原实现 `sheet-${id + 1}` 会让首个 sheet 拿到 sheet-2（既有缺陷）
  wb.worksheets.forEach((ws, idx) => {
    const sheetId = `sheet-${idx + 1}`
    sheetOrder.push(sheetId)

    const cellData: Record<number, Record<number, Record<string, unknown>>> = {}
    const comments: Array<Record<string, unknown>> = []
    ws.eachRow({ includeEmpty: true }, (row, rowIndex) => {
      row.eachCell({ includeEmpty: true }, (cell, colIndex) => {
        // 合并区镜像格（exceljs 读回后从属格返回主格值/type=Merge）跳过：
        // xlsx 语义只有主格存内容，从属格在 Univer 由 mergeData 表达，写镜像会双重显示
        if (cell.type === ExcelJS.ValueType.Merge) return
        const entry: Record<string, unknown> = {}
        const value = cell.value
        // 超链接格 { text, hyperlink }：还原为富文本 body + customRanges（与
        // sheets-hyper-link 插件自身写入单元格的形态一致），而非普通文本降级
        if (value && typeof value === 'object' && !(value instanceof Date) && typeof (value as { hyperlink?: unknown }).hyperlink === 'string') {
          const hv = value as { text?: unknown; hyperlink: string }
          const display = typeof hv.text === 'string' && hv.text ? hv.text : hv.hyperlink
          entry.p = buildHyperlinkBody(display, hv.hyperlink)
        } else {
          const cv = toCellValue(cell)
          if (cv) Object.assign(entry, cv)
        }
        const st = toStyle(cell)
        if (st) entry.s = st // 内联样式（见文件头注记）
        if (Object.keys(entry).length === 0) return // 无值无样式的空格不建条目
        ;(cellData[rowIndex - 1] ||= {})[colIndex - 1] = entry

        // 批注：note → 单线程单条 root comment（回复串/resolve 不可表达，丢弃）
        const noteText = extractNoteText(cell.note)
        if (noteText) {
          const id = generateUid('imported-note')
          const ref = `${colLetter(colIndex - 1)}${rowIndex}`
          comments.push({
            id,
            threadId: id,
            ref,
            personId: 'imported',
            text: { dataStream: `${noteText}\r\n` },
            dT: new Date().toISOString(),
            updateT: new Date().toISOString(),
            unitId: 'collab-sheet',
            subUnitId: sheetId,
            resolved: false,
            children: [],
          })
        }
      })
    })

    const mergeData = (ws.model?.merges || []).map(parseMergeRef).filter((r): r is Record<string, number> => r !== null)

    sheets[sheetId] = {
      id: sheetId,
      name: ws.name,
      cellData,
      mergeData,
      // exceljs 的 rowCount/columnCount 是「有内容的范围」，留 20 行/10 列余量便于续编
      rowCount: Math.max(ws.rowCount, 20),
      columnCount: Math.max(ws.columnCount, 10),
      status: 1, // SheetStatus.Visible
    }

    // ---- 插件 resource 条目（本 sheet 维度）----

    // 筛选范围：exceljs autoFilter → ref（0 基 IRange）。读回形态两种：
    // 字符串 "A1:D3"（exceljs 读取器）或 { from, to } 对象（写入侧内存对象）。
    // 自定义筛选条件不可表达，丢。
    const autoFilter = ws.autoFilter as unknown
    if (typeof autoFilter === 'string') {
      const range = parseSqref(autoFilter)
      if (range) filterMap[sheetId] = { ref: range, filterColumns: [] }
    } else if (autoFilter && typeof autoFilter === 'object') {
      const { from, to } = autoFilter as { from?: { row?: number; column?: number }; to?: { row?: number; column?: number } }
      if (from?.row && from?.column && to?.row && to?.column) {
        filterMap[sheetId] = {
          ref: { startRow: from.row - 1, startColumn: from.column - 1, endRow: to.row - 1, endColumn: to.column - 1 },
          filterColumns: [],
        }
      }
    }

    // 数据验证：exceljs 读取器把范围展开成逐格条目（E1:E6 → E1…E6 各一条），
    // 按验证载荷指纹分组还原为多 range 的单条 Univer 规则，避免规则数爆炸
    const dvModel = (ws as unknown as { dataValidations?: { model?: Record<string, Record<string, unknown>> } }).dataValidations?.model || {}
    const dvGroups = new Map<string, { payload: Record<string, unknown>; ranges: Array<Record<string, number>> }>()
    for (const [sqref, validation] of Object.entries(dvModel)) {
      if (!validation || typeof validation !== 'object') continue
      const type = DV_TYPE_TO_UNIVER[String(validation.type)]
      if (!type) continue
      const range = parseSqref(sqref)
      if (!range) continue
      const formulae = Array.isArray(validation.formulae) ? (validation.formulae as unknown[]) : []
      const payload: Record<string, unknown> = {
        type,
        ...(typeof validation.operator === 'string' ? { operator: validation.operator } : {}),
        ...(typeof formulae[0] === 'string' ? { formula1: formulae[0] } : {}),
        ...(typeof formulae[1] === 'string' ? { formula2: formulae[1] } : {}),
        ...(validation.allowBlank === true ? { allowBlank: true } : {}),
        ...(validation.showErrorMessage === true ? { showErrorMessage: true } : {}),
        ...(typeof validation.error === 'string' ? { error: validation.error } : {}),
        ...(typeof validation.errorTitle === 'string' ? { errorTitle: validation.errorTitle } : {}),
      }
      const key = JSON.stringify(payload)
      const group = dvGroups.get(key)
      if (group) group.ranges.push(range)
      else dvGroups.set(key, { payload, ranges: [range] })
    }
    const dvRules: Array<Record<string, unknown>> = []
    for (const { payload, ranges } of dvGroups.values()) {
      dvRules.push({ uid: generateUid('dv'), ranges: mergeSingleCellColumns(ranges), ...payload })
    }
    if (dvRules.length) dvMap[sheetId] = dvRules

    // 条件格式：exceljs 规则数组 → Univer 规则（cfId 生成；stopIfTrue 固定 false）
    const cfEntries = Array.isArray((ws as unknown as { conditionalFormattings?: unknown[] }).conditionalFormattings) ? (ws as unknown as { conditionalFormattings: Array<Record<string, any>> }).conditionalFormattings : []
    const cfRules: Array<Record<string, unknown>> = []
    for (const entry of cfEntries) {
      if (!entry || typeof entry.ref !== 'string') continue
      const range = parseSqref(entry.ref)
      if (!range) continue
      for (const excelRule of Array.isArray(entry.rules) ? entry.rules : []) {
        const rule = excelCfRuleToUniver(excelRule)
        if (!rule) continue
        cfRules.push({ ranges: [range], cfId: generateUid('cf'), stopIfTrue: false, rule })
      }
    }
    if (cfRules.length) cfMap[sheetId] = cfRules

    if (comments.length) commentMap[sheetId] = comments
  })

  if (Object.keys(filterMap).length) resources.push({ name: FILTER_RESOURCE, data: JSON.stringify(filterMap) })
  if (Object.keys(dvMap).length) resources.push({ name: DV_RESOURCE, data: JSON.stringify(dvMap) })
  if (Object.keys(cfMap).length) resources.push({ name: CF_RESOURCE, data: JSON.stringify(cfMap) })
  if (Object.keys(commentMap).length) resources.push({ name: COMMENT_RESOURCE, data: JSON.stringify(commentMap) })

  return {
    id: 'collab-sheet',
    // exceljs WorkbookProperties 无 title 字段（只有 date1904），统一用固定名，
    // 页面/文档名由调用方（上传元数据）决定
    name: '导入表格',
    appVersion: '0.0.0',
    locale: 'zhCN',
    sheetOrder,
    sheets,
    styles: {},
    ...(resources.length ? { resources } : {}),
  }
}

/** CustomRangeType.HYPERLINK（@univerjs/core 0.25.1 枚举值 0） */
const CUSTOM_RANGE_HYPERLINK = 0

/** 显示文本 + URL → Univer 富文本格 p（IDocumentData：body 携带 dataStream 尾部 \r\n
 *  与 HYPERLINK customRange），形态与 sheets-hyper-link 插件写入单元格一致
 *  （endIndex 为内容末字符 0 基下标）。 */
function buildHyperlinkBody(display: string, url: string): Record<string, unknown> {
  const rangeId = generateUid('link')
  return {
    id: generateUid('doc'),
    documentStyle: {},
    body: {
      dataStream: `${display}\r\n`,
      customRanges: [
        {
          startIndex: 0,
          endIndex: display.length - 1,
          rangeType: CUSTOM_RANGE_HYPERLINK,
          rangeId,
          properties: { url },
        },
      ],
    },
  }
}

/** exceljs 批注 note → 纯文本。读回形态两种：单段纯文本是 string；富文本是 { texts: [{text}] } */
function extractNoteText(note: unknown): string {
  if (typeof note === 'string') return note.trim()
  if (note && typeof note === 'object') {
    const texts = (note as { texts?: Array<{ text?: unknown }> }).texts
    if (Array.isArray(texts)) {
      return texts
        .map(t => (typeof t?.text === 'string' ? t.text : ''))
        .join('')
        .trim()
    }
  }
  return ''
}

/** 0 基列号 → A1 列字母（导入侧批注 ref 构造用，与导出侧 colLetter 同义） */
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

/** xlsx File → Univer IWorkbookData；超 10MB 拒绝 */
export async function parseXlsxToWorkbookData(file: File): Promise<Record<string, unknown>> {
  if (file.size > MAX_BYTES) {
    throw new Error('文件超过 10MB 限制，请拆分后导入')
  }
  const wb = new ExcelJS.Workbook()
  await wb.xlsx.load(await file.arrayBuffer())
  return buildWorkbookDataFromExcelJS(wb)
}
