<template>
  <el-dialog v-model="visible" class="page-layout-dialog" title="页眉、页脚与页码" width="min(920px, calc(100vw - 32px))" :close-on-click-modal="false" append-to-body>
    <div class="plp" @keydown.ctrl.z.prevent="undoLayout" @keydown.meta.z.prevent="undoLayout">
      <!-- 节作用域：选择节 + 三个版式开关 -->
      <div class="plp-scope">
        <div class="plp-scope__select">
          <span class="plp-scope__label">编辑节</span>
          <el-select v-model="selectedSectionId" :disabled="readonly" size="default">
            <el-option v-for="section in draft.sections" :key="section.id" :label="section.name" :value="section.id" />
          </el-select>
        </div>
        <div class="plp-scope__switches">
          <el-checkbox :model-value="linked" :disabled="ownIndex < 1 || readonly" @change="toggleLink">同前节</el-checkbox>
          <el-checkbox :model-value="resolved.differentFirstPage" :disabled="readonly" @change="setFlag('differentFirstPage', $event)">首页不同</el-checkbox>
          <el-checkbox :model-value="resolved.differentOddEven" :disabled="readonly" @change="setFlag('differentOddEven', $event)">奇偶页不同</el-checkbox>
        </div>
      </div>

      <div v-if="linked" class="plp-inherit">
        <el-icon class="plp-inherit__icon"><LinkIcon /></el-icon>
        <span>当前继承「{{ previousSectionName }}」的页眉页脚；修改任意内容将自动断开链接，本节改为独立设置。</span>
      </div>

      <div class="plp-body">
        <!-- 左：表单 -->
        <div class="plp-form">
          <fieldset class="plp-group">
            <legend class="plp-group__legend">页眉</legend>
            <div class="plp-field plp-field--full">
              <label class="plp-field__label">页眉内容</label>
              <el-input :model-value="resolved.header.content" type="textarea" :rows="2" placeholder="输入页眉文字，可留空" :disabled="readonly" @input="setZoneContent('header', $event)" />
            </div>
            <div class="plp-field">
              <label class="plp-field__label">对齐</label>
              <el-radio-group :model-value="resolved.header.alignment" size="small" :disabled="readonly" @change="setZoneAlign('header', $event)">
                <el-radio-button value="left">左</el-radio-button>
                <el-radio-button value="center">中</el-radio-button>
                <el-radio-button value="right">右</el-radio-button>
              </el-radio-group>
            </div>
            <div class="plp-field">
              <label class="plp-field__label">距边界</label>
              <div class="plp-field__inline">
                <el-input-number :model-value="resolved.headerDistance" :min="0" :max="80" :step="1" :disabled="readonly" @change="setDistance('headerDistance', $event)" />
                <span class="plp-field__unit">mm（距页顶）</span>
              </div>
            </div>
            <div class="plp-field plp-field--inline">
              <label class="plp-field__label">页眉下边线</label>
              <el-switch :model-value="resolved.showHeaderRule" :disabled="readonly" @change="setFlag('showHeaderRule', $event)" />
            </div>
            <div v-if="resolved.differentFirstPage" class="plp-field plp-field--full plp-field--variant">
              <label class="plp-field__label">首页页眉</label>
              <el-input :model-value="resolved.firstHeader.content" placeholder="留空表示首页不显示" :disabled="readonly" @input="setZoneContent('firstHeader', $event)" />
            </div>
            <div v-if="resolved.differentOddEven" class="plp-field plp-field--full plp-field--variant">
              <label class="plp-field__label">偶数页页眉</label>
              <el-input :model-value="resolved.evenHeader.content" placeholder="偶数页单独的页眉文字" :disabled="readonly" @input="setZoneContent('evenHeader', $event)" />
            </div>
          </fieldset>

          <fieldset class="plp-group">
            <legend class="plp-group__legend">页脚</legend>
            <div class="plp-field plp-field--full">
              <label class="plp-field__label">页脚内容</label>
              <el-input :model-value="resolved.footer.content" type="textarea" :rows="2" placeholder="输入页脚文字，可留空" :disabled="readonly" @input="setZoneContent('footer', $event)" />
            </div>
            <div class="plp-field">
              <label class="plp-field__label">对齐</label>
              <el-radio-group :model-value="resolved.footer.alignment" size="small" :disabled="readonly" @change="setZoneAlign('footer', $event)">
                <el-radio-button value="left">左</el-radio-button>
                <el-radio-button value="center">中</el-radio-button>
                <el-radio-button value="right">右</el-radio-button>
              </el-radio-group>
            </div>
            <div class="plp-field">
              <label class="plp-field__label">距边界</label>
              <div class="plp-field__inline">
                <el-input-number :model-value="resolved.footerDistance" :min="0" :max="80" :step="1" :disabled="readonly" @change="setDistance('footerDistance', $event)" />
                <span class="plp-field__unit">mm（距页底）</span>
              </div>
            </div>
            <div v-if="resolved.differentFirstPage" class="plp-field plp-field--full plp-field--variant">
              <label class="plp-field__label">首页页脚</label>
              <el-input :model-value="resolved.firstFooter.content" placeholder="留空表示首页不显示" :disabled="readonly" @input="setZoneContent('firstFooter', $event)" />
            </div>
            <div v-if="resolved.differentOddEven" class="plp-field plp-field--full plp-field--variant">
              <label class="plp-field__label">偶数页页脚</label>
              <el-input :model-value="resolved.evenFooter.content" placeholder="偶数页单独的页脚文字" :disabled="readonly" @input="setZoneContent('evenFooter', $event)" />
            </div>
          </fieldset>

          <fieldset class="plp-group">
            <legend class="plp-group__legend">页码</legend>
            <div class="plp-field plp-field--inline">
              <label class="plp-field__label">显示页码</label>
              <el-switch :model-value="resolved.pageNumber.enabled" :disabled="readonly" @change="setPageNumberFlag('enabled', $event)" />
            </div>
            <div class="plp-field">
              <label class="plp-field__label">位置</label>
              <el-select :model-value="resolved.pageNumber.position" :disabled="readonly || !resolved.pageNumber.enabled" @change="setPageNumberPosition($event)">
                <el-option label="页脚 · 居中" value="footer-center" />
                <el-option label="页脚 · 外侧" value="footer-outside" />
                <el-option label="页眉 · 居中" value="header-center" />
                <el-option label="页眉 · 外侧" value="header-outside" />
              </el-select>
            </div>
            <div class="plp-field">
              <label class="plp-field__label">编号格式</label>
              <el-select :model-value="resolved.pageNumber.format" :disabled="readonly || !resolved.pageNumber.enabled" @change="setPageNumberFormat($event)">
                <el-option label="1, 2, 3" value="arabic" />
                <el-option label="① ② ③" value="circle" />
                <el-option label="- 1 -" value="dash" />
                <el-option label="一, 二, 三" value="chinese" />
                <el-option label="I, II, III" value="upper-roman" />
                <el-option label="i, ii, iii" value="lower-roman" />
              </el-select>
            </div>
            <div class="plp-field">
              <label class="plp-field__label">编号方式</label>
              <el-radio-group :model-value="resolved.pageNumber.mode" size="small" :disabled="readonly || !resolved.pageNumber.enabled" @change="setPageNumberMode($event)">
                <el-radio-button value="restart">重新编号</el-radio-button>
                <el-radio-button value="continue">续前节</el-radio-button>
              </el-radio-group>
            </div>
            <div class="plp-field">
              <label class="plp-field__label">起始页码</label>
              <div class="plp-field__inline">
                <el-input-number :model-value="resolved.pageNumber.startAt" :min="1" :max="9999" :disabled="readonly || !resolved.pageNumber.enabled || resolved.pageNumber.mode === 'continue'" @change="setPageNumberStartAt($event)" />
              </div>
            </div>
            <div class="plp-field plp-field--inline">
              <label class="plp-field__label">一字线「— N —」</label>
              <el-switch :model-value="resolved.pageNumber.showDash" :disabled="readonly || !resolved.pageNumber.enabled" @change="setPageNumberFlag('showDash', $event)" />
            </div>
          </fieldset>
        </div>

        <!-- 右：粘性预览（与编辑区同一套槽位语义） -->
        <aside class="plp-preview">
          <div class="plp-preview__head">
            <span class="plp-preview__title">页面预览</span>
            <el-radio-group v-model="previewVariant" size="small">
              <el-radio-button value="normal">常规页</el-radio-button>
              <el-radio-button value="first" :disabled="!resolved.differentFirstPage">首页</el-radio-button>
              <el-radio-button value="even" :disabled="!resolved.differentOddEven">偶数页</el-radio-button>
            </el-radio-group>
          </div>
          <div class="plp-paper" aria-label="页眉页脚预览">
            <div class="plp-paper__header" :class="{ 'has-rule': previewSlots.headerRule && previewVariant !== 'first' }">
              <span class="plp-paper__slot plp-paper__slot--left">{{ headerSlot('left') }}</span>
              <span class="plp-paper__slot plp-paper__slot--center">{{ headerSlot('center') }}</span>
              <span class="plp-paper__slot plp-paper__slot--right">{{ headerSlot('right') }}</span>
            </div>
            <div class="plp-paper__body">正文区域</div>
            <div class="plp-paper__footer">
              <span class="plp-paper__slot plp-paper__slot--left">{{ footerSlot('left') }}</span>
              <span class="plp-paper__slot plp-paper__slot--center">{{ footerSlot('center') }}</span>
              <span class="plp-paper__slot plp-paper__slot--right">{{ footerSlot('right') }}</span>
            </div>
          </div>
          <p class="plp-preview__hint">双击编辑区页眉或页脚也可直接修改；外侧页码奇数页居右、偶数页居左。</p>
        </aside>
      </div>
    </div>
    <template #footer>
      <div class="plp-dialog-left">
        <span class="plp-dialog-note">设置实时保存并立即反映到编辑区</span>
        <el-button :disabled="!canUndo || readonly" title="撤销上一次设置修改（Ctrl+Z）" @click="undoLayout">撤销修改</el-button>
      </div>
      <el-button type="primary" @click="finish">完成</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Link as LinkIcon } from '@element-plus/icons-vue'
