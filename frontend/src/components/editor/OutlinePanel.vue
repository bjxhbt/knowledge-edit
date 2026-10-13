<template>
  <aside class="outline-panel" :class="{ collapsed: !visible }">
    <div v-if="visible" class="outline-inner">
      <div class="outline-header">
        <span class="outline-title">文档大纲</span>
        <div class="outline-header-actions">
          <el-button link size="small" @click="$emit('toggle')" title="隐藏大纲 Ctrl+\">
            <span class="close-x">×</span>
          </el-button>
        </div>
      </div>
      <div class="outline-body">
        <div v-if="headings.length === 0" class="outline-empty">
          暂无标题
          <br />
          <span class="hint">光标停在段落上，按 <kbd>Alt+1~5</kbd> 设置标题级别，<kbd>Alt+0</kbd> 恢复正文</span>
        </div>
        <ul v-else class="outline-list">
          <li v-for="(h, idx) in headings" :key="idx" ref="itemRefs" :class="['outline-item', `level-${h.level}`, { 'is-active': idx === activeIndex }]" @click="jump(idx)" :title="h.numbering + h.text">
            <span class="outline-number">{{ h.numbering }}</span>
            <span class="outline-text">{{ h.text || '(空标题)' }}</span>
          </li>
        </ul>
      </div>
      <slot />
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { formatNumber, DEFAULT_NUMBERING, numberingConfigFromRules, type NumberingConfig } from '../WangEditor/headingNumbering'
import type { FormatStyleRules } from '../../api/modules/formatTemplate'

interface Heading {
  level: 1 | 2 | 3 | 4 | 5
  text: string
  numbering: string
}

const props = withDefaults(
  defineProps<{
    contentHtml: string
    visible: boolean
    numberingMode: 'restart' | 'continue'
    formatRules?: FormatStyleRules
    /** scroll-spy 当前节下标（-1 表示尚无高亮，如文档开头第一个标题之前） */
    activeIndex?: number
  }>(),
  { activeIndex: -1 },
)

const emit = defineEmits<{
  (e: 'toggle'): void
  (e: 'jump', index: number): void
}>()

const itemRefs = ref<HTMLElement[]>([])

// 当前节切换时保持高亮项在大纲面板可视区内（面板自身可滚动）
watch(
  () => props.activeIndex,
  index => {
    if (index < 0) return
    nextTick(() => {
      itemRefs.value[index]?.scrollIntoView({ block: 'nearest' })
    })
  },
)

const headings = computed<Heading[]>(() => {
  const html = props.contentHtml || ''
  if (!html) return []
  const tmp = document.createElement('div')
  tmp.innerHTML = html
  const nodes = tmp.querySelectorAll('h1, h2, h3, h4, h5')
  const list: Heading[] = []
  const restart = props.numberingMode !== 'continue'

  // 编号格式与正文 CSS/导出/打印同一份推导（numberingConfigFromRules）
  const config: NumberingConfig = numberingConfigFromRules(props.formatRules)

  // Auto-numbering counters
  let h2 = 0,
    h3 = 0,
    h4 = 0,
    h5 = 0

  nodes.forEach(n => {
    const level = Number(n.tagName[1]) as 1 | 2 | 3 | 4 | 5
    const text = (n.textContent || '').trim()
    let numbering = ''

    if (level === 1) {
      numbering = ''
    } else if (level === 2) {
      h2++
      if (restart) {
        h3 = 0
        h4 = 0
        h5 = 0
      }
      numbering = formatNumber(config[2] ?? DEFAULT_NUMBERING[2] ?? 'none', h2)
    } else if (level === 3) {
      h3++
      if (restart) {
        h4 = 0
        h5 = 0
      }
      numbering = formatNumber(config[3] ?? DEFAULT_NUMBERING[3] ?? 'none', h3)
    } else if (level === 4) {
      h4++
      if (restart) {
        h5 = 0
      }
      numbering = formatNumber(config[4] ?? DEFAULT_NUMBERING[4] ?? 'none', h4)
    } else if (level === 5) {
      h5++
      numbering = formatNumber(config[5] ?? DEFAULT_NUMBERING[5] ?? 'none', h5)
    }

    list.push({ level, text, numbering })
  })
  return list
})

