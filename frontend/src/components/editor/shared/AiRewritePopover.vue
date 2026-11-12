<template>
  <Teleport to="body">
    <div v-if="visible" ref="popoverRef" class="ai-rewrite-popover" :style="positionStyle">
      <!-- Header -->
      <div class="arp-header">
        <span class="arp-title">AI 局部改写</span>
        <button class="arp-close" @click="$emit('close')" title="关闭 (Esc)">×</button>
      </div>

      <div class="arp-tip">建议仅框选正文段落，避免选中标题以确保格式完整</div>

      <!-- Quick prompts -->
      <div class="arp-quick">
        <button v-for="item in QUICK_PROMPTS" :key="item.text" class="arp-chip" :class="{ active: instruction.includes(item.text) }" :disabled="state === 'streaming'" @click="insertPrompt(item.text)">
          {{ item.label }}
        </button>
      </div>

      <!-- Instruction input -->
      <el-input ref="inputRef" v-model="instruction" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }" :disabled="state === 'streaming'" placeholder="输入改写要求..." class="arp-input" @keydown.enter.ctrl="handleSubmit" />

      <!-- Submit / Streaming / Result -->
      <div class="arp-body">
        <!-- Prompting state: submit button -->
        <div v-if="state === 'prompting'" class="arp-actions">
          <el-button type="primary" :disabled="!instruction.trim()" @click="handleSubmit">开始改写</el-button>
        </div>

        <!-- Streaming state -->
        <div v-if="state === 'streaming'" class="arp-streaming">
          <div class="arp-streaming-header">
            <el-icon class="is-loading"><Loading /></el-icon>
            <span>AI 正在改写...</span>
          </div>
          <div class="arp-result-preview">{{ streamedContent || '​' }}</div>
        </div>

        <!-- Done state: result + action buttons -->
        <div v-if="state === 'done'" class="arp-done">
          <div class="arp-result-preview">{{ streamedContent }}</div>
          <div class="arp-done-actions">
            <el-button size="small" plain @click="handleRetry">重写</el-button>
            <el-button size="small" plain @click="handleContinue">续写</el-button>
            <el-button size="small" plain class="arp-btn-discard" @click="handleDiscard">弃用</el-button>
            <el-button size="small" @click="handleInsert">插入</el-button>
            <el-button size="small" type="primary" @click="handleReplace">替换</el-button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import { localRewriteStream } from '../../../api/modules/aiChat'

type RewriteState = 'prompting' | 'streaming' | 'done'

const QUICK_PROMPTS = [
  { label: '精简', text: '精简冗余表述，保留核心要点' },
  { label: '更正式', text: '将语气调整得更加正式、书面化' },
  { label: '扩充', text: '在现有基础上扩充细节和论据' },
  { label: '润色', text: '润色语言表达，使行文更加流畅' },
]

const props = defineProps<{
  visible: boolean
  selectedText: string
  anchorRect: DOMRect | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'replace', text: string): void
  (e: 'insert', text: string): void
}>()

const popoverRef = ref<HTMLElement>()
const inputRef = ref<InstanceType<(typeof import('element-plus'))['ElInput']>>()
const instruction = ref('')
const state = ref<RewriteState>('prompting')
const streamedContent = ref('')
let abortController: AbortController | null = null

const positionStyle = computed(() => {
  if (!props.anchorRect) return { display: 'none' as const }
  const rect = props.anchorRect
  const popoverWidth = 380
  const popoverHeight = 420
  // 根级视口缩放（小屏 <html> zoom）会把 fixed 定位坐标再乘一次：
  // 视觉坐标（选区 rect）写入 left/top 前除以 zoom，否则浮层错位
  const zoom = Number(document.documentElement?.style?.zoom) || 1

  const spaceBelow = window.innerHeight - rect.bottom
  const spaceAbove = rect.top

  let top: number
  if (spaceBelow >= popoverHeight || spaceBelow >= spaceAbove) {
    top = rect.bottom + 8
  } else {
    top = rect.top - popoverHeight - 8
  }

  let left = rect.left + rect.width / 2 - popoverWidth / 2
  left = Math.max(12, Math.min(left, window.innerWidth - popoverWidth - 12))

  return {
    position: 'fixed' as const,
    top: `${top / zoom}px`,
    left: `${left / zoom}px`,
    width: `${popoverWidth}px`,
    zIndex: 9000,
  }
})

// ---- Escape key ----
function handleKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape' && props.visible) {
    e.preventDefault()
    e.stopPropagation()
    abortController?.abort()
    emit('close')
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeyDown, true)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeyDown, true)
  abortController?.abort()
})

// ---- Watch visibility ----
watch(
  () => props.visible,
  v => {
    if (v) {
      state.value = 'prompting'
      instruction.value = ''
      streamedContent.value = ''
      nextTick(() => {
        inputRef.value?.focus()
      })
    } else {
      abortController?.abort()
      abortController = null
    }
  },
)

function insertPrompt(text: string) {
  if (instruction.value.includes(text)) return
  instruction.value = instruction.value ? instruction.value + '；' + text : text
}