import { chromeSlotText, createDefaultPageSection, formatPageNumber, normalizePageLayout, resolvePageSectionChrome, type PageLayout, type PageNumberFormat, type PageNumberPosition, type PageSectionLayout, type PageTextAlign } from '../../extensions/pageLayout'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    layout: PageLayout
    readonly?: boolean
  }>(),
  { readonly: false },
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'update:layout', value: PageLayout): void
}>()

const visible = computed({
  get: () => props.modelValue,
  set: value => emit('update:modelValue', value),
})

const draft = ref<PageLayout>(normalizePageLayout(props.layout))
const selectedSectionId = ref(draft.value.sections[0]?.id || 'section-1')
const previewVariant = ref<'normal' | 'first' | 'even'>('normal')

// 面板内撤销栈：配置修改也必须可逆（统一门槛「一次动作对应一个撤销单元」）。
// 面板打开期间每次 mutate 前压栈；Ctrl+Z / 撤销按钮回退一步。
const undoStack = ref<PageLayout[]>([])
const canUndo = computed(() => undoStack.value.length > 0)

function undoLayout() {
  const previous = undoStack.value.pop()
  if (!previous) return
  draft.value = normalizePageLayout(previous)
  if (!draft.value.sections.some(section => section.id === selectedSectionId.value)) {
    selectedSectionId.value = draft.value.sections[0]?.id || 'section-1'
  }
  commit()
}

