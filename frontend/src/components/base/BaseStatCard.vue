<template>
  <div class="base-stat-card" :class="[`base-stat-card--${tone}`, { 'is-compact': compact }]">
    <div v-if="$slots.icon" class="base-stat-card__icon" aria-hidden="true"><slot name="icon" /></div>
    <div class="base-stat-card__content">
      <div class="base-stat-card__value">{{ value }}</div>
      <div class="base-stat-card__label">{{ label }}</div>
      <div v-if="description" class="base-stat-card__description">{{ description }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    value: string | number
    label: string
    description?: string
    tone?: 'default' | 'primary' | 'success' | 'warning' | 'danger' | 'info'
    compact?: boolean
  }>(),
  {
    description: '',
    tone: 'default',
    compact: false,
  },
)
</script>

<style scoped>
.base-stat-card {
  min-width: 0;
  display: flex;
  align-items: center;
  padding: var(--space-4);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.base-section .base-stat-card {
  border: 1px solid #e3ebf487;
  border-radius: var(--radius-lg);
  background: #f6faff;
}

.base-stat-card > * + * {
  margin-left: var(--space-3);
}

.base-stat-card.is-compact {
  padding: var(--space-3) var(--space-4);
}

.base-stat-card__icon {
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary-light);
  color: var(--color-primary);
  font-size: 20px;
}

.base-stat-card__content {
  min-width: 0;
}

.base-stat-card__value {
  color: var(--color-text-primary);
  font-size: var(--font-size-2xl);
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.15;
}

.base-stat-card.is-compact .base-stat-card__value {
  font-size: var(--font-size-xl);
}

.base-stat-card__label {
  margin-top: 3px;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.base-stat-card__description {
  margin-top: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}

.base-stat-card--primary .base-stat-card__value,
.base-stat-card--info .base-stat-card__value {
  color: var(--color-primary);
}

.base-stat-card--success .base-stat-card__value {
  color: var(--color-success);
}

.base-stat-card--warning .base-stat-card__value {
  color: var(--color-warning);
}

.base-stat-card--danger .base-stat-card__value {
  color: var(--color-error);
}
</style>
