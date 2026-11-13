/**
 * 表格网格动态扩容（对标腾讯文档：滚到底继续滚自动加行、滚到最右继续滚自动加列）。
 *
 * 追加实现：`sheet.command.insert-row/insert-col` 在网格末尾插入——标准 Univer
 * 命令，产生同步 mutation（协同桥自动捕获上链、自动保存落库），各端一致增长。
 *
 * 触发判定：wheel 事件时采样渲染层滚动状态
 * （IRender.with(SheetScrollManagerService).getCurrentScrollState()），同方向
 * 连续 2 次采样起始行列未变（视图已钉在边缘滚不动）即判定触底/触右，追加一批。
 * 仅监听滚轮：停在边缘不动不会无限生长，「继续滚继续长」。
 */
import { onBeforeUnmount } from 'vue'
import { Direction } from '@univerjs/core'
import type { Univer } from '@univerjs/core'
import type { FUniver } from '@univerjs/core/facade'
import { IRenderManagerService } from '@univerjs/engine-render'
import { SheetScrollManagerService } from '@univerjs/sheets-ui'

export interface GridExpandOptions {
  /** Univer 根实例（取渲染层滚动状态用；严禁进 Vue 响应式） */
  getUniver: () => Univer | null
  /** Facade 实例（执行命令用） */
  getApi: () => FUniver | null
  /** 是否允许扩容（只读态关闭） */
  enabled: () => boolean
}

const ROWS_PER_SCROLL = 20
const COLS_PER_SCROLL = 5
const STICKY_THRESHOLD = 2 // 连续 2 次采样起始行列未变 = 钉在边缘
const THROTTLE_MS = 500

export function useGridExpand(options: GridExpandOptions) {
  const { getUniver, getApi, enabled } = options

  function currentScroll(): { row: number; col: number } | null {
    const univer = getUniver()
    const api = getApi()
    if (!univer || !api) return null
    try {
      const fw = api.getActiveWorkbook()
      if (!fw) return null
      const render = univer.__getInjector().get(IRenderManagerService).getRenderById(fw.getId())
      if (!render) return null
      const state = render.with(SheetScrollManagerService).getCurrentScrollState()
      return { row: state.sheetViewStartRow, col: state.sheetViewStartColumn }
    } catch {
      return null
    }
  }

  /** 在网格末尾追加 n 行 */
  async function expandRows(n: number): Promise<boolean> {
    const api = getApi()
    if (!api || !enabled() || n <= 0) return false
    const fw = api.getActiveWorkbook()
    const ws = fw?.getActiveSheet()
    if (!fw || !ws) return false
    const rowCount = ws.getMaxRows()
    const colCount = ws.getMaxColumns()
    return api.executeCommand('sheet.command.insert-row', {
      unitId: fw.getId(),
      subUnitId: ws.getSheetId(),
      range: { startRow: Math.max(0, rowCount - n), endRow: rowCount - 1, startColumn: 0, endColumn: colCount - 1 },
      direction: Direction.DOWN,
    })
  }

  /** 在网格最右追加 n 列 */
  async function expandCols(n: number): Promise<boolean> {
    const api = getApi()
    if (!api || !enabled() || n <= 0) return false
    const fw = api.getActiveWorkbook()
    const ws = fw?.getActiveSheet()
    if (!fw || !ws) return false
    const rowCount = ws.getMaxRows()
    const colCount = ws.getMaxColumns()
    return api.executeCommand('sheet.command.insert-col', {
      unitId: fw.getId(),
      subUnitId: ws.getSheetId(),
      range: { startRow: 0, endRow: rowCount - 1, startColumn: Math.max(0, colCount - n), endColumn: colCount - 1 },
      direction: Direction.RIGHT,
    })
  }

  let lastRowSample: number | null = null
  let stickyDown = 0
  let lastColSample: number | null = null
  let stickyRight = 0
  let lastExpandAt = 0
  let detach: (() => void) | null = null
  // 滚动停止 250ms 后强制整帧重绘：修掉 Univer 虚拟滚动在网格末尾的底部残帧（行号回卷错位）
  let repaintTimer: ReturnType<typeof setTimeout> | null = null

  function onWheel(event: WheelEvent) {
    if (!enabled()) return
    // Shift+滚轮的轴向归一化：部分浏览器/驱动仍派发 deltaY（仅带 shiftKey 修饰），
    // 需转成横向增量，否则滚到最右继续滚不会被识别为横向滚动
    let dx = event.deltaX
    let dy = event.deltaY
    if (!dx && event.shiftKey && dy) {
      dx = dy
      dy = 0
    }
    const s = currentScroll()
    if (!s) return
    const now = Date.now()
    const throttled = now - lastExpandAt < THROTTLE_MS
    if (dy > 0) {
      if (lastRowSample === s.row) stickyDown++
      else {
        stickyDown = 0
        lastRowSample = s.row
      }
      if (!throttled && stickyDown >= STICKY_THRESHOLD) {
        void expandRows(ROWS_PER_SCROLL)
        lastExpandAt = now
        stickyDown = 0
      }
    } else if (dy < 0) {
      stickyDown = 0
      lastRowSample = s.row
    }
    if (dx > 0) {
      if (lastColSample === s.col) stickyRight++
      else {
        stickyRight = 0
        lastColSample = s.col
      }
      if (!throttled && stickyRight >= STICKY_THRESHOLD) {
        void expandCols(COLS_PER_SCROLL)
        lastExpandAt = now
        stickyRight = 0
      }
    } else if (dx < 0) {
      stickyRight = 0
      lastColSample = s.col
    }
    scheduleRepaint()
  }

  /** 在宿主容器上挂滚轮监听（canvas 事件冒泡到容器） */
  function attachWheel(el: HTMLElement) {
    detach?.()
    el.addEventListener('wheel', onWheel, { passive: true })
    detach = () => el.removeEventListener('wheel', onWheel)
  }

  function scheduleRepaint() {
    if (repaintTimer) clearTimeout(repaintTimer)
    repaintTimer = setTimeout(() => {
      repaintTimer = null
      try {
        const univer = getUniver()
        const fw = getApi()?.getActiveWorkbook()
        if (!univer || !fw) return
        const render = univer.__getInjector().get(IRenderManagerService).getRenderById(fw.getId())
        render?.scene?.makeDirty?.(true)
      } catch {
        /* 渲染层未就绪时忽略 */
      }
    }, 250)
  }

  onBeforeUnmount(() => {
    detach?.()
    if (repaintTimer) clearTimeout(repaintTimer)
  })

  return { attachWheel }
}