watch(
  () => props.modelValue,
  open => {
    if (open) undoStack.value = []
  },
)

watch(
  () => props.layout,
  value => {
    draft.value = normalizePageLayout(value)
    if (!draft.value.sections.some(section => section.id === selectedSectionId.value)) {
      selectedSectionId.value = draft.value.sections[0]?.id || 'section-1'
    }
  },
  { deep: true },
)

const ownIndex = computed(() =>
  Math.max(
    0,
    draft.value.sections.findIndex(section => section.id === selectedSectionId.value),
  ),
)
const linked = computed(() => ownIndex.value > 0 && draft.value.sections[ownIndex.value]?.linkedToPrevious === true)
const previousSectionName = computed(() => draft.value.sections[ownIndex.value - 1]?.name || '前节')

/** 表单展示值：沿“同前节”链解析（内容继承、页码本节自身），与编辑区渲染一致。 */
const resolved = computed(() => resolvePageSectionChrome(draft.value, selectedSectionId.value))

/**
 * 写入口：目标节处于“同前节”时先断链并快照继承内容为本节own值
 * （用户看到什么就改什么，WPS 语义），再应用修改。每次修改实时提交。
 */
function mutate(mutator: (section: PageSectionLayout) => void) {
  if (props.readonly) return
  const layout = draft.value
  undoStack.value.push(normalizePageLayout(layout))
  if (undoStack.value.length > 100) undoStack.value.shift()
  if (!layout.sections.some(section => section.id === selectedSectionId.value)) {
    const section = createDefaultPageSection(selectedSectionId.value, `第 ${layout.sections.length + 1} 节`)
    section.linkedToPrevious = true
    layout.sections.push(section)
  }
  const index = layout.sections.findIndex(section => section.id === selectedSectionId.value)
  if (index < 0) return
  let section = layout.sections[index]!
  if (index > 0 && section.linkedToPrevious) {
    const snapshot = resolvePageSectionChrome(layout, section.id)
    section = {
      ...section,
      linkedToPrevious: false,
      header: { ...snapshot.header },
      firstHeader: { ...snapshot.firstHeader },
      evenHeader: { ...snapshot.evenHeader },
      footer: { ...snapshot.footer },
      firstFooter: { ...snapshot.firstFooter },
      evenFooter: { ...snapshot.evenFooter },
      showHeaderRule: snapshot.showHeaderRule,
      headerDistance: snapshot.headerDistance,
      footerDistance: snapshot.footerDistance,
    }
    layout.sections[index] = section
  }
  mutator(section)
  commit()
}

