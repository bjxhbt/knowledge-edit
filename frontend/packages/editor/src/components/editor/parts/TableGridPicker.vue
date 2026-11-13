<script setup lang="ts">
/** 表格插入网格选择器（通用）：悬停预览 1-8 × 1-8 规格，点选确认并收起。
 *  触发按钮由宿主经默认插槽传入，规格经 pick 事件回传（插入行为留在宿主）；
 *  弹层底部可经 #footer 插槽追加宿主操作（如协同工具栏的表格操作下拉）。
 *  GovTiptapEditor（开始/插入页签）等处共用。 */
import { ref } from 'vue'

const emit = defineEmits<{ (e: 'pick', rows: number, cols: number): void }>()

const CELLS = Array.from({ length: 64 }, (_, index) => ({ key: index, row: Math.floor(index / 8) + 1, col: (index % 8) + 1 }))
const open = ref(false)
const hoverRows = ref(3)
const hoverCols = ref(3)

function setHover(row: number, col: number) {
  hoverRows.value = row
  hoverCols.value = col
}

function choose(row: number, col: number) {
  setHover(row, col)
  open.value = false
  emit('pick', row, col)
}

function close() {
  open.value = false
}
</script>

<template>
  <el-popover v-model:visible="open" placement="bottom-start" trigger="click" :width="236">
    <template #reference>
      <slot />
    </template>
    <div class="tb-table-picker">
      <div class="tb-table-picker__label">{{ hoverRows }} × {{ hoverCols }} 表格</div>
      <div class="tb-table-picker__grid" role="grid" aria-label="选择表格行列数">
        <button v-for="cell in CELLS" :key="cell.key" type="button" class="tb-table-picker__cell" :class="{ 'is-hovered': cell.row <= hoverRows && cell.col <= hoverCols }" :aria-label="`${cell.row} 行 ${cell.col} 列`" @mouseenter="setHover(cell.row, cell.col)" @focus="setHover(cell.row, cell.col)" @mousedown.prevent="choose(cell.row, cell.col)" />
      </div>
      <slot name="footer" :close="close" />
    </div>
  </el-popover>
</template>
