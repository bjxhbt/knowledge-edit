import { test } from 'vitest'
import assert from 'node:assert/strict'
import ExcelJS from 'exceljs'
import { buildExcelJSFromSnapshot } from './exportXlsx'
import { buildWorkbookDataFromExcelJS } from './importXlsx'

/**
 * xlsx 导入导出往返回归：快照（含筛选/数据验证/条件格式/超链接/批注 resource）
 * → exceljs 写出 → 读回 → 快照。逐插件断言两端映射与循环保真（有损处单独断言丢弃）。
 */

/** 构造含插件 resource 的快照 fixture（resource 载荷形状与各插件 toJson 一致） */
function buildFixtureSnapshot(): Record<string, unknown> {
  return {
    id: 'collab-sheet',
    name: '往返测试',
    sheetOrder: ['sheet-1'],
    sheets: {
      'sheet-1': {
        id: 'sheet-1',
        name: 'Sheet1',
        rowCount: 20,
        columnCount: 10,
        status: 1,
        cellData: {
          0: { 0: { p: { id: 'doc-1', documentStyle: {}, body: { dataStream: '超链接格\r\n', customRanges: [{ startIndex: 0, endIndex: 3, rangeType: 0, rangeId: 'link-1', properties: { url: 'https://example.com' } }] } } }, 1: { v: 1 }, 2: { v: 'B2 批注格' } },
          1: { 0: { f: '=B1*10', v: 10 } },
        },
        freeze: { xSplit: 1, ySplit: 1 },
      },
    },
    styles: {},
    resources: [
      {
        name: 'SHEET_FILTER_PLUGIN',
        data: JSON.stringify({ 'sheet-1': { ref: { startRow: 0, startColumn: 0, endRow: 2, endColumn: 3 }, filterColumns: [] } }),
      },
      {
        name: 'SHEET_DATA_VALIDATION_PLUGIN',
        data: JSON.stringify({
          'sheet-1': [
            {
              uid: 'dv-1',
              type: 'list',
              ranges: [{ startRow: 0, startColumn: 4, endRow: 5, endColumn: 4 }],
              formula1: '甲,乙,丙',
              allowBlank: true,
              showErrorMessage: true,
              errorTitle: '非法输入',
              error: '请从下拉列表选择',
            },
          ],
        }),
      },
      {
        name: 'SHEET_CONDITIONAL_FORMATTING_PLUGIN',
        data: JSON.stringify({
          'sheet-1': [
            {
              cfId: 'cf-1',
              stopIfTrue: false,
              ranges: [{ startRow: 1, startColumn: 1, endRow: 3, endColumn: 1 }],
              rule: { type: 'highlightCell', subType: 'number', operator: 'greaterThan', value: 5, style: { bg: { rgb: '#FF0000' } } },
            },
          ],
        }),
      },
      {
        name: 'SHEET_UNIVER_THREAD_COMMENT_PLUGIN',
        data: JSON.stringify({
          'sheet-1': [
            {
              id: 'tc-1',
              threadId: 'tc-1',
              ref: 'C1',
              personId: 'u-1',
              text: { dataStream: '请核对这一列\r\n' },
              dT: '2026-09-20T00:00:00.000Z',
              updateT: '2026-09-20T00:00:00.000Z',
              unitId: 'collab-sheet',
              subUnitId: 'sheet-1',
              resolved: false,
              children: [],
            },
          ],
        }),
      },
    ],
  }
}

