<template>
  <section class="base-section" :class="{ 'is-compact': compact, 'has-body': hasBody }">
    <header v-if="hasHeader" class="base-section__header">
      <div class="base-section__heading">
        <div v-if="$slots.leading" class="base-section__leading" aria-hidden="true">
          <slot name="leading" />
        </div>
        <div class="base-section__text">
          <component :is="headingTag" v-if="title" class="base-section__title">{{ title }}</component>
          <p v-if="description" class="base-section__description">{{ description }}</p>
          <slot name="heading" />
        </div>
      </div>
      <div v-if="$slots.actions" class="base-section__actions">
        <slot name="actions" />
      </div>
    </header>
    <div class="base-section__body">
      <slot />
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, useSlots } from 'vue'

const props = withDefaults(
  defineProps<{
    title?: string
    description?: string
    headingLevel?: 2 | 3 | 4
    compact?: boolean
  }>(),
  {
    title: '',
    description: '',
    headingLevel: 2,
    compact: false,
  },
)

const slots = useSlots()
const headingTag = computed(() => `h${props.headingLevel}`)
const hasHeader = computed(() => Boolean(props.title || props.description || slots.leading || slots.heading || slots.actions))
const hasBody = computed(() => Boolean(slots.default))
</script>

<style scoped>
.base-section {
  min-width: 0;
  padding: var(--space-5);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}

.base-section.is-compact {
  padding: var(--space-4);
}

.base-section__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}

.base-section__header > * + * {
  margin-left: var(--space-4);
}

.base-section.has-body .base-section__header {
  margin-bottom: var(--space-4);
}

.base-section__heading,
.base-section__actions {
  display: flex;
  align-items: center;
}

.base-section__heading {
  min-width: 0;
  align-items: flex-start;
}

.base-section__heading > * + * {
  margin-left: var(--space-3);
}

.base-section__leading {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: var(--color-primary);
  font-size: 18px;
}

.base-section__text {
  min-width: 0;
}

.base-section__title {
  margin: 0;
  color: var(--color-text-primary);
  font-size: var(--font-size-lg);
  font-weight: 650;
  line-height: 1.4;
  text-wrap: balance;
}

.base-section__description {
  max-width: 72ch;
  margin: var(--space-1) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  line-height: 1.6;
  text-wrap: pretty;
}

.base-section__actions {
  flex: 0 0 auto;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.base-section__actions > * + * {
  margin-left: var(--space-2);
}

.base-section__body {
  min-width: 0;
}

@media (max-width: 768px) {
  .base-section,
  .base-section.is-compact {
    padding: var(--space-4);
  }

  .base-section__header {
    flex-direction: column;
  }

  .base-section__header > * + * {
    margin-left: 0;
    margin-top: var(--space-4);
  }

  .base-section__actions {
    width: 100%;
    justify-content: flex-start;
  }
}
</style>
