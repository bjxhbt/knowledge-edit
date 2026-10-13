<template>
  <div class="side-rail" :class="{ 'side-rail--open': !!active }">
    <!-- 面板容器：激活时滑出；头部统一（标题 + 关闭），内容由作用域插槽按激活键渲染 -->
    <div v-if="active" class="side-rail__panel" role="complementary" :aria-label="`${activePanel?.title || ''}面板`">
      <header class="side-rail__header">
        <el-icon v-if="activePanel?.icon" class="side-rail__header-icon"><component :is="activePanel.icon" /></el-icon>
        <span class="side-rail__title">{{ activePanel?.title || '' }}</span>
        <button type="button" class="side-rail__close" title="收起面板" aria-label="收起面板" @click="close">
          <el-icon><Close /></el-icon>
        </button>
      </header>
      <div class="side-rail__body">
        <slot :active="active" />
      </div>
    </div>
    <!-- 图标列：WPS 式右侧竖排，点击切换/再点收起，激活高亮 -->
    <nav class="side-rail__icons" aria-label="右侧工具面板">
      <button v-for="panel in panels" :key="panel.key" type="button" class="side-rail__icon" :class="{ 'is-active': active === panel.key, 'side-rail__icon--ai': panel.featured }" :disabled="panel.disabled" :title="panel.disabled ? panel.disabledHint || panel.title : `${panel.title}（点击${active === panel.key ? '收起' : '打开'}）`" :aria-pressed="active === panel.key" @click="toggle(panel.key)">
        <el-icon v-if="panel.icon"><component :is="panel.icon" /></el-icon>
        <span v-else class="side-rail__icon-glyph">{{ panel.glyph }}</span>
      </button>
    </nav>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Close } from '@element-plus/icons-vue'
import type { Component } from 'vue'

export interface SideRailPanel {
  key: string
  /** 图标列短标签 */
  label: string
  /** 面板标题（头部展示） */
  title: string
  icon?: Component
  /** 无图标时的文字字形（如 Ω） */
  glyph?: string
  disabled?: boolean
  disabledHint?: string
  /** 特色入口（如 AI 助手）：立体球造型，区别于普通线性图标功能键 */
  featured?: boolean
}

const props = withDefaults(
  defineProps<{
    /** 面板注册表（顺序即图标列顺序） */
    panels: SideRailPanel[]
    /** 当前激活面板 key；null = 全部收起 */
    modelValue: string | null
  }>(),
  {},
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | null): void
}>()

const active = computed(() => props.modelValue)
const activePanel = computed(() => props.panels.find(panel => panel.key === props.modelValue) || null)

function toggle(key: string) {
  emit('update:modelValue', props.modelValue === key ? null : key)
}

function close() {
  emit('update:modelValue', null)
}
</script>

<style scoped>
/* 右侧栏：工作区最右的常规布局列（细图标列 + 展开面板） */
.side-rail {
  display: flex;
  flex-direction: row;
  align-items: stretch;
  flex: 0 0 auto;
  height: 100%;
  min-height: 0;
}
.side-rail__panel {
  display: flex;
  flex-direction: column;
  width: var(--side-rail-panel-width, 340px);
  min-width: var(--side-rail-panel-width, 340px);
  height: 100%;
  background: var(--color-surface);
  border-left: 1px solid var(--color-border);
  box-shadow: var(--shadow-sm, -2px 0 8px rgba(16, 24, 40, 0.06));
  box-sizing: border-box;
  animation: side-rail-slide 0.18s ease-out;
}
@keyframes side-rail-slide {
  from {
    transform: translateX(12px);
    opacity: 0.4;
  }
  to {
    transform: translateX(0);
    opacity: 1;
  }
}
@media (prefers-reduced-motion: reduce) {
  .side-rail__panel {
    animation: none;
  }
}
.side-rail__header {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  border-bottom: 1px solid var(--color-border-light);
  background: linear-gradient(180deg, var(--color-surface-subtle), var(--color-surface));
  flex: 0 0 auto;
}

