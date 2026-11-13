<template>
  <transition name="fade">
    <div v-if="visible" class="shortcut-hint" :class="{ dim }" @mouseenter="onEnter" @mouseleave="onLeave">
      <div class="hint-header">
        <span>快捷键</span>
        <el-button link size="small" @click="close">
          <span class="close-x">×</span>
        </el-button>
      </div>
      <ul class="hint-list">
        <li><kbd>Ctrl</kbd><span class="plus">+</span><kbd>S</kbd><span class="desc">保存</span></li>
        <li><kbd>Alt</kbd><span class="plus">+</span><kbd>1</kbd><span class="desc">正文标题</span></li>
        <li><kbd>Alt</kbd><span class="plus">+</span><kbd>2</kbd><span class="desc">一级标题</span></li>
        <li><kbd>Alt</kbd><span class="plus">+</span><kbd>3</kbd><span class="desc">二级标题</span></li>
        <li><kbd>Alt</kbd><span class="plus">+</span><kbd>4</kbd><span class="desc">三级标题</span></li>
        <li><kbd>Alt</kbd><span class="plus">+</span><kbd>5</kbd><span class="desc">四级标题</span></li>
        <li><kbd>Alt</kbd><span class="plus">+</span><kbd>0</kbd><span class="desc">正文</span></li>
        <li><kbd>Ctrl</kbd><span class="plus">+</span><kbd>\</kbd><span class="desc">大纲</span></li>
        <li><kbd>Ctrl</kbd><span class="plus">+</span><kbd>.</kbd><span class="desc">助手</span></li>
        <li><kbd>Ctrl</kbd><span class="plus">+</span><kbd>H</kbd><span class="desc">查找替换</span></li>
      </ul>
      <div class="hint-note">提示：Alt+数字可快速切换段落 / 标题级别</div>
    </div>
  </transition>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'

const props = defineProps<{
  visible: boolean
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
}>()

const dim = ref(false)
let dimTimer: ReturnType<typeof setTimeout> | null = null

function startDimTimer() {
  if (dimTimer) clearTimeout(dimTimer)
  dim.value = false
  dimTimer = setTimeout(() => {
    dim.value = true
  }, 5000)
}

function onEnter() {
  if (dimTimer) clearTimeout(dimTimer)
  dim.value = false
}

function onLeave() {
  if (props.visible) startDimTimer()
}

function close() {
  emit('update:visible', false)
}

onMounted(() => {
  if (props.visible) startDimTimer()
})

onBeforeUnmount(() => {
  if (dimTimer) clearTimeout(dimTimer)
})

watch(
  () => props.visible,
  v => {
    if (v) startDimTimer()
    else if (dimTimer) clearTimeout(dimTimer)
  },
)
</script>

<style scoped>
.shortcut-hint {
  position: fixed;
  right: 24px;
  bottom: 52px;
  width: 210px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-md);
  padding: var(--space-3);
  z-index: 9;
  font-size: var(--font-size-xs);
  opacity: 1;
  transition: opacity 500ms ease;
}

.shortcut-hint.dim {
  opacity: 0.35;
}

.shortcut-hint:hover {
  opacity: 1 !important;
}

.hint-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-2);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--color-border-light);
  font-weight: 600;
  color: var(--color-text-primary);
}

.close-x {
  font-size: 16px;
  line-height: 1;
  color: var(--color-text-secondary);
}

.hint-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
}

.hint-list > * + * {
  margin-top: 6px;
}

.hint-list li {
  display: flex;
  align-items: center;
  color: var(--color-text-secondary);
}

.hint-list li > * + * {
  margin-left: 4px;
}

.hint-list .plus {
  color: var(--color-text-placeholder);
  font-size: 11px;
  margin: 0 1px;
}

.hint-list .desc {
  margin-left: auto;
  color: var(--color-text-secondary);
}

.hint-note {
  margin-top: var(--space-2);
  padding-top: var(--space-2);
  border-top: 1px dashed var(--color-border-light);
  font-size: 11px;
  color: var(--color-text-placeholder);
  line-height: 1.5;
}

kbd {
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 2px 6px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  box-shadow: 0 1px 0 var(--color-border);
  line-height: 1;
  min-width: 28px;
  text-align: center;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
