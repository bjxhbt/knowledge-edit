<script setup lang="ts">
/** 常用符号插入面板（通用）：触发按钮由宿主经默认插槽传入（同 TableGridPicker
 *  的插槽约定），点选符号以 insert 事件交回宿主写入光标处。 */
import { createPopperZoomOptions } from '../../../utils/popperZoom'
import { COMMON_SYMBOLS } from '../../../utils/fontEcho'

// 根级 zoom（<1920 视口）下浮层定位双重缩放补偿
const popperZoomOptions = createPopperZoomOptions()

const emit = defineEmits<{
  (e: 'insert', symbol: string): void
}>()

function choose(symbol: string) {
  // 不收起面板：连续插入多个符号（与拆分前行为一致）
  emit('insert', symbol)
}
</script>

<template>
  <el-popover placement="bottom-start" trigger="click" :width="292" :popper-options="popperZoomOptions">
    <template #reference>
      <slot />
    </template>
    <div class="tb-symbol-palette">
      <div class="tb-color-popover__title">常用符号</div>
      <div class="tb-symbol-grid" role="group" aria-label="常用符号">
        <button v-for="sym in COMMON_SYMBOLS" :key="sym" type="button" class="tb-symbol-cell" :title="`插入 ${sym}`" @click="choose(sym)">{{ sym }}</button>
      </div>
      <p class="tb-symbol-hint">点击插入到光标处</p>
    </div>
  </el-popover>
</template>

<style scoped>
.tb-color-popover__title {
  margin-bottom: 10px;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 600;
}
.tb-symbol-palette {
  color: var(--color-text-primary);
}
.tb-symbol-grid {
  display: grid;
  grid-template-columns: repeat(8, 1fr);
  grid-gap: 4px;
  gap: 4px;
  margin-top: 8px;
}
.tb-symbol-cell {
  appearance: none;
  height: 32px;
  border: 1px solid var(--color-border-light);
  border-radius: 4px;
  background: var(--color-surface);
  font-size: 16px;
  font-family: '仿宋_GB2312', 'FangSong', serif;
  color: var(--color-text-primary);
  cursor: pointer;
}
.tb-symbol-cell:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
  background: var(--color-primary-bg, rgba(44, 115, 195, 0.06));
}
.tb-symbol-hint {
  margin: 8px 0 0;
  color: var(--color-text-muted);
  font-size: 12px;
}
</style>