/** “同前节”开关：断开时同样快照当前展示内容，取消链接后画面不跳变。 */
function toggleLink(value: string | number | boolean) {
  if (props.readonly) return
  const next = value === true
  if (next) {
    mutate(section => {
      section.linkedToPrevious = true
    })
    return
  }
  mutate(section => {
    section.linkedToPrevious = false
  })
}

// el-* 是全局注册组件，模板内联 v => 参数拿不到事件类型（隐式 any），
// 统一走带类型签名的 setter（与 toggleLink 同一套写法）
type ChromeZoneKey = 'header' | 'firstHeader' | 'evenHeader' | 'footer' | 'firstFooter' | 'evenFooter'

function setZoneContent(zone: ChromeZoneKey, value: string) {
  mutate(s => {
    s[zone].content = value
  })
}

function setZoneAlign(zone: ChromeZoneKey, value: string | number | boolean) {
  mutate(s => {
    s[zone].alignment = value as PageTextAlign
  })
}

function setFlag(key: 'differentFirstPage' | 'differentOddEven' | 'showHeaderRule', value: string | number | boolean) {
  mutate(s => {
    s[key] = value === true
  })
}

function setDistance(key: 'headerDistance' | 'footerDistance', value: number | undefined) {
  mutate(s => {
    s[key] = Number(value ?? 15)
  })
}

function setPageNumberFlag(key: 'enabled' | 'showDash', value: string | number | boolean) {
  mutate(s => {
    s.pageNumber[key] = value === true
  })
}

function setPageNumberPosition(value: string | number | boolean) {
  mutate(s => {
    s.pageNumber.position = value as PageNumberPosition
  })
}

function setPageNumberFormat(value: string | number | boolean) {
  mutate(s => {
    s.pageNumber.format = value as PageNumberFormat
  })
}

function setPageNumberMode(value: string | number | boolean) {
  mutate(s => {
    s.pageNumber.mode = value as 'restart' | 'continue'
  })
}

function setPageNumberStartAt(value: number | undefined) {
  mutate(s => {
    s.pageNumber.startAt = Number(value ?? 1)
  })
}

function commit() {
  emit('update:layout', normalizePageLayout(draft.value))
}

function finish() {
  commit()
  visible.value = false
}

// ---- 预览：与 PageChromeOverlay 相同的三槽位语义 ----

