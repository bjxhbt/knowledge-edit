<script setup lang="ts">
/** 表格属性对话框（自包含）：表格清单多选（跨页续表算一个逻辑表）+
 *  列宽/行高集中设置。宿主只传 editor 与 v-model，打开时自动汇总文档
 *  表格并预选光标所在表；「平均分布各列」依赖宿主的分布命令，走 distribute 事件。 */
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type { Editor } from '@tiptap/vue-3'
import type { Node as ProseMirrorNode } from '@tiptap/pm/model'
import { Aim } from '@element-plus/icons-vue'
import { collectLogicalTables, findLogicalTableAt, type LogicalTableEntry } from '../../../extensions/table/tableInventory'
import { readTableColumnWidthsPx, writeChainColwidths } from '../../../extensions/table/tableGrid'
import { useTableCommands } from '@zhishu/editor/composables/useTableCommands'

// 编辑器内部 px（96dpi），面板按公文习惯用厘米：1cm = 37.795px
const PX_PER_CM = 37.795

const props = defineProps<{
  editor: Editor | null | undefined
  modelValue: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  /** 对话框内「平均分布各列」：分布命令依赖宿主的整链实现，交由宿主执行 */
  (e: 'distribute'): void
}>()

const visible = computed({
  get: () => props.modelValue,
  set: value => emit('update:modelValue', value),
})

// useTableCommands 需要一个 Ref：用只读视图包住 props.editor
const editorRef = computed(() => props.editor)
const { currentTableInfo } = useTableCommands(editorRef)

const inventory = ref<LogicalTableEntry[]>([])
const currentIndex = ref(0)
const selected = ref<number[]>([])
const columns = ref<Array<{ widthCm: number }>>([])
const rowHeightCm = ref(1)
const applyAllRows = ref(false)

/** 由文档分段构造 currentTableInfo 同形结构（读列宽用）。 */
function tableInfoOf(seg: { pos: number; node: ProseMirrorNode }): { pos: number; node: ProseMirrorNode; el: HTMLTableElement } | null {
  const e = props.editor
  if (!e) return null
  const dom = e.view.nodeDOM(seg.pos)
  const tableEl = dom instanceof HTMLTableElement ? dom : ((dom as HTMLElement | null)?.querySelector('table') ?? null)
  return tableEl ? { pos: seg.pos, node: seg.node, el: tableEl } : null
}

function widthsToCm(widths: number[]): Array<{ widthCm: number }> {
  return widths.map(px => ({ widthCm: Number((px / PX_PER_CM).toFixed(2)) }))
}

/** 打开时初始化：汇总文档全部逻辑表，默认勾选光标所在表；列宽读当前表
 *  （无光标表时读清单第一个表），行高读光标所在行。 */
function initOnOpen() {
  const e = props.editor
  if (!e) return
  inventory.value = collectLogicalTables(e.state.doc)
  const info = currentTableInfo()
  const current = info ? findLogicalTableAt(inventory.value, info.pos) : undefined
  currentIndex.value = current?.index ?? 0
  selected.value = current ? [current.index] : []
  const readEntry = current ?? inventory.value[0]
  const readInfo = readEntry ? tableInfoOf(readEntry.segments[0]) : null
  const widths = readInfo ? readTableColumnWidthsPx(readInfo) : null
  columns.value = widths ? widthsToCm(widths) : []
  const { from } = e.state.selection
  let rowHeightPx: number | null = null
  if (info) {
    info.node.forEach((row, rowOffset) => {
      if (rowHeightPx !== null) return
      const rowStart = info.pos + 1 + rowOffset
      if (from >= rowStart && from < rowStart + row.nodeSize) rowHeightPx = Number(row.attrs.rowHeight) || null
    })
    if (rowHeightPx === null) {
      // 光标行未设置过 rowHeight：从光标 DOM 位置反查所在 tr 实测高度
      let trEl: Element | null
      try {
        const domAt = e.view.domAtPos(from)
        const el = domAt.node instanceof Element ? domAt.node : domAt.node.parentElement
        trEl = el ? el.closest('tr') : null
      } catch {
        trEl = null
      }
      const measured = trEl instanceof HTMLTableRowElement ? trEl.getBoundingClientRect().height : 0
      rowHeightPx = measured > 0 ? Math.round(measured) : 40
    }
  }
  rowHeightCm.value = Number(((rowHeightPx ?? 40) / PX_PER_CM).toFixed(2))
  // 无当前表（光标不在任何表格）时只能整表应用，默认勾上
  applyAllRows.value = !current
}

