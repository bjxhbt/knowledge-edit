<script setup lang="ts">
/** 段落详细设置对话框（对标 WPS 段落对话框）：缩进/间距单位换算、两列分组、
 *  三段预览随组件；open(input) 回填当前段状态，确定以 apply 交回语义化
 *  attr 补丁（宿主只负责写到 PM）。 */
import { computed, ref, watch, type CSSProperties } from 'vue'
import { normalizeLineHeightForSelect } from '../../../utils/fontEcho'

export type LenUnit = 'char' | 'pt' | 'cm'

export interface ParaDialogInput {
  /** 段落节点现有属性（spaceBefore/spaceAfter/indentLeft/indentRight/firstLineIndent/lineHeight） */
  attrs: Record<string, unknown> | undefined
  /** 计算样式回退值（无显式属性时的「生效中」视觉状态） */
  computed: { indentChar: number; beforeChar: number; afterChar: number; leftChar: number; rightChar: number; lineHeight: string; fontPx: number }
  selAlign: string
  /** 大纲级别（body/h1~h5）：宿主按选区实际块推导，回显大纲下拉 */
  selOutline: string
  activeLineHeight: string
}

export interface ParaDialogPatch {
  align: 'left' | 'center' | 'right' | 'justify' | 'distribute'
  /** 大纲级别：正文=段落，h1~h5=标题（宿主据此 setParagraph/setHeading） */
  outlineLevel: 'body' | 'h1' | 'h2' | 'h3' | 'h4' | 'h5'
  lineHeight: string
  attrs: {
    spaceBefore: string | null
    spaceAfter: string | null
    indentLeft: string | null
    indentRight: string | null
    firstLineIndent: string | null
  }
}

const visible = defineModel<boolean>({ default: false })
const emit = defineEmits<{
  (e: 'apply', patch: ParaDialogPatch): void
}>()

// 段落长度单位（中文 label，对标 WPS）：字符按当前字号（em）计
const SPACING_UNITS: Array<{ value: LenUnit; label: string }> = [
  { value: 'char', label: '字符' },
  { value: 'pt', label: '磅' },
  { value: 'cm', label: '厘米' },
]
const INDENT_UNITS: Array<{ value: LenUnit; label: string }> = [
  { value: 'char', label: '字符' },
  { value: 'cm', label: '厘米' },
]
const CM_TO_PT = 28.3465
// 「字符」单位按当前段落实际字号（1em = fontPx CSS px = fontPx×0.75 pt），
// 不再用 16pt 硬编码——正文字号非 16pt 时字符↔磅换算才会与文档一致
const fontPx = ref(16)
const charToPt = (v: number) => v * fontPx.value * 0.75
/** 数值+单位 → CSS 长度（字符=em 随字号缩放）。0 也显式写入：
 *  段落默认缩进来自 CSS（2em），attr 置 null 会回落默认，
 *  用户把值改成 0 意图是「取消缩进」而非「恢复默认」。 */
function lenToCss(unit: LenUnit, value: number): string | null {
  if (!Number.isFinite(value)) return null
  if (unit === 'char') return `${value}em`
  if (unit === 'cm') return `${(value * CM_TO_PT).toFixed(2)}pt`
  return `${value}pt`
}
/** CSS 长度 → 数值+单位（em 归为字符；cm 保留厘米便于回显） */
function lenFromCss(raw: unknown): { value: number; unit: LenUnit } | null {
  const m = /^([\d.]+)(em|pt|cm)$/.exec(String(raw ?? ''))
  if (!m) return null
  const v = parseFloat(m[1])
  if (!Number.isFinite(v)) return null
  if (m[2] === 'em') return { value: v, unit: 'char' }
  if (m[2] === 'cm') return { value: v, unit: 'cm' }
  return { value: v, unit: 'pt' }
}
/** 单位切换时换算数值（经 pt 中转），保持物理长度不变 */
function convertLen(value: number, from: LenUnit, to: LenUnit): number {
  const toPt = (u: LenUnit, v: number) => (u === 'char' ? charToPt(v) : u === 'cm' ? v * CM_TO_PT : v)
  const pt = toPt(from, value)
  if (to === 'char') return Math.round((pt / charToPt(1)) * 10) / 10
  if (to === 'cm') return Math.round((pt / CM_TO_PT) * 100) / 100
  return Math.round(pt * 10) / 10
}