const previewSlots = computed(() => {
  // 偶数页视角用 pageIndex=1（偶），首页/常规用 pageIndex=0；页码值按起始值示意
  const pageIndex = previewVariant.value === 'even' ? 1 : 0
  const section = resolved.value
  const value = section.pageNumber.startAt + pageIndex
  const numberText = section.pageNumber.enabled ? (section.pageNumber.showDash ? `— ${formatPageNumber(value, section.pageNumber.format)} —` : formatPageNumber(value, section.pageNumber.format)) : ''
  const inHeader = section.pageNumber.position.startsWith('header')
  const outside = section.pageNumber.position.endsWith('outside')
  const numberAlign: PageTextAlign = outside ? (pageIndex % 2 === 1 ? 'left' : 'right') : 'center'
  const zone = previewVariant.value === 'first' && section.differentFirstPage ? 'first' : previewVariant.value === 'even' && section.differentOddEven ? 'even' : 'normal'
  const header = zone === 'first' ? section.firstHeader : zone === 'even' ? section.evenHeader : section.header
  const footer = zone === 'first' ? section.firstFooter : zone === 'even' ? section.evenFooter : section.footer
  // header/footer 映射成全局 PageChromeSlots 的槽位形状（text/align/html），
  // 供 chromeSlotText 直接取值——槽位拼接语义与编辑器覆盖层/打印稿同源
  return {
    header: { ...header, text: header.content, align: header.alignment, html: header.html ?? '' },
    footer: { ...footer, text: footer.content, align: footer.alignment, html: footer.html ?? '' },
    headerRule: section.showHeaderRule,
    number: { enabled: section.pageNumber.enabled, text: numberText, zone: inHeader ? ('header' as const) : ('footer' as const), align: numberAlign },
  }
})

function joinSlot(zone: 'header' | 'footer', slot: 'left' | 'center' | 'right') {
  return chromeSlotText(previewSlots.value, zone, slot)
}

function headerSlot(slot: 'left' | 'center' | 'right') {
  return joinSlot('header', slot)
}

function footerSlot(slot: 'left' | 'center' | 'right') {
  return joinSlot('footer', slot)
}
</script>

<style>
/* 对话框 append-to-body 后渲染在 body 下，组件作用域的 :deep() 无法命中
   （找不到带 data-v 的祖先），必须用全局样式约束高度，否则长内容把
   底部操作按钮推出视口被裁切。 */
.page-layout-dialog.el-dialog {
  max-width: calc(100vw - 32px);
  margin-top: 5vh;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
}
.page-layout-dialog .el-dialog__body {
  max-height: min(74vh, 720px);
  padding: 16px 24px 8px;
  overflow-y: auto;
}
.page-layout-dialog .el-dialog__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 24px 18px;
  border-top: 1px solid var(--color-border-light);
}
</style>

<style scoped>
.plp {
  color: var(--color-text-primary);
  font-size: var(--font-size-base, 14px);
}

/* 节作用域行 */
.plp-scope {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4, 16px);
  flex-wrap: wrap;
  padding: var(--space-3, 12px) var(--space-4, 16px);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md, 6px);
  background: var(--color-surface-subtle);
}

@supports not (gap: 1px) {
  /* 节作用域行 */
  .plp-scope {
    margin-right: calc(-1 * var(--space-4, 16px));
    margin-bottom: calc(-1 * var(--space-4, 16px));
  }
  /* 节作用域行 */
  .plp-scope > * {
    margin-right: var(--space-4, 16px);
    margin-bottom: var(--space-4, 16px);
  }
}
.plp-scope__select {
  display: flex;
  align-items: center;
  gap: var(--space-3, 12px);
}

@supports not (gap: 1px) {
  .plp-scope__select > * + * {
    margin-left: var(--space-3, 12px);
  }
}
.plp-scope__label {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm, 13px);
}
.plp-scope__select :deep(.el-select) {
  width: 160px;
}
.plp-scope__switches {
  display: flex;
  align-items: center;
  gap: var(--space-5, 20px);
}

@supports not (gap: 1px) {
  .plp-scope__switches > * + * {
    margin-left: var(--space-5, 20px);
  }
}

/* 继承提示条 */
.plp-inherit {
  display: flex;
  align-items: center;
  gap: var(--space-2, 8px);
  margin-top: var(--space-3, 12px);
  padding: 8px 12px;
  border-radius: var(--radius-md, 6px);
  background: var(--color-info-light, #e7f0ff);
  color: var(--color-info-text, #1e5a9e);
  font-size: var(--font-size-sm, 13px);
  line-height: 1.5;
}

@supports not (gap: 1px) {
  /* 继承提示条 */
  .plp-inherit > * + * {
    margin-left: var(--space-2, 8px);
  }
}

/* 主体：左表单 + 右预览 */
.plp-body {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 236px;
  grid-gap: var(--space-5, 20px);
  gap: var(--space-5, 20px);
  margin-top: var(--space-4, 16px);
  align-items: start;
}
.plp-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-4, 16px);
  min-width: 0;
}