test('往返：筛选/冻结/批注/超链接跨 exceljs 保真', async () => {
  const wb = await buildExcelJSFromSnapshot(buildFixtureSnapshot())
  const ws = wb.worksheets[0]

  // 导出侧：筛选范围（0 基 ref → 1 基 autoFilter）
  assert.deepEqual(ws.autoFilter, { from: { row: 1, column: 1 }, to: { row: 3, column: 4 } })
  // 导出侧：冻结透传
  assert.equal((ws.views?.[0] as { xSplit?: number }).xSplit, 1)
  // 导出侧：批注 → note 纯文本
  assert.equal(ws.getCell('C1').note, '请核对这一列')
  // 导出侧：超链接 → { text, hyperlink }
  const linkCell = ws.getCell('A1').value as { text?: string; hyperlink?: string }
  assert.equal(linkCell.hyperlink, 'https://example.com')
  assert.equal(linkCell.text, '超链接格')

  const buffer = await wb.xlsx.writeBuffer()
  const wb2 = new ExcelJS.Workbook()
  await wb2.xlsx.load(buffer as unknown as ArrayBuffer)
  const data = await buildWorkbookDataFromExcelJS(wb2)

  // 导入侧：resource 条目按名重建
  const resources = (data.resources as Array<{ name: string; data: string }>) || []
  const byName = new Map(resources.map(r => [r.name, JSON.parse(r.data)]))

  const filter = byName.get('SHEET_FILTER_PLUGIN')
  assert.deepEqual(filter['sheet-1'].ref, { startRow: 0, startColumn: 0, endRow: 2, endColumn: 3 })

  // 导入侧：超链接还原为富文本 IDocumentData（body.customRanges 携带 URL）
  const sheets = data.sheets as Record<string, { cellData: Record<string, Record<string, Record<string, any>>> }>
  const linkBody = sheets['sheet-1'].cellData[0]?.[0]?.p?.body
  assert.equal(linkBody?.customRanges?.[0]?.properties?.url, 'https://example.com')

  const comments = byName.get('SHEET_UNIVER_THREAD_COMMENT_PLUGIN')
  assert.equal(comments['sheet-1'][0].ref, 'C1')
  assert.match(comments['sheet-1'][0].text.dataStream, /请核对这一列/)
})

test('往返：数据验证 list 规则 formula1 保留', async () => {
  const wb = await buildExcelJSFromSnapshot(buildFixtureSnapshot())
  const buffer = await wb.xlsx.writeBuffer()
  const wb2 = new ExcelJS.Workbook()
  await wb2.xlsx.load(buffer as unknown as ArrayBuffer)
  const data = await buildWorkbookDataFromExcelJS(wb2)

  const byName = new Map(((data.resources as Array<{ name: string; data: string }>) || []).map(r => [r.name, JSON.parse(r.data)]))
  const dv = byName.get('SHEET_DATA_VALIDATION_PLUGIN')
  const rule = dv['sheet-1'][0]
  assert.equal(rule.type, 'list')
  assert.equal(rule.formula1, '甲,乙,丙')
  assert.deepEqual(rule.ranges[0], { startRow: 0, startColumn: 4, endRow: 5, endColumn: 4 })
})

test('往返：条件格式 cellIs 规则 subType/operator/style 保真', async () => {
  const wb = await buildExcelJSFromSnapshot(buildFixtureSnapshot())
  const buffer = await wb.xlsx.writeBuffer()
  const wb2 = new ExcelJS.Workbook()
  await wb2.xlsx.load(buffer as unknown as ArrayBuffer)
  const data = await buildWorkbookDataFromExcelJS(wb2)

  const byName = new Map(((data.resources as Array<{ name: string; data: string }>) || []).map(r => [r.name, JSON.parse(r.data)]))
  const cf = byName.get('SHEET_CONDITIONAL_FORMATTING_PLUGIN')
  const rule = cf['sheet-1'][0].rule
  assert.equal(rule.type, 'highlightCell')
  assert.equal(rule.subType, 'number')
  assert.equal(rule.operator, 'greaterThan')
  assert.deepEqual(rule.value, 5)
  // 样式背景色 ARGB → #RRGGBB 回归
  assert.equal(String(rule.style?.bg?.rgb).toUpperCase(), '#FF0000')
})

test('往返：公式格与普通格值不因插件映射受损', async () => {
  const wb = await buildExcelJSFromSnapshot(buildFixtureSnapshot())
  const buffer = await wb.xlsx.writeBuffer()
  const wb2 = new ExcelJS.Workbook()
  await wb2.xlsx.load(buffer as unknown as ArrayBuffer)
  const data = await buildWorkbookDataFromExcelJS(wb2)

  const sheets = data.sheets as Record<string, { cellData: Record<string, Record<string, { v?: unknown; f?: unknown }>> }>
  const cellData = sheets['sheet-1'].cellData
  assert.equal(cellData[0]?.[1]?.v, 1)
  assert.equal(cellData[1]?.[0]?.f, '=B1*10')
})
