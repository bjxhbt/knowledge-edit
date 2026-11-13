<script setup lang="ts">
/** 图片属性面板 + 题注设置飞出层（选中图片时的定位浮层）。
 *  草稿对象由宿主持有并以 drafts prop 共享（选中同步写草稿、面板编辑即时可见），
 *  面板只负责呈现与收集，动作经事件交回宿主写 PM；定位锚点由 anchorRect 注入。 */
import { computed, toRef, ref, type CSSProperties } from 'vue'
import { useUiZoom } from '@zhishu/editor/composables/useUiZoom'

export interface ImagePanelDrafts {
  width: string
  height: string
  alt: string
  lockAspect: boolean
  align: 'left' | 'center' | 'right'
  captionDraft: string
  captionEnabled: boolean
  captionLabel: string
  captionAutoNumber: boolean
  captionPosition: 'above' | 'below'
  captionFont: string
  captionSize: string
  captionBold: boolean
  captionItalic: boolean
}

const props = defineProps<{
  open: boolean
  anchorRect: DOMRect | null
  drafts: ImagePanelDrafts
  readonly: boolean
  diffMode: boolean
}>()

const drafts = toRef(props, 'drafts')

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply-caption-enabled', enabled: boolean): void
  (e: 'set-align', align: 'left' | 'center' | 'right'): void
  (e: 'apply-width'): void
  (e: 'apply-height'): void
  (e: 'apply-lock'): void
  (e: 'apply-alt'): void
  (e: 'apply-caption'): void
  (e: 'apply-caption-style'): void
}>()

const { uiZoom, fixedCoord } = useUiZoom()

function setAlign(align: 'left' | 'center' | 'right') {
  drafts.value.align = align
  emit('set-align', align)
}
function toggleBold() {
  drafts.value.captionBold = !drafts.value.captionBold
  emit('apply-caption-style')
}
function toggleItalic() {
  drafts.value.captionItalic = !drafts.value.captionItalic
  emit('apply-caption-style')
}
function onCaptionEnabled(v: boolean | string | number) {
  emit('apply-caption-enabled', Boolean(v))
}

/** 属性面板是输入中的对话框：滚动导致锚点隐藏时保持最后位置，不随悬浮条一起消失 */
const panelStyle = computed<CSSProperties>(() => {
  const r = props.anchorRect
  if (!r) return { display: 'none' }
  const width = 360
  const left = Math.max(8, Math.min(window.innerWidth - width - 8, r.right + 12))
  const top = Math.max(8, Math.min(window.innerHeight - 520, r.top))
  return { position: 'fixed', left: `${fixedCoord(left)}px`, top: `${fixedCoord(top)}px`, width: `${width}px`, zIndex: 8501 }
})

/** 题注设置飞出层：贴在属性面板右侧（fixed，避开面板 overflow 裁剪） */
const flyoutStyle = computed<CSSProperties>(() => {
  const r = props.anchorRect
  if (!r) return { display: 'none' }
  const flyoutWidth = 280
  const panelWidth = 360
  const panelLeft = Math.max(8, Math.min(window.innerWidth - panelWidth - 8, r.right + 12))
  const left = Math.min(panelLeft + panelWidth + 8, Math.max(8, window.innerWidth - flyoutWidth - 8))
  const top = Math.max(8, r.top)
  return { position: 'fixed', left: `${fixedCoord(left)}px`, top: `${fixedCoord(top)}px`, width: `${flyoutWidth}px`, zIndex: 8501 }
})
</script>