watch(
  () => props.modelValue,
  value => {
    if (value) initOnOpen()
  },
)

/** 勾选/取消清单中的表格；勾成唯一选中项时把列宽数值刷新为该表当前值。 */
function toggleTableSelection(index: number, checked: boolean) {
  const set = new Set(selected.value)
  if (checked) set.add(index)
  else set.delete(index)
  selected.value = Array.from(set).sort((a, b) => a - b)
  if (selected.value.length === 1) {
    const entry = inventory.value.find(t => t.index === selected.value[0])
    const info = entry ? tableInfoOf(entry.segments[0]) : null
    const widths = info ? readTableColumnWidthsPx(info) : null
    if (widths) columns.value = widthsToCm(widths)
  }
}

function selectAllTables() {
  selected.value = inventory.value.map(t => t.index)
  if (selected.value.length === 1) toggleTableSelection(selected.value[0], true)
}

/** 清单「定位」：把光标放进该表首格并滚动到可见处，便于逐一核对。 */
function locateTable(index: number) {
  const e = props.editor
  const entry = inventory.value.find(t => t.index === index)
  if (!e || !entry) return
  e.chain()
    .focus()
    .setTextSelection(entry.headPos + 2)
    .scrollIntoView()
    .run()
}

function onDistributeColumns() {
  emit('distribute')
  // 宿主的分布命令把 colwidth 写进文档，DOM 同步后读回新值
  requestAnimationFrame(() => {
    const info = currentTableInfo()
    if (!info) return
    const widths = readTableColumnWidthsPx(info)
    if (widths) columns.value = widthsToCm(widths)
  })
}

/** 应用到勾选的表格：每个逻辑表各自跨页整链写列宽/行高；多选时行高必然整表应用，
 *  列宽只写列数与面板一致的表格（列数不同的表跳过列宽，避免错位）。 */
function applyTableProps() {
  const e = props.editor
  const picked = selected.value
  if (!e || !picked.length) {
    visible.value = false
    return
  }
  const entries = inventory.value.filter(t => picked.includes(t.index))
  const tr = e.state.tr
  const wantedPx = columns.value.map(col => Math.max(1, Math.round((col.widthCm || 0) * PX_PER_CM)))

  // ── 列宽：逐个逻辑表按逻辑列写整链（colspan 格内按槽位展开写入）。
  // 写全表所有行：prosemirror-tables fixTables 检测到跨行 colwidth 不一致会把
  // 合并格强行归一化回旧值，只写首行对含合并格的表永不生效 ──
  let appliedTables = 0
  for (const entry of entries) {
    if (wantedPx.length && wantedPx.length === entry.cols) {
      writeChainColwidths(tr, entry.segments, wantedPx)
    }
    // ── 行高 ──
    const rowHeightPx = Math.max(12, Math.round((rowHeightCm.value || 0) * PX_PER_CM))
    const { from } = e.state.selection
    const isCurrent = entry.index === currentIndex.value
    if (applyAllRows.value || entries.length > 1 || !isCurrent) {
      entry.segments.forEach(segment => {
        segment.node.forEach((row, rowOffset) => {
          if ((row.attrs.rowHeight ?? null) === rowHeightPx) return
          tr.setNodeMarkup(segment.pos + 1 + rowOffset, null, { ...row.attrs, rowHeight: rowHeightPx })
        })
      })
    } else if (isCurrent) {
      entry.segments.forEach(segment => {
        segment.node.forEach((row, rowOffset) => {
          const rowStart = segment.pos + 1 + rowOffset
          if (from < rowStart || from >= rowStart + row.nodeSize) return
          if ((row.attrs.rowHeight ?? null) === rowHeightPx) return
          tr.setNodeMarkup(rowStart, null, { ...row.attrs, rowHeight: rowHeightPx })
        })
      })
    }
    appliedTables += 1
  }

  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
  }
  if (appliedTables !== picked.length) ElMessage.warning('部分表格列数与面板不一致，仅应用了行高')
  visible.value = false
}
</script>