type DialogLhKind = 'single' | 'custom' | 'exact'
function lhComposeDialog(kind: DialogLhKind, val: number): string {
  if (kind === 'single') return '1'
  if (kind === 'exact') return `${Math.round(val * 100) / 100}pt`
  return String(Math.round(val * 100) / 100)
}

// 段落弹窗草稿（除行距外默认单位=字符）
const form = ref({
  align: 'left' as 'left' | 'center' | 'right' | 'justify' | 'distribute',
  outline: 'body' as 'body' | 'h1' | 'h2' | 'h3' | 'h4' | 'h5',
  special: 'none' as 'none' | 'first' | 'hanging',
  lhKind: 'single' as 'single' | 'custom' | 'exact',
  lhVal: 1,
  lineHeight: '',
  spaceBefore: 0,
  spaceBeforeUnit: 'char' as LenUnit,
  spaceAfter: 0,
  spaceAfterUnit: 'char' as LenUnit,
  indentLeft: 0,
  indentLeftUnit: 'char' as LenUnit,
  indentRight: 0,
  indentRightUnit: 'char' as LenUnit,
  indent: 0,
  indentUnit: 'char' as LenUnit,
})

/** 设置值变化：倍数模式下随值自动在 单倍行距(=1) 与 多倍行距(>1) 间转换 */
function onLhValInput(v: number | undefined) {
  const val = v ?? 1
  form.value.lhVal = val
  if (form.value.lhKind === 'exact') return
  if (val === 1) form.value.lhKind = 'single'
  else form.value.lhKind = 'custom'
}
function onLhKindChange(kind: string) {
  if (kind === 'single') {
    form.value.lhKind = 'single'
    if (form.value.lhVal > 2) form.value.lhVal = 1
    return
  }
  if (kind === '1.5') {
    form.value.lhKind = 'custom'
    form.value.lhVal = 1.5
    return
  }
  if (kind === '2') {
    form.value.lhKind = 'custom'
    form.value.lhVal = 2
    return
  }
  if (kind === 'exact') {
    // 固定值：把当前倍率按当前字号折算成磅（1 倍 = 字号 pt）
    const fontPt = (fontPx.value || 16) * 0.75
    form.value.lhKind = 'exact'
    form.value.lhVal = Math.round((form.value.lhVal || 1) * fontPt * 100) / 100
    return
  }
  form.value.lhKind = 'custom'
}
function open(input: ParaDialogInput) {
  const { attrs, computed } = input
  fontPx.value = computed.fontPx || 16
  // 磅值优先折算为字符（与面板/工具栏同一口径：1 字符 = 当前字号 1em）
  const preferChar = (r: { value: number; unit: LenUnit } | null) => (r && r.unit === 'pt' ? { value: Math.round((r.value / charToPt(1)) * 10) / 10, unit: 'char' as LenUnit } : r)
  const before = preferChar(lenFromCss(attrs?.spaceBefore))
  const after = preferChar(lenFromCss(attrs?.spaceAfter))
  const indent = preferChar(lenFromCss(attrs?.firstLineIndent))
  const indentLeft = preferChar(lenFromCss(attrs?.indentLeft))
  const indentRight = preferChar(lenFromCss(attrs?.indentRight))
  // 行距拆解（默认 1 倍）：段属性原始值优先——1/1.5/2 命中预设档，其他无单位
  // 倍数（如 1.98）归「多倍行距」，pt 归「固定值」；段属性缺失再退计算样式/宿主回显
  const lhRaw = String(attrs?.lineHeight || '').trim()
  let lhKind: 'single' | 'custom' | 'exact' = 'single'
  let lhVal = 1
  if (lhRaw === '1.5') {
    lhKind = 'custom'
    lhVal = 1.5
  } else if (lhRaw === '2') {
    lhKind = 'custom'
    lhVal = 2
  } else if (/^[\d.]+pt$/.test(lhRaw)) {
    lhKind = 'exact'
    lhVal = Math.round((parseFloat(lhRaw) || 0) * 10) / 10
  } else if (/^\d+(\.\d+)?$/.test(lhRaw) && parseFloat(lhRaw) !== 1) {
    lhKind = 'custom'
    lhVal = parseFloat(lhRaw)
  } else if (!lhRaw) {
    const fb = computed.lineHeight || input.activeLineHeight
    if (fb === '1.5') {
      lhKind = 'custom'
      lhVal = 1.5
    } else if (/^[\d.]+pt$/.test(fb)) {
      lhKind = 'exact'
      lhVal = Math.round((parseFloat(fb) || 0) * 10) / 10
    } else if (/^\d+(\.\d+)?$/.test(fb)) {
      lhKind = 'custom'
      lhVal = parseFloat(fb)
    }
  }
  form.value = {
    align: (input.selAlign || 'left') as typeof form.value.align,
    // 方向/特殊格式两个字段不在本次回填范围：保持当前值（special 在下方按缩进推导覆盖）

    outline: (input.selOutline || 'body') as typeof form.value.outline,
    special: form.value.special,
    lhKind,
    lhVal,
    lineHeight: lhComposeDialog(lhKind, lhVal),
    spaceBefore: before ? before.value : computed.beforeChar,
    spaceBeforeUnit: before ? before.unit : 'char',
    spaceAfter: after ? after.value : computed.afterChar,
    spaceAfterUnit: after ? after.unit : 'char',
    indentLeft: indentLeft ? indentLeft.value : computed.leftChar,
    indentLeftUnit: indentLeft ? indentLeft.unit : 'char',
    indentRight: indentRight ? indentRight.value : computed.rightChar,
    indentRightUnit: indentRight ? indentRight.unit : 'char',
    indent: indent ? indent.value : computed.indentChar,
    indentUnit: indent ? indent.unit : 'char',
  }
  // 特殊格式：按首行缩进属性推导（负值=悬挂缩进；无属性时按生效缩进字符数）
  const fl = preferChar(lenFromCss(attrs?.firstLineIndent))
  if (fl && fl.value !== 0) {
    form.value.special = fl.value < 0 ? 'hanging' : 'first'
    form.value.indent = Math.abs(fl.value)
    form.value.indentUnit = fl.unit
  } else if ((computed.indentChar || 0) > 0) {
    form.value.special = 'first'
    form.value.indent = computed.indentChar
    form.value.indentUnit = 'char'
  } else {
    form.value.special = 'none'
    form.value.indent = 0
    form.value.indentUnit = 'char'
  }
  visible.value = true
}
defineExpose({ open })