@supports not (gap: 1px) {
  .side-rail__header > * + * {
    margin-left: 8px;
  }
}
.side-rail__header-icon {
  font-size: 16px;
  color: var(--color-primary);
}
.side-rail__title {
  flex: 1 1 auto;
  color: var(--color-text-primary);
  font-size: var(--font-size-lg, 15px);
  font-weight: 600;
  letter-spacing: 0.02em;
}
.side-rail__close {
  appearance: none;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border: none;
  border-radius: var(--radius-sm, 4px);
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 14px;
  cursor: pointer;
  transition:
    color 0.15s,
    background 0.15s;
}
.side-rail__close:hover {
  color: var(--color-primary);
  background: var(--color-primary-bg, rgba(44, 115, 195, 0.08));
}
.side-rail__body {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
}
/* 图标列：竖排贴右 */
.side-rail__icons {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 8px 3px;
  background: var(--color-surface-subtle);
  border-left: 1px solid var(--color-border-light);
}

@supports not (gap: 1px) {
  /* 图标列：竖排贴右 */
  .side-rail__icons > * + * {
    margin-top: 4px;
  }
}
.side-rail__icon {
  appearance: none;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--radius-md, 6px);
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 11px;
  line-height: 1.2;
  cursor: pointer;
  transition:
    color 0.15s,
    background-color 0.15s,
    border-color 0.15s,
    box-shadow 0.15s;
}
.side-rail__icon:hover:not(:disabled) {
  color: var(--color-primary);
  background: var(--color-surface);
  border-color: var(--color-border-light);
}
.side-rail__icon:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 1px;
}
.side-rail__icon.is-active {
  color: var(--color-primary);
  background: var(--color-primary-bg, rgba(44, 115, 195, 0.1));
  border-color: var(--color-primary-border, rgba(44, 115, 195, 0.35));
}
.side-rail__icon:disabled {
  color: var(--color-text-placeholder);
  cursor: not-allowed;
}
.side-rail__icon .el-icon {
  font-size: 20px;
}
.side-rail__icon-glyph {
  font-size: 18px;
  line-height: 22px;
  font-family: Georgia, 'Times New Roman', serif;
}
/* AI 特色入口：品牌主色立体球，白色机器人印面，区别于线性图标的功能键。
   球体三层光影：左上高光、底部内阴影、品牌色投影；克制不发光 */
.side-rail__icon--ai {
  width: 36px;
  height: 36px;
  margin-bottom: 4px;
  border: none;
  border-radius: 50%;
  color: #fff;
  background: radial-gradient(circle at 30% 26%, rgba(255, 255, 255, 0.72), rgba(255, 255, 255, 0) 46%), linear-gradient(150deg, #63a1e8 0%, var(--color-primary) 55%, var(--color-primary-dark, #1e5a9e) 100%);
  box-shadow:
    inset 0 1px 1px rgba(255, 255, 255, 0.5),
    inset 0 -2px 3px rgba(12, 44, 84, 0.28),
    0 2px 6px rgba(30, 90, 158, 0.35);
}
.side-rail__icon--ai .el-icon {
  color: #fff;
}
.side-rail__icon--ai:hover:not(:disabled) {
  color: #fff;
  background: radial-gradient(circle at 30% 26%, rgba(255, 255, 255, 0.78), rgba(255, 255, 255, 0) 46%), linear-gradient(150deg, #6fabef 0%, #3079cb 55%, #205f9f 100%);
  box-shadow:
    inset 0 1px 1px rgba(255, 255, 255, 0.55),
    inset 0 -2px 3px rgba(12, 44, 84, 0.3),
    0 3px 8px rgba(30, 90, 158, 0.42);
}
.side-rail__icon--ai.is-active {
  color: #fff;
  background: radial-gradient(circle at 30% 26%, rgba(255, 255, 255, 0.72), rgba(255, 255, 255, 0) 46%), linear-gradient(150deg, #63a1e8 0%, var(--color-primary) 55%, var(--color-primary-dark, #1e5a9e) 100%);
  box-shadow:
    inset 0 1px 1px rgba(255, 255, 255, 0.5),
    inset 0 -2px 3px rgba(12, 44, 84, 0.28),
    0 2px 6px rgba(30, 90, 158, 0.35),
    0 0 0 2px var(--color-surface),
    0 0 0 3.5px var(--color-primary-border, rgba(44, 115, 195, 0.35));
}
.side-rail__icon--ai:disabled {
  color: rgba(255, 255, 255, 0.72);
  background: linear-gradient(150deg, #c6d2e0 0%, #a9b9cc 100%);
  box-shadow: none;
}
.side-rail__icon-glyph {
  font-size: 18px;
  line-height: 22px;
  font-family: Georgia, 'Times New Roman', serif;
}
</style>