<template>
  <el-dialog v-model="visible" title="表格属性" width="540px" append-to-body :close-on-click-modal="false">
    <div class="tb-props-section">
      <div class="tb-props-section__head">
        <span class="tb-props-section__title">选择表格</span>
        <span class="tb-props-hint">文档共 {{ inventory.length }} 个表格，勾选要调整的对象（可多选）</span>
        <el-button size="small" :disabled="!inventory.length" @click="selectAllTables">全选</el-button>
      </div>
      <div class="tb-props-tables">
        <label v-for="t in inventory" :key="t.index" class="tb-props-table" :class="{ 'is-current': t.index === currentIndex }">
          <el-checkbox :model-value="selected.includes(t.index)" @change="(v: unknown) => toggleTableSelection(t.index, v === true)" />
          <span class="tb-props-table__label"
            >{{ t.label }}（{{ t.rows }} 行 × {{ t.cols }} 列<span v-if="t.pageCount > 1">，跨 {{ t.pageCount }} 页</span>，第 {{ t.startPage }} 页起）</span
          >
          <el-tag v-if="t.index === currentIndex" size="small" effect="plain">当前</el-tag>
          <button type="button" class="tb-props-table__locate" title="定位到该表格" @click.prevent="locateTable(t.index)">
            <el-icon><Aim /></el-icon>
          </button>
        </label>
        <div v-if="!inventory.length" class="tb-props-empty">文档中暂无表格，先插入表格再设置属性</div>
      </div>
    </div>
    <el-divider />
    <div class="tb-props-section">
      <div class="tb-props-section__head">
        <span class="tb-props-section__title">列宽（厘米）</span>
        <el-button size="small" :disabled="!columns.length" title="按内容区宽度平均分配各列" @click="onDistributeColumns">平均分布各列</el-button>
      </div>
      <div v-if="columns.length" class="tb-props-cols">
        <div v-for="(col, i) in columns" :key="i" class="tb-props-col">
          <span class="tb-props-col__label">第 {{ i + 1 }} 列</span>
          <el-input-number v-model="col.widthCm" :min="0.5" :max="30" :step="0.1" :precision="2" size="small" controls-position="right" />
        </div>
      </div>
      <div v-else class="tb-props-empty">文档中暂无表格，先插入表格再设置列宽</div>
      <div v-if="columns.length && selected.length > 1" class="tb-props-hint">多选时列宽仅应用到列数一致的表格</div>
    </div>
    <el-divider />
    <div class="tb-props-section">
      <div class="tb-props-section__title">行高（厘米）</div>
      <div class="tb-props-row-height">
        <el-input-number v-model="rowHeightCm" :min="0.3" :max="30" :step="0.1" :precision="2" size="small" controls-position="right" />
        <el-checkbox v-model="applyAllRows" style="margin-left: 16px">应用到整表所有行</el-checkbox>
      </div>
      <div class="tb-props-hint">{{ applyAllRows ? '行高为最小高度，内容超出时自动撑开' : '不勾选时仅修改光标所在行（需当前表格在勾选范围内）' }}</div>
    </div>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :disabled="!selected.length" @click="applyTableProps">应用到 {{ selected.length }} 个表格</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.tb-props-tables {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 168px;
  overflow-y: auto;
}

@supports not (gap: 1px) {
  .tb-props-tables > * + * {
    margin-top: 4px;
  }
}
.tb-props-table {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 8px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm, 4px);
  cursor: pointer;
}

@supports not (gap: 1px) {
  .tb-props-table > * + * {
    margin-left: 8px;
  }
}
.tb-props-table:hover {
  background: var(--color-bg);
}
.tb-props-table.is-current {
  background: var(--color-primary-light);
  border-color: var(--color-primary);
}
.tb-props-table__label {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tb-props-table__locate {
  appearance: none;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border: none;
  border-radius: var(--radius-sm, 4px);
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 13px;
  cursor: pointer;
}
.tb-props-table__locate:hover {
  color: var(--color-primary);
  background: var(--color-primary-bg, rgba(44, 115, 195, 0.1));
}
.tb-props-section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.tb-props-section__title {
  font-weight: 600;
  font-size: 13px;
}
.tb-props-cols {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  grid-gap: 8px 12px;
  gap: 8px 12px;
  max-height: 220px;
  overflow-y: auto;
}
.tb-props-col {
  display: flex;
  align-items: center;
  gap: 6px;
}

@supports not (gap: 1px) {
  .tb-props-col > * + * {
    margin-left: 6px;
  }
}
.tb-props-col__label {
  flex-shrink: 0;
  font-size: 12px;
  color: var(--color-text-muted);
}
.tb-props-col .el-input-number {
  flex: 1;
  min-width: 0;
}
.tb-props-empty {
  color: var(--color-text-muted);
  font-size: 12px;
}
.tb-props-hint {
  color: var(--color-text-muted);
  font-size: 12px;
}
.tb-props-row-height {
  display: flex;
  align-items: center;
}
</style>
