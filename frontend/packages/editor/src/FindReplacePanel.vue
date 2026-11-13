<template>
  <transition name="fr-slide">
    <div v-if="isActive" class="find-replace-panel" @keydown="handleKeyDown">
      <!-- Row 1: Find -->
      <div class="fr-row">
        <el-input ref="searchInputRef" v-model="searchTerm" placeholder="查找内容..." size="default" clearable class="fr-input" @input="onSearchInput" />
        <span class="fr-count" :class="{ 'fr-no-match': matches.length === 0 && searchTerm && searchTerm.length > 0 }">
          <template v-if="searchTerm && searchTerm.length > 0"> {{ currentMatchIndex >= 0 ? currentMatchIndex + 1 : 0 }}/{{ matches.length }} </template>
        </span>
        <el-button-group class="fr-nav-btns">
          <el-button :disabled="matches.length === 0" @click="navigatePrev" title="上一个">
            <el-icon><ArrowUp /></el-icon>
          </el-button>
          <el-button :disabled="matches.length === 0" @click="navigateNext" title="下一个 (Enter)">
            <el-icon><ArrowDown /></el-icon>
          </el-button>
        </el-button-group>
        <button class="fr-tool-btn fr-close-btn" title="关闭 (Esc)" @click="closePanel">
          <el-icon><Close /></el-icon>
        </button>
      </div>

      <!-- Row 2: Match options（匹配开关/范围/替换开关独立成行，输入行只留导航与关闭） -->
      <div class="fr-row fr-options-row">
        <button class="fr-tool-btn" :class="{ active: caseSensitive }" title="区分大小写" @click="caseSensitive = !caseSensitive">Aa</button>
        <button class="fr-tool-btn" :class="{ active: wholeWord }" title="全字匹配" @click="toggleWholeWord">W</button>
        <button class="fr-tool-btn" :class="{ active: useRegex }" title="正则表达式（替换支持 $1 捕获组）" @click="toggleRegex">.*</button>
        <el-select v-model="scope" size="small" class="fr-scope" title="查找范围" @change="onScopeChange">
          <el-option label="整篇" value="all" />
          <el-option label="选区" value="selection" />
        </el-select>
        <button class="fr-tool-btn" :class="{ active: showReplace }" title="替换 (Ctrl+H)" @click="showReplace = !showReplace">
          <el-icon><ArrowRight /></el-icon>
        </button>
      </div>

      <!-- Row 2: Replace (expandable) -->
      <div v-if="showReplace" class="fr-row fr-replace-row">
        <el-input v-model="replaceTerm" placeholder="替换为..." size="default" clearable class="fr-input" />
        <el-button :disabled="currentMatchIndex < 0 || readonly" @click="doReplaceCurrent">替换</el-button>
        <el-button :disabled="matches.length === 0 || readonly" @click="doReplaceAll">全部替换</el-button>
      </div>
    </div>
  </transition>
</template>

<script setup lang="ts">
import { ref, watch, nextTick } from 'vue'
import { ArrowUp, ArrowDown, ArrowRight, Close } from '@element-plus/icons-vue'

const props = defineProps<{
  isActive: boolean
  matches: any[]
  currentMatchIndex: number
  readonly?: boolean
}>()

const emit = defineEmits<{
  (e: 'search'): void
  (e: 'navigate', direction: 'prev' | 'next'): void
  (e: 'replace'): void
  (e: 'replaceAll'): void
  (e: 'toggle'): void
}>()

const searchInputRef = ref<InstanceType<(typeof import('element-plus'))['ElInput']>>()
const searchTerm = defineModel<string>('searchTerm')
const replaceTerm = defineModel<string>('replaceTerm')
const caseSensitive = defineModel<boolean>('caseSensitive')
const showReplace = defineModel<boolean>('showReplace')
const useRegex = defineModel<boolean>('useRegex')
const wholeWord = defineModel<boolean>('wholeWord')
const scope = defineModel<'all' | 'selection'>('scope')

function toggleRegex() {
  useRegex.value = !useRegex.value
  emit('search')
}

function toggleWholeWord() {
  wholeWord.value = !wholeWord.value
  emit('search')
}

function onScopeChange() {
  emit('search')
}

watch(
  () => props.isActive,
  v => {
    if (v) {
      nextTick(() => {
        searchInputRef.value?.focus()
      })
    }
  },
)

function onSearchInput() {
  emit('search')
}

function navigatePrev() {
  emit('navigate', 'prev')
}

function navigateNext() {
  emit('navigate', 'next')
}

function doReplaceCurrent() {
  emit('replace')
}

function doReplaceAll() {
  emit('replaceAll')
}

function closePanel() {
  emit('toggle')
}

function handleKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.preventDefault()
    e.stopPropagation()
    closePanel()
    return
  }
  if (e.key === 'Enter' && !e.shiftKey) {
    // Enter 跳下一个；不拦截 Shift+Enter（浏览器环境 Shift 组合键
    // 常与浏览器/扩展冲突，跳上一个走面板按钮）
    e.preventDefault()
    navigateNext()
    return
  }
}
</script>

<script lang="ts">
export default { name: 'FindReplacePanel' }
</script>

<style scoped>
.find-replace-panel {
  position: absolute;
  top: 8px;
  right: 16px;
  z-index: 20;
  background: var(--color-surface, #fff);
  border: 1px solid var(--color-border, #e0e0e0);
  border-radius: 8px;
  box-shadow:
    0 4px 16px rgba(0, 0, 0, 0.1),
    0 1px 4px rgba(0, 0, 0, 0.06);
  padding: 8px 10px;
  width: 440px;
  display: flex;
  flex-direction: column;
}

.find-replace-panel > * + * {
  margin-top: 6px;
}

.fr-row {
  display: flex;
  align-items: center;
}

.fr-row > * + * {
  margin-left: 6px;
}

.fr-input {
  flex: 1;
  min-width: 0;
}

.fr-input :deep(.el-input__wrapper) {
  font-size: 13px;
}

.fr-count {
  font-size: 12px;
  color: var(--color-text-secondary, #999);
  min-width: 48px;
  text-align: center;
  white-space: nowrap;
  flex-shrink: 0;
}

.fr-no-match {
  color: var(--color-error, #f56c6c);
}

.fr-nav-btns {
  flex-shrink: 0;
}

.fr-nav-btns :deep(.el-button) {
  padding: 5px 8px;
}

.fr-tool-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: none;
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-secondary, #999);
  transition: all 0.15s;
  flex-shrink: 0;
}

.fr-tool-btn:hover {
  color: var(--color-text-primary, #333);
  background: var(--color-bg, #f5f5f5);
}

.fr-tool-btn.active {
  color: var(--color-primary, #409eff);
  background: var(--color-primary-light, #ecf5ff);
  border-color: var(--color-primary, #409eff);
}

.fr-scope {
  width: 72px;
  flex-shrink: 0;
}

.fr-scope :deep(.el-select__wrapper) {
  font-size: 12px;
  min-height: 24px;
  padding: 0 6px;
}

.fr-close-btn {
  margin-left: auto;
}

.fr-replace-row {
  padding-top: 4px;
  border-top: 1px solid var(--color-border-light, #f0f0f0);
}

.fr-replace-row .el-button {
  font-size: 13px;
  padding: 6px 12px;
}

/* Transition */
.fr-slide-enter-active,
.fr-slide-leave-active {
  transition:
    opacity 0.15s ease,
    transform 0.15s ease;
}

.fr-slide-enter-from,
.fr-slide-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}
</style>
