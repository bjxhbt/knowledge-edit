<template>
  <div class="base-empty-state" :class="[`base-empty-state--${size}`, { 'is-compact': compact }]">
    <div v-if="icon" class="base-empty-state__icon" aria-hidden="true">
      <el-icon><component :is="icon" /></el-icon>
    </div>
    <h3 class="base-empty-state__title">{{ title }}</h3>
    <p v-if="description" class="base-empty-state__description">{{ description }}</p>
    <div v-if="$slots.default" class="base-empty-state__action">
      <slot />
    </div>
    <div v-if="$slots.hint" class="base-empty-state__hint">
      <slot name="hint" />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { Component } from 'vue'

withDefaults(
  defineProps<{
    title: string
    description?: string
    icon?: Component
    size?: 'sm' | 'md' | 'lg'
    compact?: boolean
  }>(),
  {
    description: '',
    icon: undefined,
    size: 'md',
    compact: false,
  },
)
</script>

<style scoped>
.base-empty-state {
  width: 100%;
  max-width: 420px;
  padding: var(--space-8) var(--space-6);
  border: 2px dashed var(--color-border);
  border-radius: var(--radius-xl);
  background: var(--color-surface);
  text-align: center;
}

.base-empty-state--sm,
.base-empty-state.is-compact {
  width: 100%;
  max-width: 340px;
  padding: var(--space-6) var(--space-5);
}

.base-empty-state--lg {
  width: 100%;
  max-width: 520px;
  padding: var(--space-10) var(--space-8);
}

.base-empty-state__icon {
  width: 64px;
  height: 64px;
  margin: 0 auto var(--space-4);
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary-light);
  color: var(--color-primary);
  font-size: 32px;
}

.base-empty-state--sm .base-empty-state__icon,
.base-empty-state.is-compact .base-empty-state__icon {
  width: 52px;
  height: 52px;
  font-size: 26px;
}

.base-empty-state__title {
  margin: 0;
  color: var(--color-text-primary);
  font-size: var(--font-size-xl);
  font-weight: 650;
  line-height: 1.4;
  text-wrap: balance;
}

.base-empty-state__description {
  max-width: 42ch;
  margin: var(--space-2) auto 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  line-height: 1.7;
  text-wrap: pretty;
}

.base-empty-state__action {
  margin-top: var(--space-5);
}

.base-empty-state__hint {
  margin-top: var(--space-3);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