function apply() {
  const f = form.value
  visible.value = false
  const flValue = f.special === 'hanging' ? -Math.abs(f.indent) : f.indent
  emit('apply', {
    align: f.align,
    outlineLevel: f.outline,
    lineHeight: lhComposeDialog(f.lhKind, f.lhVal),
    attrs: {
      spaceBefore: lenToCss(f.spaceBeforeUnit, f.spaceBefore),
      spaceAfter: lenToCss(f.spaceAfterUnit, f.spaceAfter),
      indentLeft: lenToCss(f.indentLeftUnit, f.indentLeft),
      indentRight: lenToCss(f.indentRightUnit, f.indentRight),
      firstLineIndent: f.special === 'none' ? '0em' : lenToCss(f.indentUnit, flValue),
    },
  })
}

// 单位切换时换算数值（经 pt 中转，字符按 1em=16pt 近似），保持物理长度不变
watch(
  () => [form.value.spaceBeforeUnit, form.value.spaceAfterUnit, form.value.indentLeftUnit, form.value.indentRightUnit, form.value.indentUnit] as const,
  ([before, after, left, right, indent], [prevBefore, prevAfter, prevLeft, prevRight, prevIndent]) => {
    if (before !== prevBefore) form.value.spaceBefore = convertLen(form.value.spaceBefore, prevBefore, before)
    if (after !== prevAfter) form.value.spaceAfter = convertLen(form.value.spaceAfter, prevAfter, after)
    if (left !== prevLeft) form.value.indentLeft = convertLen(form.value.indentLeft, prevLeft, left)
    if (right !== prevRight) form.value.indentRight = convertLen(form.value.indentRight, prevRight, right)
    if (indent !== prevIndent) form.value.indent = convertLen(form.value.indent, prevIndent, indent)
  },
)

