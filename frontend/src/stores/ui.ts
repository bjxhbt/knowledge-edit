import { edition } from '../config/edition'
import { resolveCustomization } from '../customizations/registry'
import { resolveLayoutPreset } from '../layouts/presets'
import { defineStore } from 'pinia'
import { ref, computed, watch } from 'vue'

export type LayoutStyle = 'classic' | 'portal'
export type PortalVariant = 'kjb' | 'xtjs'

const STORAGE_KEY_STYLE = '__ui_layout_style'
const STORAGE_KEY_VARIANT = '__ui_layout_variant'

// portal 风格与变体来自 editions 表（科慧通正式线 portal + 新1 kjb / 新2 xtjs）；
// 定制层 layoutPreset 优先（customizations/editions.ts 登记，未登记预设回退表值）
const presetId = resolveCustomization().layoutPreset
const preset = presetId ? resolveLayoutPreset(presetId) : null
const ENV_DEFAULT: LayoutStyle = preset?.layout ?? edition.layout
const ENV_VARIANT: PortalVariant = preset?.variant ?? edition.variant

// favicon 随布局风格 + 变体切换。
// 路径必须拼 BASE_URL：站点挂在子路径下时，根绝对路径 /favicon.svg
// 会 404（index.html 里的初始链接由 Vite 插件按 base 改写，但会被本函数的
// immediate watch 覆写掉——覆写路径同样要带 base，否则页签图标丢失）
function applyFavicon(layout: LayoutStyle, variant: PortalVariant) {
  const base = import.meta.env.BASE_URL || '/'
  const assetUrl = (name: string) => `${base.replace(/\/$/, '')}/${name}`
  const link = document.querySelector<HTMLLinkElement>("link[rel~='icon']")
  if (!link) return
  if (layout !== 'portal') {
    link.type = 'image/svg+xml'
    link.href = assetUrl('favicon.svg')
  } else if (variant === 'xtjs') {
    link.type = 'image/x-icon'
    link.href = assetUrl('favicon-xtjs.ico')
  } else {
    link.type = 'image/x-icon'
    link.href = assetUrl('favicon-portal.ico')
  }
}

export const useUiStore = defineStore('ui', () => {
  const style = ref<LayoutStyle>(ENV_DEFAULT)
  const variant = ref<PortalVariant>(ENV_VARIANT)

  // 仅开发环境读取上次选择并记忆；生产/测试锁定 ENV 默认值
  if (import.meta.env.DEV) {
    const savedStyle = localStorage.getItem(STORAGE_KEY_STYLE)
    if (savedStyle === 'classic' || savedStyle === 'portal') style.value = savedStyle
    const savedVariant = localStorage.getItem(STORAGE_KEY_VARIANT)
    if (savedVariant === 'kjb' || savedVariant === 'xtjs') variant.value = savedVariant
  }

  const isPortal = computed(() => style.value === 'portal')

  // dev 三态循环：旧(classic) → 新1(portal/kjb) → 新2(portal/xtjs) → 旧
  function toggle() {
    if (!import.meta.env.DEV) return
    if (style.value === 'classic') {
      style.value = 'portal'
      variant.value = 'kjb'
    } else if (variant.value === 'kjb') {
      variant.value = 'xtjs'
    } else {
      style.value = 'classic'
    }
    localStorage.setItem(STORAGE_KEY_STYLE, style.value)
    localStorage.setItem(STORAGE_KEY_VARIANT, variant.value)
  }

  // 当前态标签，用于切换按钮显示
  const layoutLabel = computed(() => (style.value === 'classic' ? '旧' : variant.value === 'xtjs' ? '新2' : '新1'))

  watch([style, variant], () => applyFavicon(style.value, variant.value), { immediate: true })

  return { style, variant, isPortal, layoutLabel, toggle }
})
