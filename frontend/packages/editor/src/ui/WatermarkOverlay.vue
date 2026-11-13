<template>
  <template v-if="displayText && watermarkVisible">
    <div v-for="index in pageCount" :key="index" class="watermark-overlay" :style="{ top: topFor(index) }" aria-hidden="true">
      <svg class="watermark-svg" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <pattern :id="patternId" width="440" height="280" patternTransform="rotate(-30)" patternUnits="userSpaceOnUse">
            <text x="30" y="140" fill="currentColor" font-size="22" font-family="sans-serif">{{ displayText }}</text>
          </pattern>
        </defs>
        <rect width="100%" height="100%" :fill="`url(#${patternId})`" />
      </svg>
    </div>
  </template>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useEditorWatermark } from '../composables/editorRuntime'

const props = withDefaults(
  defineProps<{
    text?: string
    pageCount?: number
    /** 每张纸顶边的实测 px 位置（相对定位宿主）。提供时优先生效——
     *  协同派生分页的纸张位置由实测决定，不满足 stride 均匀假设 */
    tops?: number[]
  }>(),
  {
    text: '',
    pageCount: 1,
    tops: undefined,
  },
)

const { watermarkText, watermarkVisible } = useEditorWatermark()
const displayText = computed(() => props.text || watermarkText.value)

function topFor(index: number) {
  const measured = props.tops?.[index - 1]
  if (measured !== undefined) return `${measured}px`
  return `calc((var(--page-height, 100%) + var(--page-gap, 0px)) * ${index - 1})`
}

// 每实例唯一 pattern ID，避免多 SVG pattern 冲突
const patternId = `wm-${Math.random().toString(36).slice(2, 8)}`
</script>

<style scoped>
.watermark-overlay {
  position: absolute;
  top: 0;
  left: 50%;
  width: var(--page-width, 100%);
  height: var(--page-height, 100%);
  transform: translateX(-50%);
  pointer-events: none;
  overflow: hidden;
  z-index: 1;
  color: #c0c0c0;
  fill-opacity: 0.5;
}

.watermark-svg {
  width: 100%;
  height: 100%;
}
</style>
