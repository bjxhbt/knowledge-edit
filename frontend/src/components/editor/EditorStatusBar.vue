<template>
  <div class="status-bar">
    <span class="status-item title-item" :title="title">
      <span class="label">标题：</span>
      <span class="value">{{ title || '未命名文档' }}</span>
    </span>
    <el-divider direction="vertical" />
    <span class="status-item"
      >字数 <b>{{ wordCount }}</b></span
    >
    <el-divider direction="vertical" />
    <span class="status-item"
      >段落 <b>{{ paragraphCount }}</b></span
    >
    <template v-if="selectedCount">
      <el-divider direction="vertical" />
      <span class="status-item selected-status"
        >选中 <b>{{ selectedCount }}/{{ totalCount }}</b> 字</span
      >
    </template>
    <template v-if="layoutStats">
      <el-divider direction="vertical" />
      <span class="status-item page-status"
        >第 <b>{{ layoutStats.visiblePage ?? layoutStats.currentPage }}/{{ layoutStats.pageCount }}</b> 页</span
      >
      <el-divider direction="vertical" />
      <span class="status-item"
        >行数 <b>{{ layoutStats.lineCount }}</b></span
      >
    </template>
    <el-divider direction="vertical" />
    <span class="status-item save-status" :class="saveStatus.type">
      <span class="dot" />
      {{ saveStatus.text || '就绪' }}
    </span>
    <div class="spacer" />
    <el-button link size="small" @click="$emit('show-shortcut')" class="shortcut-btn" title="显示快捷键提示">快捷键?</el-button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { PaginationStats } from '../../extensions/paginationEngine'

interface SaveStatus {
  type: 'idle' | 'dirty' | 'saving' | 'saved' | 'error'
  text: string
}

const props = defineProps<{
  title: string
  contentHtml: string
  saveStatus: SaveStatus
  layoutStats?: PaginationStats
  selectedCount?: number
  totalCount?: number
}>()

defineEmits<{
  (e: 'show-shortcut'): void
}>()

const wordCount = computed(() => {
  const tmp = document.createElement('div')
  tmp.innerHTML = props.contentHtml || ''
  const text = (tmp.textContent || '').replace(/\s/g, '')
  return text.length
})

const paragraphCount = computed(() => {
  const tmp = document.createElement('div')
  tmp.innerHTML = props.contentHtml || ''
  return tmp.querySelectorAll('p, h1, h2, h3, li').length
})
</script>

<style scoped>
.status-bar {
  height: 28px;
  background: var(--color-surface);
  border-top: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  padding: 0 var(--space-3);
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  flex-shrink: 0;
  line-height: 1;
}

.status-bar > * + * {
  margin-left: var(--space-2);
}

.status-item {
  display: flex;
  align-items: center;
  white-space: nowrap;
}

.status-item > * + * {
  margin-left: 4px;
}

.status-item b {
  color: var(--color-text-primary);
  font-weight: 600;
}

.title-item {
  max-width: 280px;
  overflow: hidden;
}

.title-item .value {
  color: var(--color-text-primary);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 220px;
  display: inline-block;
}

.save-status {
  display: flex;
  align-items: center;
}

.save-status > * + * {
  margin-left: 6px;
}

.save-status .dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.save-status.saved {
  color: var(--color-success-text);
}
.save-status.saving {
  color: var(--color-info-text);
}
.save-status.dirty {
  color: var(--color-warning-text);
}
.save-status.error {
  color: var(--color-danger-text);
}
.save-status.idle {
  color: var(--color-text-placeholder);
}

.spacer {
  flex: 1;
}

.shortcut-btn {
  font-size: var(--font-size-xs);
}
</style>