<template>
  <Teleport to="body">
    <div v-if="open && !readonly && !diffMode" class="object-properties-panel image-properties-panel" :style="panelStyle" @mousedown.stop>
      <div class="object-properties-panel__header">
        <strong>图片属性</strong>
        <button class="object-properties-panel__close" type="button" title="关闭" aria-label="关闭图片属性" @click="emit('close')">×</button>
      </div>
      <section class="object-properties-panel__section">
        <div class="caption-switch-row">
          <span class="object-properties-panel__title">题注</span>
          <el-switch v-model="drafts.captionEnabled" size="small" class="caption-switch" @change="onCaptionEnabled" />
        </div>
      </section>
      <section class="object-properties-panel__section">
        <div class="object-properties-panel__title">对齐方式</div>
        <div class="object-align-group">
          <button type="button" :class="{ 'is-active': drafts.align === 'left' }" @click="setAlign('left')">左对齐</button>
          <button type="button" :class="{ 'is-active': drafts.align === 'center' }" @click="setAlign('center')">居中</button>
          <button type="button" :class="{ 'is-active': drafts.align === 'right' }" @click="setAlign('right')">右对齐</button>
        </div>
      </section>
      <section class="object-properties-panel__section">
        <div class="object-properties-panel__title">尺寸</div>
        <div class="object-form-row">
          <label>宽度</label>
          <input v-model="drafts.width" inputmode="numeric" @change="emit('apply-width')" @keyup.enter="emit('apply-width')" /><span>px</span>
          <label>高度</label>
          <input v-model="drafts.height" inputmode="numeric" @change="emit('apply-height')" @keyup.enter="emit('apply-height')" /><span>px</span>
        </div>
        <label class="object-checkbox"><input v-model="drafts.lockAspect" type="checkbox" @change="emit('apply-lock')" />锁定纵横比</label>
        <p class="object-form-hint">输入后回车即生效；锁定时拖四角等比缩放，解锁后出现八点可自由拉伸</p>
      </section>
      <section class="object-properties-panel__section">
        <div class="object-properties-panel__title">替代文字</div>
        <input v-model="drafts.alt" class="object-text-input" type="text" maxlength="240" placeholder="描述图片内容（便于读屏和无障碍）" aria-label="图片替代文字" @change="emit('apply-alt')" @keyup.enter="emit('apply-alt')" />
        <p class="object-form-hint">图片无法显示或使用读屏时，将使用这段描述。</p>
      </section>
    </div>
    <!-- 题注设置飞出层：开关打开才出现，向面板右侧展开，一行一个属性 -->
    <div v-if="open && drafts.captionEnabled && !readonly && !diffMode" class="caption-flyout" :style="flyoutStyle" @mousedown.stop>
      <div class="caption-flyout__header">题注设置</div>
      <div class="caption-flyout__row">
        <label>标签</label>
        <select v-model="drafts.captionLabel">
          <option value="图">图</option>
          <option value="表">表</option>
          <option value="公式">公式</option>
        </select>
      </div>
      <div class="caption-flyout__row">
        <label>自动编号</label>
        <el-switch v-model="drafts.captionAutoNumber" size="small" class="caption-switch" @change="emit('apply-caption')" />
      </div>
      <div class="caption-flyout__row">
        <label>位置</label>
        <select v-model="drafts.captionPosition">
          <option value="below">图片下方</option>
          <option value="above">图片上方</option>
        </select>
      </div>
      <div class="caption-flyout__row">
        <label>字体</label>
        <select v-model="drafts.captionFont" @change="emit('apply-caption-style')">
          <option value="">默认（黑体）</option>
          <option value="黑体">黑体</option>
          <option value="仿宋_GB2312">仿宋</option>
          <option value="楷体_GB2312">楷体</option>
          <option value="宋体">宋体</option>
        </select>
      </div>
      <div class="caption-flyout__row">
        <label>字号</label>
        <select v-model="drafts.captionSize" @change="emit('apply-caption-style')">
          <option value="">默认（五号）</option>
          <option value="9pt">小五 9pt</option>
          <option value="10.5pt">五号 10.5pt</option>
          <option value="12pt">小四 12pt</option>
          <option value="14pt">四号 14pt</option>
        </select>
      </div>
      <div class="caption-flyout__row">
        <label>样式</label>
        <button type="button" class="object-caption-toggle" :class="{ 'is-active': drafts.captionBold }" title="题注加粗" @click="toggleBold">B</button>
        <button type="button" class="object-caption-toggle object-caption-toggle--italic" :class="{ 'is-active': drafts.captionItalic }" title="题注斜体" @click="toggleItalic">I</button>
      </div>
      <div class="caption-flyout__row caption-flyout__row--text">
        <label>文字</label>
        <textarea v-model="drafts.captionDraft" rows="3" placeholder="输入题注文字" aria-label="图片题注文字" />
      </div>
      <button class="object-panel-action object-panel-action--primary caption-flyout__apply" type="button" @click="emit('apply-caption')">应用题注</button>
    </div>
  </Teleport>