function jump(idx: number) {
  // 定位交给父级（编辑器实例）处理：面板内查不到编辑器 DOM，
  // 旧实现查询 [data-slate-editor]（Slate 时代选择器）在 Tiptap 编辑器上静默失效
  emit('jump', idx)
}
</script>

<style scoped>
.outline-panel {
  flex-shrink: 0;
  background: var(--color-surface);
  border-right: 1px solid var(--color-border);
  overflow: hidden;
  transition: width var(--transition-base);
  width: 220px;
}

.outline-panel.collapsed {
  width: 0;
  border-right: 0;
}

.outline-inner {
  width: 220px;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.outline-header {
  height: 40px;
  padding: 0 var(--space-3);
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.outline-header-actions {
  display: flex;
  align-items: center;
}

.outline-header-actions > * + * {
  margin-left: 4px;
}

.numbering-switch {
  --el-switch-on-color: var(--color-primary);
  --el-switch-off-color: var(--color-text-placeholder);
}

.numbering-switch :deep(.el-switch__inner) {
  font-size: 11px;
}

.outline-title {
  font-size: var(--font-size-sm);
  font-weight: 600;
  color: var(--color-text-primary);
}

.close-x {
  font-size: 18px;
  line-height: 1;
  color: var(--color-text-secondary);
}

.outline-body {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-2) 0;
  min-height: 80px;
}

.outline-empty {
  padding: var(--space-6) var(--space-3);
  text-align: center;
  color: var(--color-text-placeholder);
  font-size: var(--font-size-sm);
  line-height: 1.8;
}

.outline-empty .hint {
  display: inline-block;
  margin-top: var(--space-2);
  font-size: var(--font-size-xs);
  line-height: 1.6;
}

.outline-empty kbd {
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 1px 5px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
}

.outline-list {
  list-style: none;
  padding: 0;
  margin: 0;
}

.outline-item {
  padding: 6px var(--space-3);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  cursor: pointer;
  border-left: 3px solid transparent;
  transition: all var(--transition-fast);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  display: flex;
  align-items: baseline;
}

.outline-item > * + * {
  margin-left: 2px;
}

.outline-item:hover {
  background: var(--color-primary-lighter);
  color: var(--color-primary);
  border-left-color: var(--color-primary);
}

/* scroll-spy 当前节：与 hover 区分开（常驻主色高亮） */
.outline-item.is-active {
  background: var(--color-primary-lighter);
  color: var(--color-primary);
  border-left-color: var(--color-primary);
  font-weight: 600;
}

.outline-item.is-active .outline-text {
  color: var(--color-primary);
}

/* ── 正文标题 h1 ── */
.outline-item.level-1 {
  padding-left: 12px;
  font-weight: 700;
  font-size: 13px;
  color: var(--color-text-primary);
  border-left-color: var(--color-primary);
}

/* ── 一级标题 h2 ── */
.outline-item.level-2 {
  padding-left: 20px;
  font-weight: 600;
  color: var(--color-text-primary);
}

/* ── 二级标题 h3 ── */
.outline-item.level-3 {
  padding-left: 32px;
  font-weight: normal;
}

/* ── 三级标题 h4 ── */
.outline-item.level-4 {
  padding-left: 44px;
  font-size: var(--font-size-xs);
  font-weight: normal;
  color: var(--color-text-regular);
}

/* ── 四级标题 h5 ── */
.outline-item.level-5 {
  padding-left: 56px;
  font-size: var(--font-size-xs);
  font-weight: normal;
  color: var(--color-text-regular);
}

.outline-number {
  flex-shrink: 0;
  color: var(--color-primary);
  font-weight: 600;
  font-size: 12px;
  min-width: 0;
}

.outline-text {
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

/* ── Slot area below outline ── */
.outline-inner > :deep(*) {
  flex-shrink: 0;
}

/* 窄窗口（<1600）：收窄大纲栏，为正文让出 A4 完整宽度 */
@media (max-width: 1599px) {
  .outline-panel {
    width: 184px;
  }

  .outline-inner {
    width: 184px;
  }
}
</style>