/** 段落弹窗预览：草稿值实时映射为一段示例文字的内联样式（字符按当前字号） */
const previewStyle = computed(() => {
  const f = form.value
  const charPt = charToPt(1)
  const mul = (v: number, unit: LenUnit) => v * (unit === 'char' ? charPt : unit === 'cm' ? CM_TO_PT : 1)
  const style: CSSProperties = {
    textAlign: f.align === 'distribute' ? 'justify' : f.align,
    marginTop: `${mul(f.spaceBefore, f.spaceBeforeUnit)}pt`,
    marginBottom: `${mul(f.spaceAfter, f.spaceAfterUnit)}pt`,
    marginLeft: `${mul(f.indentLeft, f.indentLeftUnit)}pt`,
    marginRight: `${mul(f.indentRight, f.indentRightUnit)}pt`,
    textIndent: `${mul(f.indent, f.indentUnit)}pt`,
    lineHeight: f.lineHeight || undefined,
  }
  if (f.align === 'distribute') (style as Record<string, string>)['text-align-last'] = 'justify'
  return style
})
</script>

<template>
  <el-dialog v-model="visible" title="段落" width="600px" append-to-body :close-on-click-modal="false">
    <div class="tb-detail-form">
      <div class="tb-detail-form__row">
        <span class="tb-detail-form__label">大纲级别</span>
        <el-select v-model="form.outline" size="small" style="width: 130px">
          <el-option label="正文文本" value="body" />
          <el-option label="一级标题" value="h1" />
          <el-option label="二级标题" value="h2" />
          <el-option label="三级标题" value="h3" />
          <el-option label="四级标题" value="h4" />
        </el-select>
      </div>
      <div class="tb-detail-form__row">
        <span class="tb-detail-form__label">对齐</span>
        <el-radio-group v-model="form.align" size="small">
          <el-radio-button value="left">左</el-radio-button>
          <el-radio-button value="center">中</el-radio-button>
          <el-radio-button value="right">右</el-radio-button>
          <el-radio-button value="justify">两端</el-radio-button>
          <el-radio-button value="distribute">分散</el-radio-button>
        </el-radio-group>
      </div>
      <!-- 两列分组（对标 WPS：左列缩进 / 右列间距），消除行尾大片空白 -->
      <div class="tb-detail-form__cols">
        <fieldset class="tb-detail-form__group">
          <legend>缩进</legend>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">左侧</span>
            <el-input-number v-model="form.indentLeft" :min="-16" :max="16" :step="0.5" size="small" controls-position="right" class="tb-detail-form__num" />
            <el-select v-model="form.indentLeftUnit" size="small" class="tb-detail-form__unit-select">
              <el-option v-for="u in INDENT_UNITS" :key="u.value" :label="u.label" :value="u.value" />
            </el-select>
          </div>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">右侧</span>
            <el-input-number v-model="form.indentRight" :min="-16" :max="16" :step="0.5" size="small" controls-position="right" class="tb-detail-form__num" />
            <el-select v-model="form.indentRightUnit" size="small" class="tb-detail-form__unit-select">
              <el-option v-for="u in INDENT_UNITS" :key="u.value" :label="u.label" :value="u.value" />
            </el-select>
          </div>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">特殊格式</span>
            <el-select v-model="form.special" size="small" class="tb-detail-form__unit-select" style="width: 110px">
              <el-option label="(无)" value="none" />
              <el-option label="首行缩进" value="first" />
              <el-option label="悬挂缩进" value="hanging" />
            </el-select>
          </div>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">度量值</span>
            <el-input-number v-model="form.indent" :min="-16" :max="16" :step="0.5" size="small" controls-position="right" class="tb-detail-form__num" :disabled="form.special === 'none'" />
            <el-select v-model="form.indentUnit" size="small" class="tb-detail-form__unit-select">
              <el-option v-for="u in INDENT_UNITS" :key="u.value" :label="u.label" :value="u.value" />
            </el-select>
          </div>
        </fieldset>
        <fieldset class="tb-detail-form__group">
          <legend>间距</legend>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">段前</span>
            <el-input-number v-model="form.spaceBefore" :min="0" :max="96" :step="0.5" size="small" controls-position="right" class="tb-detail-form__num" />
            <el-select v-model="form.spaceBeforeUnit" size="small" class="tb-detail-form__unit-select">
              <el-option v-for="u in SPACING_UNITS" :key="u.value" :label="u.label" :value="u.value" />
            </el-select>
          </div>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">段后</span>
            <el-input-number v-model="form.spaceAfter" :min="0" :max="96" :step="0.5" size="small" controls-position="right" class="tb-detail-form__num" />
            <el-select v-model="form.spaceAfterUnit" size="small" class="tb-detail-form__unit-select">
              <el-option v-for="u in SPACING_UNITS" :key="u.value" :label="u.label" :value="u.value" />
            </el-select>
          </div>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">行距类型</span>
            <el-select v-model="form.lhKind" size="small" class="tb-detail-form__lh" @change="onLhKindChange">
              <el-option label="单倍行距" value="single" />
              <el-option label="1.5 倍行距" value="1.5" />
              <el-option label="2 倍行距" value="2" />
              <el-option label="多倍行距" value="custom" />
              <el-option label="固定值" value="exact" />
            </el-select>
          </div>
          <div class="tb-detail-form__field">
            <span class="tb-detail-form__label">设置值</span>
            <el-input-number v-model="form.lhVal" :min="0" :step="form.lhKind === 'exact' ? 1 : 0.5" :precision="2" size="small" controls-position="right" @change="onLhValInput" />
            <span class="lh-unit">{{ form.lhKind === 'exact' ? '磅' : '倍' }}</span>
          </div>
        </fieldset>
      </div>
      <!-- 三段预览：占位文字上下段夹当前段，段前/段后间距效果直观可见 -->
      <div class="tb-detail-form__preview">
        <div class="tb-preview-neighbor">示例文字示例文字示例文字示例文字示例文字示例文字示例文字</div>
        <div class="tb-preview-current" :style="previewStyle">示例文字示例文字示例文字示例文字示例文字示例文字示例文字示例文字示例文字示例文字示例文字示例文字</div>
        <div class="tb-preview-neighbor">示例文字示例文字示例文字示例文字示例文字示例文字示例文字</div>
      </div>
    </div>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" @click="apply">确定</el-button>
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
.tb-detail-form__label {
  flex: 0 0 64px;
  color: var(--color-text-secondary);
  font-size: 12px;
  white-space: nowrap;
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
/* 段落弹窗两列分组（对标 WPS：缩进 / 间距） */
.tb-detail-form__cols {
  display: flex;
  gap: 12px;
  margin-top: 10px;
}

@supports not (gap: 1px) {
  /* 段落弹窗两列分组（对标 WPS：缩进 / 间距） */
  .tb-detail-form__cols > * + * {
    margin-left: 12px;
  }
}
.tb-detail-form__group {
  flex: 1 1 0;
  min-width: 0;
  margin: 0;
  padding: 8px 10px 6px;
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md, 6px);
}
.tb-detail-form__group legend {
  padding: 0 6px;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.4;
}
.tb-detail-form__field {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}
.tb-detail-form__field:last-child {
  margin-bottom: 2px;
}
.tb-detail-form__field .tb-detail-form__label {
  width: auto;
  min-width: 56px;
  flex: 0 0 auto;
  margin-right: 6px;
  white-space: nowrap;
}
.tb-detail-form__num {
  width: 96px;
  flex: 0 0 auto;
}
.tb-detail-form__lh {
  width: 174px;
}
/* 三段预览：灰色上下参照段 + 应用样式的当前段（段前/段后间距直观可见） */
.tb-preview-neighbor {
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
}
.tb-preview-current {
  color: var(--color-text-primary);
  font-size: 13px;
  overflow-wrap: anywhere;
}
/* 弹窗内单位下拉（中文 label：字符/磅/厘米）与数值框并排 */
.tb-detail-form__unit-select {
  width: 78px;
  margin: 0 10px 0 4px;
}
</style>
