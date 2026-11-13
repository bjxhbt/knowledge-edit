<template>
  <div v-if="container" ref="layerEl" class="gov-chrome-layer" :class="{ 'is-readonly': readonly }" aria-label="页眉页脚层">
    <div v-for="page in pages" :key="page.key" class="gov-chrome-page" :style="{ top: `${page.top}px`, left: `${page.left}px`, width: `${page.width}px`, height: `${page.height}px` }">
      <div class="gov-chrome-bar gov-chrome-bar--header" :class="barClasses(page, 'header')" :style="{ top: `${page.slots.headerDistance}mm` }" :title="barTitle(page, 'header')" @dblclick="beginEdit(page, 'header')">
        <template v-if="isActiveEditing(page, 'header')">
          <span class="gov-chrome-chip">{{ variantLabel(page.slots.variant) }}页眉<template v-if="page.slots.variant === 'normal' && isLinked(page)"> · 同前节</template></span>
          <div :ref="el => attachEditor(el)" class="gov-chrome-editor" contenteditable="true" data-placeholder="输入页眉文字" @input="onEditorInput" @keydown.enter.exact.prevent="commitEdit()" @keydown.esc.prevent.stop="commitEdit(true)" @blur="commitEdit()" />
          <span class="gov-chrome-chip gov-chrome-chip--ghost">Enter 保存 · Esc 取消</span>
        </template>
        <template v-else>
          <span class="gov-chrome-slot gov-chrome-slot--left" :innerHTML="slotHtml(page, 'header', 'left')"></span>
          <span class="gov-chrome-slot gov-chrome-slot--center" :innerHTML="slotHtml(page, 'header', 'center')"></span>
          <span class="gov-chrome-slot gov-chrome-slot--right" :innerHTML="slotHtml(page, 'header', 'right')"></span>
          <span v-if="!readonly && !barHasContent(page, 'header')" class="gov-chrome-empty-hint" @click.stop="beginEdit(page, 'header')">双击编辑页眉</span>
        </template>
      </div>
      <div class="gov-chrome-bar gov-chrome-bar--footer" :class="barClasses(page, 'footer')" :style="{ bottom: `${page.slots.footerDistance}mm` }" :title="barTitle(page, 'footer')" @dblclick="beginEdit(page, 'footer')">
        <template v-if="isActiveEditing(page, 'footer')">
          <span class="gov-chrome-chip">{{ variantLabel(page.slots.variant) }}页脚<template v-if="page.slots.variant === 'normal' && isLinked(page)"> · 同前节</template></span>
          <div :ref="el => attachEditor(el)" class="gov-chrome-editor" contenteditable="true" data-placeholder="输入页脚文字" @input="onEditorInput" @keydown.enter.exact.prevent="commitEdit()" @keydown.esc.prevent.stop="commitEdit(true)" @blur="commitEdit()" />
          <span class="gov-chrome-chip gov-chrome-chip--ghost">Enter 保存 · Esc 取消</span>
        </template>
        <template v-else>
          <span class="gov-chrome-slot gov-chrome-slot--left" :innerHTML="slotHtml(page, 'footer', 'left')"></span>
          <span class="gov-chrome-slot gov-chrome-slot--center" :innerHTML="slotHtml(page, 'footer', 'center')"></span>
          <span class="gov-chrome-slot gov-chrome-slot--right" :innerHTML="slotHtml(page, 'footer', 'right')"></span>
          <span v-if="!readonly && !barHasContent(page, 'footer')" class="gov-chrome-empty-hint" @click.stop="beginEdit(page, 'footer')">双击编辑页脚</span>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { createRafScheduler } from '@zhishu/editor/composables/useRafScheduler'
import { DEFAULT_SECTION_ID, chromeSlotHtml, escapeChromeText, getPageNumberValues, normalizePageLayout, resolvePageChromeSlots, sanitizeChromeHtml, writePageChromeContent, type PageChromeSlots, type PageLayout } from '../../extensions/pageLayout'

