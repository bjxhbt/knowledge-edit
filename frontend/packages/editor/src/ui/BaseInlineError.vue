<template>
  <div class="base-inline-error" role="alert">
    <div class="base-inline-error__icon" aria-hidden="true">
      <el-icon><component :is="icon" /></el-icon>
    </div>
    <div class="base-inline-error__body">
      <p class="base-inline-error__title">{{ title }}</p>
      <p v-if="description" class="base-inline-error__description">{{ description }}</p>
      <div v-if="$slots.default" class="base-inline-error__action">
        <slot />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { CircleCloseFilled } from '@element-plus/icons-vue'
import type { Component } from 'vue'

/**
 * 内联错误反馈：替代全页 ElMessage 与各页自定义 .error-card。
 * 含失败标题、可能原因、可执行恢复动作（slot），满足设计规范「错误信息三要素」。
 */
withDefaults(
  defineProps<{
    title?: string
    description?: string
    icon?: Component
  }>(),
  {
    title: '处理失败',
    description: '',
    icon: CircleCloseFilled,
  },
)
</script>

<style scoped>
.base-inline-error {
  display: flex;
  padding: var(--space-4);
  border: 1px solid var(--color-error-light);
  border-left: 3px solid var(--color-error);
  border-radius: var(--radius-lg);
  background: var(--color-error-light);
}

.base-inline-error > * + * {
  margin-left: var(--space-3);
}

.base-inline-error__icon {
  flex-shrink: 0;
  display: flex;
  align-items: flex-start;
  color: var(--color-error);
  font-size: 20px;
}

.base-inline-error__body {
  min-width: 0;
}

.base-inline-error__title {
  margin: 0;
  color: var(--color-danger-text);
  font-size: var(--font-size-base);
  font-weight: 600;
  line-height: 1.4;
}

.base-inline-error__description {
  max-width: 60ch;
  margin: var(--space-1) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  line-height: 1.6;
}

.base-inline-error__action {
  margin-top: var(--space-3);
}
</style>