async function handleSubmit() {
  if (!instruction.value.trim() || !props.selectedText.trim()) return

  state.value = 'streaming'
  streamedContent.value = ''

  abortController?.abort()
  abortController = new AbortController()

  try {
    const response = await localRewriteStream({
      selected_text: props.selectedText,
      instruction: instruction.value,
      signal: abortController.signal,
    })

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()
    if (!reader) return

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      const text = decoder.decode(value)
      const lines = text.split('\n')
      for (const line of lines) {
        if (line.startsWith('data: ') && line !== 'data: [DONE]') {
          try {
            const parsed = JSON.parse(line.slice(6))
            const chunk = parsed?.choices?.[0]?.delta?.content || ''
            if (chunk) streamedContent.value += chunk
          } catch {
            // skip malformed chunks
          }
        }
      }
    }

    state.value = 'done'
  } catch (e: any) {
    if (e?.name !== 'AbortError') {
      ElMessage.error('改写失败，请检查 AI 服务后重试')
      state.value = 'prompting'
    }
  }
}

function handleRetry() {
  handleSubmit()
}

async function handleContinue() {
  if (!streamedContent.value || !instruction.value.trim()) return

  state.value = 'streaming'

  abortController?.abort()
  abortController = new AbortController()

  try {
    const response = await localRewriteStream({
      selected_text: streamedContent.value,
      instruction: instruction.value,
      mode: 'continue',
      signal: abortController.signal,
    })

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()
    if (!reader) return

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      const text = decoder.decode(value)
      const lines = text.split('\n')
      for (const line of lines) {
        if (line.startsWith('data: ') && line !== 'data: [DONE]') {
          try {
            const parsed = JSON.parse(line.slice(6))
            const chunk = parsed?.choices?.[0]?.delta?.content || ''
            if (chunk) streamedContent.value += chunk
          } catch {
            // skip malformed chunks
          }
        }
      }
    }

    state.value = 'done'
  } catch (e: any) {
    if (e?.name !== 'AbortError') {
      ElMessage.error('续写失败，请重试')
      state.value = 'done'
    }
  }
}

function handleDiscard() {
  abortController?.abort()
  emit('close')
}

function handleInsert() {
  // Compress runs of blank lines (the model often emits \n\n\n between
  // paragraphs) so the editor doesn't render stray empty paragraphs.
  const cleaned = streamedContent.value.replace(/\n{3,}/g, '\n\n').trim()
  emit('insert', cleaned)
  emit('close')
}

function handleReplace() {
  emit('replace', streamedContent.value)
  emit('close')
}
</script>

<style scoped>
.ai-rewrite-popover {
  background: var(--color-surface, #fff);
  border: 1px solid var(--color-border, #e0e0e0);
  border-radius: 12px;
  box-shadow:
    0 6px 24px rgba(0, 0, 0, 0.12),
    0 2px 8px rgba(0, 0, 0, 0.06);
  display: flex;
  flex-direction: column;
  max-height: 480px;
  overflow: hidden;
}

.arp-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px 8px;
  flex-shrink: 0;
}

.arp-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary, #1a1a1a);
}

.arp-close {
  background: none;
  border: none;
  font-size: 18px;
  cursor: pointer;
  color: var(--color-text-secondary, #999);
  padding: 0 4px;
  line-height: 1;
}

.arp-close:hover {
  color: var(--color-text-primary, #1a1a1a);
}

.arp-tip {
  padding: 0 16px 6px;
  font-size: 12px;
  color: var(--color-text-secondary, #999);
}

.arp-quick {
  display: flex;
  flex-wrap: wrap;
  padding: 0 16px 8px;
  flex-shrink: 0;
}

.arp-quick > * + * {
  margin-left: 6px;
}

.arp-chip {
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 14px;
  border: 1px solid var(--color-border, #e0e0e0);
  background: var(--color-surface, #fff);
  color: var(--color-text-secondary, #666);
  cursor: pointer;
  transition: all 0.15s;
}

.arp-chip:hover:not(:disabled) {
  border-color: var(--color-primary, #409eff);
  color: var(--color-primary, #409eff);
}

.arp-chip.active {
  background: var(--color-primary-light, #ecf5ff);
  border-color: var(--color-primary, #409eff);
  color: var(--color-primary, #409eff);
}

.arp-chip:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.arp-input {
  padding: 0 16px 8px;
  flex-shrink: 0;
}

.arp-body {
  padding: 0 16px 12px;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.arp-actions {
  display: flex;
  justify-content: flex-end;
}

.arp-streaming {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.arp-streaming-header {
  display: flex;
  align-items: center;
  font-size: 13px;
  color: var(--color-text-secondary, #999);
  margin-bottom: 8px;
  flex-shrink: 0;
}

.arp-streaming-header > * + * {
  margin-left: 6px;
}

.arp-result-preview {
  flex: 1;
  font-size: 13px;
  line-height: 1.6;
  color: var(--color-text-primary, #1a1a1a);
  background: var(--color-bg, #f5f5f5);
  border-radius: 6px;
  padding: 10px 12px;
  overflow-y: auto;
  white-space: pre-wrap;
  min-height: 60px;
  max-height: 200px;
}

.arp-done {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.arp-done-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 10px;
  flex-shrink: 0;
  flex-wrap: wrap;
}

.arp-done-actions > * + * {
  margin-left: 6px;
}

.arp-btn-discard {
  color: var(--color-text-secondary, #999);
}
</style>
