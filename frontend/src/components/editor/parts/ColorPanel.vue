<template>
  <div class="gov-color-panel">
    <div v-if="title" class="gov-color-panel__title">{{ title }}</div>
    <!-- 选色结果行（最上）：整行可点=使用当前色（无色用默认黑）；「自动」行内清除 -->
    <div class="gov-color-panel__result" role="button" tabindex="-1" :aria-label="modelValue ? `使用 ${modelValue}` : '使用默认黑色'" @click="onResultClick">
      <button v-if="clearable" type="button" class="gov-color-panel__text-btn" :disabled="disabled" @click.stop="select('')">{{ clearLabel }}</button>
      <span class="gov-color-panel__swatch gov-color-panel__current" :style="{ background: modelValue || '#000000' }"></span>
      <span class="gov-color-panel__result-text">{{ modelValue ? `使用 ${modelValue}` : '使用默认黑色' }}</span>
    </div>
    <div v-if="recentColors.length" class="gov-color-panel__section">
      <div class="gov-color-panel__label">最近使用</div>
      <div class="gov-color-panel__grid" role="group" :aria-label="`最近使用${title || '颜色'}`">
        <button v-for="c in recentColors" :key="'recent-' + c" type="button" class="gov-color-panel__swatch" :class="{ 'is-selected': modelValue?.toLowerCase() === c.toLowerCase() }" :style="{ background: c }" :disabled="disabled" :title="c" :aria-label="`${title || '颜色'} ${c}`" @click="select(c)" />
      </div>
    </div>
    <div class="gov-color-panel__section">
      <div class="gov-color-panel__label">主题颜色</div>
      <div class="gov-color-panel__grid" role="group" :aria-label="`主题${title || '颜色'}`">
        <button v-for="c in presets" :key="c" type="button" class="gov-color-panel__swatch" :class="{ 'is-selected': modelValue?.toLowerCase() === c.toLowerCase() }" :style="{ background: c }" :disabled="disabled" :title="c" :aria-label="`${title || '颜色'} ${c}`" @click="select(c)" />
      </div>
    </div>
    <div class="gov-color-panel__section">
      <div class="gov-color-panel__label">标准色</div>
      <div class="gov-color-panel__grid" role="group" aria-label="标准色">
        <button v-for="c in STANDARD_COLORS" :key="'std-' + c" type="button" class="gov-color-panel__swatch" :class="{ 'is-selected': modelValue?.toLowerCase() === c.toLowerCase() }" :style="{ background: c }" :disabled="disabled" :title="c" :aria-label="`标准色 ${c}`" @click="select(c)" />
      </div>
    </div>
    <div class="gov-color-panel__actions">
      <!-- 其他×颜色：带图标整行，点击弹系统选色器（WPS 同构底部项），置于取色器上方 -->
      <button type="button" class="gov-color-panel__action" :disabled="disabled" @click="openNativePicker">
        <el-icon><Palette /></el-icon><span>{{ moreLabel }}</span>
      </button>
      <button v-if="eyeDropperAvailable" type="button" class="gov-color-panel__action" :disabled="disabled" title="从屏幕取色" @click="pickWithEyeDropper">
        <el-icon><Pipette /></el-icon><span>取色器</span>
      </button>
      <!-- 原生选色器：视觉隐藏，点击「其他×颜色」整行触发，弹系统 HSV 选色窗 -->
      <input ref="nativePickerEl" type="color" class="gov-color-panel__native-input" :value="nativeValue" @change="onNativeChange" />
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 统一取色面板（五处颜色入口共用：文字色/背景色/表格底纹/表格框线/图片边框）。
 * 结构对齐 WPS：最近使用 + 主题颜色（各入口预设）+ 标准色 + 取色器 + 更多颜色。
 * 最近使用全入口共享（localStorage 持久化，选色即写入）。
 * 取色器依赖 EyeDropper API（仅安全上下文可用）：HTTP 部署下按钮自动隐藏，
 * 与剪贴板同一降级约束，无需额外开关。
 */
import { computed, ref } from 'vue'
import { Pipette, Palette } from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    modelValue?: string | null
    presets: string[]
    title?: string
    /** 是否提供「自动/无填充」清除项（emits select('')） */
    clearable?: boolean
    clearLabel?: string
    disabled?: boolean
    /** 底部整行「其他×颜色」按钮文案（弹系统选色器） */
    moreLabel?: string
  }>(),
  { modelValue: null, title: '', clearable: false, clearLabel: '自动', disabled: false, moreLabel: '其他颜色' },
)

const emit = defineEmits<{
  (e: 'update:modelValue', color: string): void
  (e: 'select', color: string): void
}>()

/** Word 标准色行 */
const STANDARD_COLORS = ['#c00000', '#ff0000', '#ffc000', '#ffff00', '#92d050', '#00b050', '#00b0f0', '#0070c0', '#002060', '#7030a0']

const RECENT_COLORS_KEY = 'gov-color-panel-recent'
const RECENT_COLORS_MAX = 8

/** 模块级共享：五处入口的「最近使用」同源联动 */
const recentColors = ref<string[]>(readRecentColors())

function readRecentColors(): string[] {
  try {
    const raw = localStorage.getItem(RECENT_COLORS_KEY)
    const arr = raw ? JSON.parse(raw) : []
    return Array.isArray(arr) ? arr.filter((c: unknown) => typeof c === 'string').slice(0, RECENT_COLORS_MAX) : []
  } catch {
    return []
  }
}