interface ChromePage {
  key: string
  top: number
  left: number
  width: number
  height: number
  sectionId: string
  slots: PageChromeSlots
}

const props = withDefaults(
  defineProps<{
    /** 承载分页节点的容器（.gov-tiptap-pages），覆盖层按页几何对位 */
    container?: HTMLElement | null
    layout?: PageLayout
    readonly?: boolean
  }>(),
  {
    container: null,
    layout: undefined,
    readonly: false,
  },
)

const emit = defineEmits<{
  (e: 'update:layout', value: PageLayout): void
  (e: 'editing-change', active: boolean): void
}>()

const layerEl = ref<HTMLElement | null>(null)
const pages = ref<ChromePage[]>([])
const editing = ref<{ key: string; zone: 'header' | 'footer' } | null>(null)
let editingDraft = ''
let editingRich = ''
let editorEl: HTMLElement | null = null
const measureScheduler = createRafScheduler()
let observer: MutationObserver | null = null
let resizeObserver: ResizeObserver | null = null
let lastSignature = ''

/** offsetParent 链求和：把页面节点位置换算到容器坐标系（对 transform 缩放免疫）。 */
function offsetWithin(el: HTMLElement, ancestor: HTMLElement) {
  let top = 0
  let left = 0
  let node: HTMLElement | null = el
  while (node && node !== ancestor) {
    top += node.offsetTop
    left += node.offsetLeft
    node = node.offsetParent as HTMLElement | null
  }
  return node === ancestor ? { top, left } : null
}

function measure() {
  const container = props.container
  if (!container || !container.isConnected) return
  const domPages = Array.from(container.querySelectorAll<HTMLElement>('section[data-pagination-page]'))
  const layout = normalizePageLayout(props.layout)
  const sectionIds = domPages.map(page => page.getAttribute('data-gov-section-id') || DEFAULT_SECTION_ID)
  const numbers = getPageNumberValues(layout, sectionIds)
  const next: ChromePage[] = []
  domPages.forEach((dom, index) => {
    const offset = offsetWithin(dom, container)
    if (!offset) return
    const isFirst = index === 0 || sectionIds[index] !== sectionIds[index - 1]
    next.push({
      key: `${sectionIds[index]}-${index}`,
      top: offset.top,
      left: offset.left,
      width: dom.offsetWidth,
      height: dom.offsetHeight,
      sectionId: sectionIds[index]!,
      slots: resolvePageChromeSlots(layout, sectionIds[index]!, index, isFirst, numbers[index] || 1),
    })
  })
  const signature = JSON.stringify(next)
  if (signature === lastSignature) return
  lastSignature = signature
  pages.value = next
  if (editing.value && !next.some(page => page.key === editing.value!.key)) editing.value = null
}

function scheduleMeasure() {
  measureScheduler.run(measure)
}

watch(
  () => props.layout,
  () => scheduleMeasure(),
  { deep: true },
)

let bindGeneration = 0

/** 绑定/重绑容器观察：container 在父组件模板 ref 赋值后才可用（晚于本组件 mounted）。 */
function bindContainer(container: HTMLElement | null) {
  observer?.disconnect()
  observer = null
  resizeObserver?.disconnect()
  resizeObserver = null
  if (!container) return
  const generation = ++bindGeneration
  // 页面节点由分页引擎持续重建/重排；观察结构变化后按帧重测。
  // 属性过滤只盯 data-gov-section-id：它在 renderHTML 内，PM 对账不会剥掉。
  observer = new MutationObserver(scheduleMeasure)
  observer.observe(container, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-gov-section-id'] })
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(scheduleMeasure)
    resizeObserver.observe(container)
  }
  document.fonts?.ready
    .then(() => {
      if (generation === bindGeneration) scheduleMeasure()
    })
    .catch(() => undefined)
  scheduleMeasure()
}

