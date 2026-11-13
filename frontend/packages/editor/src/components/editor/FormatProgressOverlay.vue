<template>
  <Teleport to="body">
    <Transition name="fp-fade">
      <div v-if="visible" class="fp-overlay" role="status" aria-label="正在排版">
        <div class="fp-card">
          <div class="fp-ring">
            <svg viewBox="0 0 120 120" class="fp-svg">
              <circle class="fp-ring-bg" cx="60" cy="60" r="52" />
              <circle class="fp-ring-fg" :class="{ done }" :style="ringStyle" cx="60" cy="60" r="52" />
            </svg>
            <Transition name="fp-pop">
              <svg v-if="done" class="fp-check" viewBox="0 0 52 52">
                <path d="M14 27l8 8 16-17" />
              </svg>
            </Transition>
            <span v-if="!done" class="fp-percent">{{ percentText }}</span>
          </div>
          <div class="fp-title">{{ done ? '排版成功' : '正在排版…' }}</div>
          <div class="fp-sub">
            <template v-if="done">版式已应用到全文</template>
            <template v-else>预计约 {{ estimateSec }} 秒 · 已用时 {{ elapsedText }} 秒</template>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
/**
 * 一键排版进度遮罩：排版期间阻挡交互并给用户确定的时间预期。
 * 进度为「时间预估型」：按文档字数估总时长（实测约 0.22ms/字），进度随
 * 已用时间平滑推进、未完成前封顶 92%；编辑器布局静默（layout-settled）
 * 或超时后由父组件置 done，圆环转满、中心打勾播放成功动效后自动关闭。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps<{
  visible: boolean
  done: boolean
  startedAt: number
  estimateMs: number
}>()

const emit = defineEmits<{
  (e: 'finished'): void
}>()

const RADIUS = 52
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

const elapsedMs = ref(0)
let rafHandle: number | null = null
let finishTimer: ReturnType<typeof setTimeout> | null = null

const tick = () => {
  elapsedMs.value = Math.max(0, Date.now() - props.startedAt)
  rafHandle = requestAnimationFrame(tick)
}

watch(
  () => props.visible,
  v => {
    if (rafHandle !== null) cancelAnimationFrame(rafHandle)
    rafHandle = null
    if (finishTimer) clearTimeout(finishTimer)
    finishTimer = null
    if (v) {
      elapsedMs.value = 0
      rafHandle = requestAnimationFrame(tick)
    }
  },
  { immediate: true },
)

// 完成态：成功动效播完（约 900ms）后通知父组件关闭
watch(
  () => props.done,
  d => {
    if (d && props.visible) {
      finishTimer = setTimeout(() => emit('finished'), 900)
    }
  },
)

onBeforeUnmount(() => {
  if (rafHandle !== null) cancelAnimationFrame(rafHandle)
  if (finishTimer) clearTimeout(finishTimer)
})

const progress = computed(() => {
  if (props.done) return 1
  if (!props.estimateMs) return 0.9
  return Math.min(0.92, elapsedMs.value / props.estimateMs)
})

const ringStyle = computed(() => ({
  strokeDasharray: `${CIRCUMFERENCE}`,
  strokeDashoffset: `${CIRCUMFERENCE * (1 - progress.value)}`,
}))

const percentText = computed(() => `${Math.round(progress.value * 100)}%`)
const estimateSec = computed(() => Math.max(1, Math.round(props.estimateMs / 1000)))
const elapsedText = computed(() => (elapsedMs.value / 1000).toFixed(1))
</script>

<style scoped>
.fp-overlay {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 3200;
  background: rgba(255, 255, 255, 0.62);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: center;
  justify-content: center;
}

.fp-card {
  background: var(--color-surface, #fff);
  border-radius: var(--radius-lg, 12px);
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.16);
  padding: 32px 44px 26px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

@supports not (gap: 1px) {
  .fp-card > * + * {
    margin-top: 6px;
  }
}

.fp-ring {
  position: relative;
  width: 108px;
  height: 108px;
  margin-bottom: 10px;
}

.fp-svg {
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
}

.fp-ring-bg {
  fill: none;
  stroke: var(--color-border-light, #ebeef5);
  stroke-width: 8;
}

.fp-ring-fg {
  fill: none;
  stroke: var(--color-primary, #409eff);
  stroke-width: 8;
  stroke-linecap: round;
  transition:
    stroke-dashoffset 0.2s linear,
    stroke 0.3s ease;
}

.fp-ring-fg.done {
  stroke: var(--color-success, #67c23a);
  transition:
    stroke-dashoffset 0.45s cubic-bezier(0.22, 1, 0.36, 1),
    stroke 0.3s ease;
}

.fp-percent {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-primary, #409eff);
  font-variant-numeric: tabular-nums;
}

.fp-check {
  position: absolute;
  top: 14px;
  right: 14px;
  bottom: 14px;
  left: 14px;
  fill: none;
  stroke: var(--color-success, #67c23a);
  stroke-width: 5;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-dasharray: 48;
  stroke-dashoffset: 0;
  animation: fp-draw 0.45s ease-out 0.1s both;
}

@keyframes fp-draw {
  from {
    stroke-dashoffset: 48;
    opacity: 0;
  }
  to {
    stroke-dashoffset: 0;
    opacity: 1;
  }
}

.fp-pop-enter-active {
  transition: transform 0.25s cubic-bezier(0.34, 1.56, 0.64, 1);
}

.fp-pop-enter-from {
  transform: scale(0.4);
  opacity: 0;
}

.fp-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text-primary, #303133);
}

.fp-sub {
  font-size: 12px;
  color: var(--color-text-placeholder, #a8abb2);
  font-variant-numeric: tabular-nums;
}

.fp-fade-enter-active,
.fp-fade-leave-active {
  transition: opacity 0.2s ease;
}

.fp-fade-enter-from,
.fp-fade-leave-to {
  opacity: 0;
}
</style>
