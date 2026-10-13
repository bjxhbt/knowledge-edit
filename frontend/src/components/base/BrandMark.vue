<template>
  <img v-if="brand.logo" class="brand-mark brand-mark--image" :src="brand.logo" :alt="brand.logoAlt || brand.productName" />
  <span v-else class="brand-mark brand-mark--fallback" aria-hidden="true">
    <svg viewBox="0 0 28 28" fill="none">
      <rect width="28" height="28" rx="6" fill="currentColor" />
      <path d="M7 8h14v2H7zm0 5h10v2H7zm0 5h12v2H7z" fill="#fff" />
      <circle cx="21" cy="18" r="3" fill="#fff" opacity="0.8" />
    </svg>
  </span>
</template>

<script setup lang="ts">
import { useBranding } from '../../config/branding'

const { brand } = useBranding()
</script>

<style scoped>
.brand-mark {
  display: inline-flex;
  width: 100%;
  height: 100%;
  color: var(--color-primary);
}

.brand-mark--image {
  object-fit: contain;
}

.brand-mark svg {
  width: 100%;
  height: 100%;
}
</style>