watch(
  () => props.container,
  container => bindContainer(container),
  { immediate: true },
)

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
  resizeObserver?.disconnect()
  resizeObserver = null
  measureScheduler.dispose()
})

function isLinked(page: ChromePage) {
  const layout = normalizePageLayout(props.layout)
  const index = layout.sections.findIndex(section => section.id === page.sectionId)
  return index > 0 && layout.sections[index]?.linkedToPrevious === true
}

function variantLabel(variant: PageChromeSlots['variant']) {
  if (variant === 'first') return '首页'
  if (variant === 'even') return '偶数页'
  return '常规'
}

function barHasContent(page: ChromePage, zone: 'header' | 'footer') {
  const slots = page.slots
  const hasText = zone === 'header' ? Boolean(slots.header.text) : Boolean(slots.footer.text)
  const hasNumber = slots.number.enabled && slots.number.zone === zone && Boolean(slots.number.text)
  return hasText || hasNumber
}

function barClasses(page: ChromePage, zone: 'header' | 'footer') {
  return {
    'has-rule': zone === 'header' && page.slots.headerRule,
    'has-content': barHasContent(page, zone),
    'is-editing': isActiveEditing(page, zone),
  }
}

function barTitle(page: ChromePage, zone: 'header' | 'footer') {
  if (props.readonly) return zone === 'header' ? '页眉' : '页脚'
  const linked = isLinked(page) ? '（同前节，编辑将自动断开）' : ''
  return `${variantLabel(page.slots.variant)}${zone === 'header' ? '页眉' : '页脚'}·双击编辑${linked}`
}

/** 槽位取值与 HTML 拼接统一走 pageLayout 共享实现（与打印稿/设置面板同源） */
function slotHtml(page: ChromePage, zone: 'header' | 'footer', slot: 'left' | 'center' | 'right') {
  return chromeSlotHtml(page.slots, zone, slot)
}

function isActiveEditing(page: ChromePage, zone: 'header' | 'footer') {
  return editing.value?.key === page.key && editing.value.zone === zone
}

let editorReady = false
function attachEditor(el: unknown) {
  editorEl = (el as HTMLElement) || null
  // 函数 ref 在每次渲染都会被调用；只在编辑会话开始时初始化一次，
  // 否则重渲染会重置文本选区导致输入光标跳动。
  if (!editorEl || editorReady) return
  editorReady = true
  // 富文本（工具栏格式化结果）优先：保留格式进入编辑
  editorEl.innerHTML = editingRich || escapeChromeText(editingDraft)
  editorEl.focus()
  // 全选初始内容：直接输入即替换，符合 WPS 双击编辑的直觉
  const range = document.createRange()
  range.selectNodeContents(editorEl)
  const selection = window.getSelection()
  selection?.removeAllRanges()
  selection?.addRange(range)
}

function beginEdit(page: ChromePage, zone: 'header' | 'footer') {
  if (props.readonly) return
  const setting = zone === 'header' ? page.slots.header : page.slots.footer
  editingDraft = setting.text
  editingRich = setting.html || ''
  editorReady = false
  editing.value = { key: page.key, zone }
  emit('editing-change', true)
}

function onEditorInput(event: Event) {
  editingDraft = (event.target as HTMLElement).innerText.replace(/\u00a0/g, ' ')
  if (editorEl) editingRich = editorEl.innerHTML
}

function commitEdit(cancel = false) {
  const target = editing.value
  if (!target) return
  const page = pages.value.find(item => item.key === target.key)
  // 提交前直读编辑 DOM：execCommand（工具栏 B/I/U/S 路由）不保证触发
  // input 事件，editingRich 可能过期
  const liveHtml = editorEl ? editorEl.innerHTML : ''
  editing.value = null
  editorEl = null
  emit('editing-change', false)
  if (!page || cancel) return
  const content = (liveHtml ? liveHtml.replace(/<[^>]+>/g, '') : editingDraft).replace(/\n$/, '').replace(/&nbsp;/g, ' ')
  // 编辑 DOM 的富文本经白名单清洗后保存（XSS 防线同渲染/打印）
  const rich = liveHtml && /<[a-z]/i.test(liveHtml) ? sanitizeChromeHtml(liveHtml) : ''
  const { layout, unlinked } = writePageChromeContent(props.layout, page.sectionId, page.slots.variant, target.zone, content, rich)
  editingRich = ''
  emit('update:layout', layout)
  if (unlinked) ElMessage.info('已取消“同前节”，本节页眉页脚改为独立设置')
}