</template>

<style scoped>
.object-form-hint {
  margin: 6px 0 0;
  font-size: 11px;
  color: var(--color-text-placeholder);
  line-height: 1.5;
}

.object-align-group {
  display: flex;
}

.object-align-group > * + * {
  margin-left: 6px;
}

.object-align-group button {
  flex: 1;
  padding: 7px 0;
  font-size: 12px;
  color: var(--color-text-regular);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.object-align-group button:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
}

.object-align-group button.is-active {
  color: var(--color-primary);
  background: var(--color-primary-light);
  border-color: var(--color-primary);
  font-weight: 600;
}

.object-properties-panel {
  max-height: calc(100vh - 16px);
  overflow-y: auto;
  box-sizing: border-box;
  color: var(--color-text-primary);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
}

.object-properties-panel__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  border-bottom: 1px solid var(--color-border);
}

.object-properties-panel__close {
  width: 28px;
  height: 28px;
  color: var(--color-text-secondary);
  background: transparent;
  border: 0;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.object-properties-panel__section {
  padding: 12px 14px;
  border-bottom: 1px solid var(--color-border-light);
}

.object-properties-panel__section:last-child {
  border-bottom: 0;
}

.object-properties-panel__title {
  font-size: 13px;
  font-weight: 600;
}

.object-form-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.object-form-row > * {
  margin-right: 6px;
}

.object-properties-panel textarea {
  box-sizing: border-box;
  padding: 6px 8px;
  color: var(--color-text-primary);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
}

.object-form-row input {
  width: 62px;
}

.object-properties-panel textarea {
  width: 100%;
  resize: vertical;
}

.object-checkbox {
  display: inline-flex;
  align-items: center;
  font-size: 12px;
}

.object-checkbox input {
  margin-right: 4px;
}

.caption-switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.caption-switch {
  --el-switch-on-color: var(--color-primary);
}

.caption-flyout {
  box-sizing: border-box;
  padding: 10px 12px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
}

.caption-flyout__header {
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.caption-flyout__row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.caption-flyout__row > label {
  width: 56px;
  flex-shrink: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.caption-flyout__row > select {
  flex: 1;
  box-sizing: border-box;
  min-height: 28px;
  padding: 0 6px;
  color: var(--color-text-primary);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
}

.caption-flyout__row--text {
  align-items: flex-start;
}

.caption-flyout__row--text > label {
  margin-top: 6px;
}

.caption-flyout__row--text > textarea {
  flex: 1;
  box-sizing: border-box;
  padding: 6px 8px;
  color: var(--color-text-primary);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  resize: vertical;
}

.caption-flyout__row > .caption-switch {
  margin-left: auto;
}

.caption-flyout__apply {
  width: 100%;
  margin: 2px 0 0;
}

.object-caption-preview {
  color: var(--color-primary);
  font-size: 12px;
}

.object-caption-toggle {
  width: 26px;
  height: 26px;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-regular);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.object-caption-toggle--italic {
  font-family: Georgia, serif;
  font-style: italic;
}

.object-caption-toggle:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
}

.object-caption-toggle.is-active {
  color: var(--color-primary);
  background: var(--color-primary-light);
  border-color: var(--color-primary);
}

.object-panel-actions {
  margin-top: 10px;
}

.object-panel-action {
  min-height: 30px;
  margin-right: 6px;
  padding: 0 10px;
  color: var(--color-text-primary);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.object-panel-action--primary {
  color: #fff;
  background: var(--color-primary);
  border-color: var(--color-primary);
}
</style>
