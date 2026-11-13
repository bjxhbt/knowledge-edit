<template>
  <div class="ctx-menu" :style="{ left: x + 'px', top: y + 'px' }" @mousedown.stop @mouseleave="openKey = ''">
    <template v-for="item in items" :key="item.key">
      <div v-if="item.separator" class="ctx-menu__sep"></div>
      <div v-else-if="item.children" class="ctx-menu__branch" @mouseenter="openKey = item.key">
        <button type="button" class="ctx-menu__item" :class="{ 'is-open': openKey === item.key }">
          <el-icon v-if="item.icon"><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
          <span class="ctx-menu__arrow">›</span>
        </button>
        <!-- 二级菜单：悬停展开；主菜单贴近屏幕右缘时自动向左翻 -->
        <div v-if="openKey === item.key" class="ctx-menu__sub" :class="{ 'ctx-menu__sub--flip': needFlip }">
          <button v-for="child in item.children" :key="child.key" type="button" class="ctx-menu__item" :class="{ 'is-danger': child.danger, 'is-disabled': child.disabled }" :disabled="child.disabled" @click="$emit('select', child)">
            <el-icon v-if="child.icon"><component :is="child.icon" /></el-icon>
            <span>{{ child.label }}</span>
          </button>
        </div>
      </div>
      <button v-else type="button" class="ctx-menu__item" :class="{ 'is-danger': item.danger, 'is-disabled': item.disabled }" :disabled="item.disabled" @mouseenter="openKey = ''" @click="$emit('select', item)">
        <el-icon v-if="item.icon"><component :is="item.icon" /></el-icon>
        <span>{{ item.label }}</span>
      </button>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, type Component } from 'vue'

export interface ContextMenuItem {
  key: string
  label: string
  icon?: Component
  danger?: boolean
  /** 分组分隔线（仅渲染线，不渲染可点项） */
  separator?: boolean
  /** 不可用态：渲染但置灰且不可点（如无选区时的剪切/复制） */
  disabled?: boolean
  /** 有 children 时点击在右侧展开二级菜单，自身不触发 select */
  children?: ContextMenuItem[]
  /** 选中该项要执行的动作（由使用方注入） */
  action?: () => void
}

const props = defineProps<{
  items: ContextMenuItem[]
  x: number
  y: number
}>()

defineEmits<{
  (e: 'select', item: ContextMenuItem): void
}>()

const openKey = ref('')

/** 主菜单 + 二级菜单是否超出屏幕右缘：超出则二级菜单向左翻 */
const needFlip = computed(() => props.x + 190 + 170 > window.innerWidth)
</script>

<style scoped>
.ctx-menu {
  position: fixed;
  min-width: 170px;
  padding: 4px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  z-index: 8600;
}
.ctx-menu__item {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 32px;
  padding: 0 10px;
  color: var(--color-text-primary);
  background: transparent;
  border: 0;
  border-radius: var(--radius-sm);
  cursor: pointer;
  text-align: left;
}
.ctx-menu__item .el-icon {
  font-size: 16px;
  flex-shrink: 0;
  /* ES2015 目标禁用 gap，图标与文字间距用 margin 实现 */
  margin-right: 6px;
}
.ctx-menu__item:hover,
.ctx-menu__item.is-open {
  color: var(--color-primary);
  background: var(--color-primary-lighter);
}
.ctx-menu__item.is-danger {
  color: var(--color-danger, #b42828);
}
.ctx-menu__item.is-disabled,
.ctx-menu__item:disabled {
  color: var(--color-text-placeholder);
  cursor: not-allowed;
  background: transparent;
}
.ctx-menu__sep {
  height: 1px;
  margin: 4px 8px;
  background: var(--color-border-light);
}
.ctx-menu__arrow {
  margin-left: auto;
  font-size: 14px;
  line-height: 1;
  color: var(--color-text-placeholder);
}
.ctx-menu__branch {
  position: relative;
}
.ctx-menu__sub {
  position: absolute;
  top: -5px;
  left: calc(100% + 2px);
  min-width: 150px;
  padding: 4px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  /* 长标签（如「根据窗口自动调整表格」）保持单行，不按容器宽折行 */
  white-space: nowrap;
}
.ctx-menu__sub--flip {
  left: auto;
  right: calc(100% + 2px);
}
</style>