/** 页眉编辑中：供父组件把工具栏格式命令路由到页眉（WPS：编辑页眉时开始选项卡可用） */
function isChromeEditing(): boolean {
  return editing.value !== null
}
function getChromeEditorEl(): HTMLElement | null {
  return editing.value ? editorEl : null
}
defineExpose({ isChromeEditing, getChromeEditorEl })
</script>

<style scoped>
.gov-chrome-layer {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  pointer-events: none;
  z-index: 2;
}
.gov-chrome-page {
  position: absolute;
}
.gov-chrome-bar {
  position: absolute;
  left: var(--page-margin-left, 106px);
  right: var(--page-margin-right, 98px);
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  min-height: 26px;
  font-family: '宋体', 'SimSun', serif;
  font-size: 14pt;
  line-height: 1.3;
  color: var(--color-text-primary);
  pointer-events: auto;
  cursor: text;
}

@supports not (gap: 1px) {
  .gov-chrome-bar > * + * {
    margin-left: 8px;
  }
}
.gov-chrome-layer.is-readonly .gov-chrome-bar {
  pointer-events: none;
  cursor: default;
}
.gov-chrome-bar--header.has-rule {
  padding-bottom: 5px;
  border-bottom: 1px solid var(--color-border);
}
.gov-chrome-bar:not(.has-content):not(.is-editing) {
  background: transparent;
}
.gov-chrome-bar:not(.has-content):not(.is-editing):hover {
  border-radius: 2px;
  outline: 1px dashed var(--color-border-heavy, var(--color-border));
  outline-offset: 2px;
}
.gov-chrome-slot {
  flex: 0 0 auto;
  max-width: 100%;
  overflow: hidden;
  white-space: pre-wrap;
  word-break: break-all;
}
.gov-chrome-slot--left {
  margin-right: auto;
}
.gov-chrome-slot--center {
  position: absolute;
  left: 0;
  right: 0;
  text-align: center;
  pointer-events: none;
}
.gov-chrome-slot--right {
  margin-left: auto;
}
.gov-chrome-empty-hint {
  position: absolute;
  left: 0;
  right: 0;
  text-align: center;
  color: var(--color-text-placeholder);
  font-family: var(--font-sans, sans-serif);
  font-size: 12px;
  line-height: 26px;
  visibility: hidden;
  pointer-events: auto;
}
.gov-chrome-bar:not(.has-content):not(.is-editing):hover .gov-chrome-empty-hint {
  visibility: visible;
}
.gov-chrome-chip {
  align-self: center;
  padding: 1px 8px;
  color: var(--color-primary);
  font-family: var(--font-sans, sans-serif);
  font-size: 12px;
  line-height: 18px;
  white-space: nowrap;
  background: var(--color-primary-bg, rgba(38, 107, 197, 0.08));
  border: 1px solid var(--color-primary-border, rgba(38, 107, 197, 0.3));
  border-radius: 9px;
}
.gov-chrome-chip--ghost {
  color: var(--color-text-secondary);
  background: transparent;
  border-color: var(--color-border);
}
.gov-chrome-editor {
  flex: 1 1 auto;
  min-width: 0;
  outline: none;
  white-space: pre-wrap;
  word-break: break-all;
}
.gov-chrome-editor:empty::before {
  content: attr(data-placeholder);
  color: var(--color-text-placeholder);
  font-family: var(--font-sans, sans-serif);
  font-size: 12px;
}
</style>