function pushRecentColor(color: string) {
  if (!color) return
  recentColors.value = [color, ...recentColors.value.filter(c => c.toLowerCase() !== color.toLowerCase())].slice(0, RECENT_COLORS_MAX)
  try {
    localStorage.setItem(RECENT_COLORS_KEY, JSON.stringify(recentColors.value))
  } catch {
    /* 存储不可用（隐私模式等）：仅本次会话内生效 */
  }
}

function select(color: string) {
  pushRecentColor(color)
  emit('update:modelValue', color)
  emit('select', color)
}

/** EyeDropper 仅安全上下文可用（HTTPS/localhost）；HTTP 部署自动隐藏按钮 */
const eyeDropperAvailable = typeof window !== 'undefined' && 'EyeDropper' in window

// ---- 其他×颜色：原生 HSV 选色器 ----
const nativePickerEl = ref<HTMLInputElement | null>(null)

/** input[type=color] 只接受 #rrggbb；当前值非法时给占位，选中前不触发 select */
const nativeValue = computed(() => (/^#[0-9a-fA-F]{6}$/.test(props.modelValue || '') ? (props.modelValue as string) : '#000000'))

function openNativePicker() {
  nativePickerEl.value?.click()
}

function onNativeChange(e: Event) {
  const v = (e.target as HTMLInputElement).value
  if (/^#[0-9a-fA-F]{6}$/.test(v)) select(v)
}

/** 选色结果行整行可点：使用当前色（无色用默认黑）；「自动」按钮 stopPropagation 走清除 */
function onResultClick() {
  if (props.disabled) return
  select(props.modelValue || '#000000')
}

async function pickWithEyeDropper() {
  try {
    const EyeDropperCtor = (window as unknown as { EyeDropper: new () => { open: () => Promise<{ sRGBHex: string }> } }).EyeDropper
    const result = await new EyeDropperCtor().open()
    select(result.sRGBHex)
  } catch {
    /* 用户取消取色 */
  }
}
</script>

<style scoped>
.gov-color-panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 2px;
}

@supports not (gap: 1px) {
  .gov-color-panel > * + * {
    margin-top: 8px;
  }
}
.gov-color-panel__title {
  font-size: var(--font-size-sm, 13px);
  font-weight: 600;
  color: var(--color-text-primary, #333);
}
.gov-color-panel__section {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

@supports not (gap: 1px) {
  .gov-color-panel__section > * + * {
    margin-top: 4px;
  }
}
.gov-color-panel__label {
  font-size: 11px;
  color: var(--color-text-secondary, #999);
}
.gov-color-panel__grid {
  display: grid;
  grid-template-columns: repeat(10, 18px);
  grid-gap: 4px;
  gap: 4px;
}
.gov-color-panel__swatch {
  width: 18px;
  height: 18px;
  padding: 0;
  border: 1px solid var(--color-border-light, #e0e0e0);
  border-radius: 3px;
  cursor: pointer;
}
.gov-color-panel__swatch:hover {
  outline: 2px solid var(--color-primary, #409eff);
  outline-offset: 1px;
}
.gov-color-panel__swatch.is-selected {
  outline: 2px solid var(--color-primary, #409eff);
  outline-offset: 1px;
}
.gov-color-panel__swatch:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
/* 选色结果行（最上）：整行可点=使用当前色/默认黑；自动按钮行内清除 */
.gov-color-panel__result {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 6px;
  margin: 0 -2px 2px;
  cursor: pointer;
  border-radius: 4px;
}

@supports not (gap: 1px) {
  /* 选色结果行（最上）：整行可点=使用当前色/默认黑；自动按钮行内清除 */
  .gov-color-panel__result > * + * {
    margin-left: 8px;
  }
}
.gov-color-panel__result:hover {
  background: var(--color-primary-light, #ecf5ff);
}
.gov-color-panel__result-text {
  font-size: 12px;
  color: var(--color-text-secondary, #666);
}
.gov-color-panel__current {
  width: 22px;
  height: 22px;
}
/* 底部动作区：其他×颜色 / 取色器，各占一整行、带图标 */
.gov-color-panel__actions {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 2px;
  border-top: 1px solid var(--color-border-light, #f0f0f0);
  padding-top: 6px;
}

@supports not (gap: 1px) {
  /* 底部动作区：其他×颜色 / 取色器，各占一整行、带图标 */
  .gov-color-panel__actions > * + * {
    margin-top: 2px;
  }
}
.gov-color-panel__action {
  display: flex;
  align-items: center;
  gap: 6px;
  border: none;
  background: none;
  padding: 4px 6px;
  font-size: 12px;
  color: var(--color-text-secondary, #666);
  cursor: pointer;
  border-radius: 4px;
  white-space: nowrap;
}

@supports not (gap: 1px) {
  .gov-color-panel__action > * + * {
    margin-left: 6px;
  }
}
.gov-color-panel__action:hover:not(:disabled) {
  color: var(--color-primary, #409eff);
  background: var(--color-primary-light, #ecf5ff);
}
.gov-color-panel__action:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
/* 原生选色器宿主：视觉隐藏但保持可编程点击 */
.gov-color-panel__native-input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
  border: 0;
  padding: 0;
}
.gov-color-panel__text-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: none;
  padding: 2px 4px;
  font-size: 12px;
  color: var(--color-text-secondary, #666);
  cursor: pointer;
  border-radius: 4px;
}

@supports not (gap: 1px) {
  .gov-color-panel__text-btn > * + * {
    margin-left: 4px;
  }
}
.gov-color-panel__text-btn:hover:not(:disabled) {
  color: var(--color-primary, #409eff);
  background: var(--color-primary-light, #ecf5ff);
}
.gov-color-panel__text-btn:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
</style>