@supports not (gap: 1px) {
  .plp-form > * + * {
    margin-top: var(--space-4, 16px);
  }
}

/* 表单分组 */
.plp-group {
  margin: 0;
  padding: var(--space-4, 16px);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md, 6px);
}
.plp-group__legend {
  padding: 0 8px;
  color: var(--color-text-primary);
  font-size: var(--font-size-base, 14px);
  font-weight: 600;
}

.plp-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

@supports not (gap: 1px) {
  .plp-field > * + * {
    margin-top: 6px;
  }
}
.plp-field--full {
  grid-column: 1 / -1;
}
.plp-field--variant {
  padding-left: var(--space-3, 12px);
  border-left: 2px solid var(--color-border);
}
.plp-field--inline {
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3, 12px);
}

@supports not (gap: 1px) {
  .plp-field--inline > * + * {
    margin-left: var(--space-3, 12px);
  }
}
.plp-field__label {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm, 13px);
  line-height: 18px;
}
.plp-field__inline {
  display: flex;
  align-items: center;
  gap: var(--space-2, 8px);
}

@supports not (gap: 1px) {
  .plp-field__inline > * + * {
    margin-left: var(--space-2, 8px);
  }
}
.plp-field__unit {
  color: var(--color-text-muted);
  font-size: var(--font-size-xs, 12px);
  white-space: nowrap;
}
/* 组内两列排布（变体输入整行） */
.plp-group {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  grid-gap: var(--space-3, 12px) var(--space-4, 16px);
  gap: var(--space-3, 12px) var(--space-4, 16px);
}
.plp-group__legend {
  grid-column: 1 / -1;
}

/* 预览 */
.plp-preview {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-3, 12px);
}

@supports not (gap: 1px) {
  /* 预览 */
  .plp-preview > * + * {
    margin-top: var(--space-3, 12px);
  }
}
.plp-preview__head {
  display: flex;
  flex-direction: column;
  gap: var(--space-2, 8px);
}

@supports not (gap: 1px) {
  .plp-preview__head > * + * {
    margin-top: var(--space-2, 8px);
  }
}
.plp-preview__title {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm, 13px);
  font-weight: 600;
}
.plp-paper {
  display: grid;
  grid-template-rows: auto 1fr auto;
  grid-gap: 6px;
  gap: 6px;
  width: 100%;
  aspect-ratio: 210 / 297;
  padding: 9% 8%;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm, 4px);
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(16, 24, 40, 0.08));
  box-sizing: border-box;
}
.plp-paper__header,
.plp-paper__footer {
  position: relative;
  min-height: 18px;
  color: var(--color-text-primary);
  font-family: '宋体', 'SimSun', serif;
  font-size: 11px;
  line-height: 1.4;
}
.plp-paper__header.has-rule {
  padding-bottom: 4px;
  border-bottom: 1px solid var(--color-border);
}
.plp-paper__slot--left {
  float: left;
  max-width: 40%;
}
.plp-paper__slot--right {
  float: right;
  max-width: 40%;
}
.plp-paper__slot--center {
  position: absolute;
  left: 0;
  right: 0;
  text-align: center;
}
.plp-paper__body {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-muted);
  font-size: var(--font-size-xs, 12px);
  background: var(--color-surface-subtle);
  border-radius: var(--radius-sm, 4px);
}
.plp-preview__hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--font-size-xs, 12px);
  line-height: 1.6;
}

.plp-dialog-note {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm, 13px);
}
.plp-dialog-left {
  display: flex;
  align-items: center;
  gap: var(--space-3, 12px);
}

@supports not (gap: 1px) {
  .plp-dialog-left > * + * {
    margin-left: var(--space-3, 12px);
  }
}

@media (max-width: 860px) {
  .plp-body {
    grid-template-columns: 1fr;
  }
  .plp-preview {
    position: static;
  }
  .plp-group {
    grid-template-columns: 1fr;
  }
}
</style>
