<template>
  <div class="base-doc-paper" :class="{ 'is-compact': compact, 'is-fluid': fluid }">
    <slot />
    <WatermarkOverlay />
  </div>
</template>

<script setup lang="ts">
import WatermarkOverlay from './WatermarkOverlay.vue'

withDefaults(
  defineProps<{
    compact?: boolean
    fluid?: boolean
  }>(),
  {
    compact: false,
    fluid: false,
  },
)
</script>

<style scoped>
.base-doc-paper {
  position: relative;
  width: calc(100% - var(--space-8));
  max-width: var(--doc-paper-width);
  min-height: var(--doc-paper-min-height);
  padding: var(--doc-paper-padding-y) var(--doc-paper-padding-x);
  border: 1px solid var(--color-paper-border);
  border-radius: var(--radius-xs);
  background: var(--color-paper);
  box-shadow: var(--shadow-paper);
  color: var(--color-text-primary);
  box-sizing: border-box;
}

.base-doc-paper.is-compact {
  min-height: auto;
  padding: var(--space-8);
}

.base-doc-paper.is-fluid {
  width: 100%;
  max-width: none;
}

@media (max-width: 768px) {
  .base-doc-paper {
    width: calc(100% - var(--space-4));
    min-height: auto;
    padding: var(--space-6) var(--space-5);
  }
}
</style>
