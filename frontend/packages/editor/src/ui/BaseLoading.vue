<template>
  <div class="base-loading" :class="[`base-loading--${size}`, { 'is-inline': inline }]" role="status" aria-live="polite">
    <span class="base-loading__spinner" aria-hidden="true" />
    <span v-if="label" class="base-loading__label">{{ label }}</span>
  </div>
</template>

<script setup lang="ts">
/**
 * 局部加载态：替代各页自定义的 pulse 圆点/全页遮挡。
 * 默认块级居中；inline=true 时行内（用于按钮旁、卡片内短提示）。
 */
withDefaults(
  defineProps<{
    label?: string
    size?: 'sm' | 'md' | 'lg'
    inline?: boolean
  }>(),
  {
    label: '',
    size: 'md',
    inline: false,
  },
)
</script>

<style scoped>
.base-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-8) var(--space-6);
  color: var(--color-text-secondary);
}

.base-loading > * + * {
  margin-top: var(--space-3);
}

.base-loading.is-inline {
  flex-direction: row;
  padding: var(--space-2) var(--space-3);
}

.base-loading.is-inline > * + * {
  margin-top: 0;
  margin-left: var(--space-2);
}

.base-loading__spinner {
  width: 28px;
  height: 28px;
  border: 3px solid var(--color-border);
  border-top-color: var(--color-primary);
  border-radius: 50%;
  animation: base-loading-spin 0.8s linear infinite;
}

.base-loading--sm .base-loading__spinner {
  width: 20px;
  height: 20px;
  border-width: 2px;
}

.base-loading--lg .base-loading__spinner {
  width: 36px;
  height: 36px;
}

.base-loading__label {
  font-size: var(--font-size-sm);
}

@keyframes base-loading-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .base-loading__spinner {
    animation-duration: 2s;
  }
}
</style>
