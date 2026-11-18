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

// favicon：editions 表的 favicon 是唯一事实源（index.html 由 vite 插件按它烤入）；
// 本函数只在 dev 切换布局风格时跟着换图标，生产态不再覆写。
// 历史坑：此前非 portal 一律硬编码 favicon.svg，把表里配的
// zhiedit-logo-32.png 覆写成四角星；portal 变体也改走表值，仅当表值缺省时回退。
// 路径必须拼 BASE_URL：站点挂子路径时根绝对路径会 404。
function applyFavicon(layout: LayoutStyle, variant: PortalVariant) {
  const base = import.meta.env.BASE_URL || '/'
  const assetUrl = (name: string) => `${base.replace(/\/$/, '')}/${name}`
  const link = document.querySelector<HTMLLinkElement>("link[rel~='icon']")
  if (!link) return
  // dev 三态循环需要区分图标，才按布局推导；非 dev 环境直接锁 editions 表值
  const name = import.meta.env.DEV ? (layout !== 'portal' ? 'favicon.svg' : variant === 'xtjs' ? 'favicon-xtjs.ico' : 'favicon-portal.ico') : edition.favicon
  link.type = name.endsWith('.png') ? 'image/png' : name.endsWith('.ico') ? 'image/x-icon' : 'image/svg+xml'
  link.href = assetUrl(name)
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
