<script setup lang="ts">
/** 字体详细设置对话框（对标 WPS 字体对话框）：表单草稿与预览随组件，
 *  打开经 open(draft) 回填选区当前态，确定以 apply 交回宿主写 PM。 */
import { computed, ref } from 'vue'
import { FONT_FAMILIES, FONT_SIZES, TEXT_COLOR_PRESETS, HIGHLIGHT_COLOR_PRESETS } from '../../../utils/fontEcho'

export interface FontDialogDraft {
  family: string
  size: string
  bold: boolean
  italic: boolean
  underline: boolean
  strike: boolean
  sup: boolean
  sub: boolean
  color: string
  highlight: string
}

const visible = defineModel<boolean>({ default: false })
const emit = defineEmits<{
  (e: 'apply', draft: FontDialogDraft): void
  (e: 'clear'): void
}>()

const form = ref<FontDialogDraft>({ family: '', size: '', bold: false, italic: false, underline: false, strike: false, sup: false, sub: false, color: '', highlight: '' })

/** 宿主读好选区当前态后回填草稿并打开 */
function open(draft: FontDialogDraft) {
  form.value = { ...draft }
  visible.value = true
}
defineExpose({ open })

function apply() {
  visible.value = false
  emit('apply', { ...form.value })
}

/** 字体弹窗预览：草稿值映射为示例文字样式 */
const previewStyle = computed(() => {
  const f = form.value
  const decorations: string[] = []
  if (f.underline) decorations.push('underline')
  if (f.strike) decorations.push('line-through')
  return {
    fontFamily: f.family || undefined,
    fontSize: f.size || undefined,
    fontWeight: f.bold ? 700 : 400,
    fontStyle: f.italic ? 'italic' : 'normal',
    textDecoration: decorations.length ? decorations.join(' ') : 'none',
    verticalAlign: f.sup ? 'super' : f.sub ? 'sub' : 'baseline',
    color: f.color || undefined,
    background: f.highlight || undefined,
  }
})
</script>

<template>
  <el-dialog v-model="visible" title="字体" width="380px" append-to-body :close-on-click-modal="false">
    <div class="tb-detail-form">
      <div class="tb-detail-form__row">
        <span class="tb-detail-form__label">字体</span>
        <el-select v-model="form.family" size="small" filterable style="width: 252px">
          <el-option v-for="f in FONT_FAMILIES" :key="f.value" :label="f.name" :value="f.value" />
        </el-select>
      </div>
      <div class="tb-detail-form__row">
        <span class="tb-detail-form__label">字号</span>
        <el-select v-model="form.size" size="small" filterable allow-create default-first-option placeholder="如 15pt" style="width: 252px">
          <el-option v-for="s in FONT_SIZES" :key="s.value" :label="s.name" :value="s.value" />
        </el-select>
      </div>
      <div class="tb-detail-form__row">
        <span class="tb-detail-form__label">字形</span>
        <div class="tb-detail-form__checks">
          <el-checkbox v-model="form.bold">加粗</el-checkbox>
          <el-checkbox v-model="form.italic">斜体</el-checkbox>
          <el-checkbox v-model="form.underline">下划线</el-checkbox>
          <el-checkbox v-model="form.strike">删除线</el-checkbox>
          <el-checkbox v-model="form.sup">上标</el-checkbox>
          <el-checkbox v-model="form.sub">下标</el-checkbox>
        </div>
      </div>
      <div class="tb-detail-form__row">
        <span class="tb-detail-form__label">颜色</span>
        <div class="tb-detail-form__swatches">
          <button type="button" class="tb-detail-form__swatch tb-detail-form__swatch--auto" :class="{ 'is-on': !form.color }" title="自动" @click="form.color = ''">A</button>
          <button v-for="c in TEXT_COLOR_PRESETS" :key="c" type="button" class="tb-detail-form__swatch" :class="{ 'is-on': form.color === c }" :style="{ background: c }" :title="`字体颜色 ${c}`" @click="form.color = form.color === c ? '' : c"></button>
        </div>
      </div>
      <div class="tb-detail-form__row">
        <span class="tb-detail-form__label">背景</span>
        <div class="tb-detail-form__swatches">
          <button type="button" class="tb-detail-form__swatch tb-detail-form__swatch--auto" :class="{ 'is-on': !form.highlight }" title="无底色" @click="form.highlight = ''">无</button>
          <button v-for="c in HIGHLIGHT_COLOR_PRESETS" :key="c" type="button" class="tb-detail-form__swatch" :class="{ 'is-on': form.highlight === c }" :style="{ background: c }" :title="`背景色 ${c}`" @click="form.highlight = form.highlight === c ? '' : c"></button>
        </div>
      </div>
      <div class="tb-detail-form__preview" :style="previewStyle">
        <span>公文 AaBb 字体预览 0123456789</span>
      </div>
    </div>
    <template #footer>
      <div class="tb-detail-dialog__footer">
        <el-button size="small" @click="emit('clear')">清除格式</el-button>
        <span class="tb-detail-dialog__spacer"></span>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="apply">确定</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.tb-detail-form {
  color: var(--color-text-primary);
}
.tb-detail-form__row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
}

@supports not (gap: 1px) {
  .tb-detail-form__row > * + * {
    margin-left: 8px;
  }
}
.tb-detail-form__row:first-of-type {
  margin-top: 6px;
}
/* 字形勾选：3 列两行，避免 6 个 checkbox 挤满一行 */
.tb-detail-form__checks {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  grid-gap: 2px 8px;
  gap: 2px 8px;
}
/* 颜色/背景色小色块（与工具栏色板同源色值，弹窗内更紧凑） */
.tb-detail-form__swatches {
  display: flex;
  align-items: center;
  gap: 6px;
}

@supports not (gap: 1px) {
  /* 颜色/背景色小色块（与工具栏色板同源色值，弹窗内更紧凑） */
  .tb-detail-form__swatches > * + * {
    margin-left: 6px;
  }
}
.tb-detail-form__swatch {
  width: 20px;
  height: 20px;
  padding: 0;
  border: 1px solid rgba(24, 36, 51, 0.16);
  border-radius: 4px;
  cursor: pointer;
  box-sizing: border-box;
}
.tb-detail-form__swatch.is-on {
  outline: 2px solid var(--color-primary);
  outline-offset: 1px;
}
.tb-detail-form__swatch--auto {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--color-surface);
  color: var(--color-text-secondary);
  font-size: 11px;
  line-height: 1;
}
.tb-detail-form__label {
  flex: 0 0 56px;
  color: var(--color-text-secondary);
  font-size: 12px;
}
/* 弹窗预览区：草稿值实时渲染的示例文字（对标 WPS 对话框预览窗格） */
.tb-detail-form__preview {
  margin-top: 14px;
  padding: 10px 12px;
  min-height: 64px;
  background: var(--color-surface-subtle, #f7f9fb);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-md, 6px);
  color: var(--color-text-primary);
  font-size: 14px;
  overflow: hidden;
}
.tb-detail-dialog__footer {
  display: flex;
  align-items: center;
}
.tb-detail-dialog__spacer {
  flex: 1;
}
</style>
