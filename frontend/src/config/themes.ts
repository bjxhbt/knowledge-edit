import { readonly, shallowRef } from 'vue'
import { applyBrand } from './branding'

export interface ThemePreset {
  id: string
  name: string
  /** 代表色，用于切换器色板预览 */
  swatch: string
  /** 该主题覆盖的 CSS 令牌（注入到 <html>；未列出者沿用 :root 默认）。
   *  主色变体至少给 --brand-primary；同时给 --brand-primary-light-3（Element Plus loading/disabled 态依赖，缺失会残留默认蓝）。 */
  tokens: Record<string, string>
}

/**
 * 内置主题注册表。新增主题只需在此追加一条 preset，无需改 CSS：
 * - 主色变体（如政务红）：只给 --brand-* 族，主色全站自动跟随（按钮/线条/空状态/焦点/激活态等）。
 * - 全翻转主题（如深色）：列出需要覆盖的全部令牌（中性/语义/阴影/侧栏/头部/el-* 等）。
 * 默认主题 tokens 为空，沿用 :root（= 当前配色），并尊重租户品牌注入的 --brand-*。
 */
export const THEME_PRESETS: ThemePreset[] = [
  {
    id: 'default',
    name: '默认蓝',
    swatch: '#2c73c3',
    tokens: {},
  },
  {
    id: 'red',
    name: '政务红',
    swatch: '#c8252a',
    tokens: {
      '--brand-primary': '#c8252a',
      '--brand-primary-hover': '#a51e22',
      '--brand-primary-active': '#82171a',
      '--brand-primary-soft': '#fbe7e7',
      '--brand-primary-subtle': '#fdf3f3',
      '--brand-primary-light-3': '#d65b5f',
      '--brand-focus-ring': 'rgba(200, 37, 42, 0.28)',
    },
  },
]

/**
 * 暗黑模式令牌：不再作为配色主题预设，而是独立的可勾选开关
 * （系统设置弹窗）。开启后在当前配色主题之上叠加本层令牌，
 * data-dark="true" 标记深色（组件级深色微调选择器同时匹配
 * [data-theme='dark'] 与 [data-dark='true']）。
 */
const DARK_THEME: ThemePreset = {
  id: 'dark',
  name: '暗黑模式',
  swatch: '#1a212b',
  tokens: {
    'color-scheme': 'dark',
    '--color-bg': '#0f1419',
    '--color-surface': '#1a212b',
    '--color-surface-subtle': '#1e2630',
    '--color-surface-muted': '#232c37',
    '--color-surface-raised': '#1a212b',
    '--color-paper': '#ffffff',
    '--color-paper-border': '#2c343f',
    '--color-border': '#2c343f',
    '--color-border-light': '#242b35',
    '--color-divider': '#2a323d',
    '--color-text-primary': '#e6edf3',
    '--color-text-secondary': '#aeb8c4',
    '--color-text-muted': '#8a96a3',
    '--color-text-placeholder': '#6b7682',
    '--color-success': '#4ade80',
    '--color-success-light': '#15301f',
    '--color-success-text': '#5ce08a',
    '--color-warning': '#fbbf24',
    '--color-warning-light': '#3a2e15',
    '--color-warning-text': '#fcd34d',
    '--color-error': '#f87171',
    '--color-error-light': '#3a1d1d',
    '--color-danger-text': '#f87171',
    '--brand-primary': '#4a90d9',
    '--brand-primary-hover': '#5fa0e0',
    '--brand-primary-active': '#3a7fc4',
    '--brand-primary-soft': '#1e3a5c',
    '--brand-primary-subtle': '#182f4a',
    '--brand-primary-light-3': '#6ba8e0',
    '--brand-focus-ring': 'rgba(74, 144, 217, 0.32)',
    '--shadow-sm': '0 1px 2px rgba(0, 0, 0, 0.3)',
    '--shadow-md': '0 3px 8px rgba(0, 0, 0, 0.35)',
    '--shadow-lg': '0 6px 16px rgba(0, 0, 0, 0.4)',
    '--shadow-paper': '0 2px 8px rgba(0, 0, 0, 0.45)',
    '--sidebar-bg': '#1a212b',
    '--sidebar-active-bg': '#1e3a5c',
    '--sidebar-active-text': '#6ba8e0',
    '--sidebar-hover-bg': '#232c37',
    '--sidebar-text': '#aeb8c4',
    '--sidebar-icon': '#6b7682',
    '--sidebar-divider': '#2c343f',
    '--header-bg': '#1a212b',
    '--header-border': '#2c343f',
    '--footer-bg': '#1a212b',
    '--footer-text': '#8a96a3',
    '--el-bg-color': '#1a212b',
    '--el-bg-color-page': '#0f1419',
    '--el-bg-color-overlay': '#1a212b',
    '--el-text-color-primary': '#e6edf3',
    '--el-text-color-regular': '#aeb8c4',
    '--el-text-color-secondary': '#8a96a3',
    '--el-text-color-placeholder': '#6b7682',
    '--el-border-color': '#2c343f',
    '--el-border-color-light': '#242b35',
    '--el-border-color-lighter': '#2a323d',
    '--el-fill-color': '#1e2630',
    '--el-fill-color-light': '#1e2630',
    '--el-fill-color-lighter': '#232c37',
    '--el-fill-color-blank': '#1a212b',
    '--el-mask-color': 'rgba(0, 0, 0, 0.6)',
  },
}

export const DEFAULT_THEME = 'default'
const THEME_STORAGE_KEY = '__aiga_theme'
const DARK_STORAGE_KEY = 'gov-dark-mode'

/**
 * 主题切换入口权限：科慧通 prod1（production）/ prod2（production2）正式环境
 * 仍限超管使用，其余环境（本地开发 / 协同开发 / xhbt1 等）全员放开。
 */
const THEME_ADMIN_ONLY_MODES = ['production', 'production2']
export const themeSwitchAdminOnly = THEME_ADMIN_ONLY_MODES.includes(import.meta.env.MODE)

const activeTheme = shallowRef<string>(DEFAULT_THEME)
/** 暗黑模式独立开关（叠加层），与配色主题互不干扰 */
const darkMode = shallowRef(false)
/** 暗黑层注入的令牌键（独立于主题层管理，切主题时保留） */
let appliedDarkKeys: string[] = []
/** 上次注入到 <html> 的令牌键，切换主题时先清空，避免上一个主题的令牌残留 */
let appliedKeys: string[] = []

function getPreset(id: string): ThemePreset {
  return THEME_PRESETS.find(t => t.id === id) || THEME_PRESETS[0]
}

function applyTokens(tokens: Record<string, string>) {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  // 清上一主题注入的令牌
  appliedKeys.forEach(k => root.style.removeProperty(k))
  appliedKeys = []
  // 重新确立租户品牌基线：恢复上一主题可能覆盖的 --brand-*，避免切回默认主题时丢失租户自定义主色
  applyBrand()
  // 注入本主题令牌（在品牌基线之上覆盖需要改变的令牌）
  appliedKeys = Object.keys(tokens)
  Object.entries(tokens).forEach(([k, v]) => root.style.setProperty(k, v))
}

function loadPersistedTheme(): string {
  if (typeof window === 'undefined') return DEFAULT_THEME
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY)
    if (saved && THEME_PRESETS.some(t => t.id === saved)) return saved
  } catch {
    /* localStorage 不可用时回退默认 */
  }
  return DEFAULT_THEME
}

/** 仅应用主题视觉（data-theme + 令牌注入，不写 localStorage）：
    登录页固定默认主题、离开时还原等场景用 */
export function applyThemeVisual(themeId: string) {
  const preset = getPreset(themeId)
  activeTheme.value = preset.id
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = preset.id
  }
  applyTokens(preset.tokens)
  // 主题层重写后重放暗黑层，保证深色令牌始终叠在最上
  if (darkMode.value) applyDarkLayer()
}

/** 应用主题：写 <html data-theme="id">、注入令牌、持久化到 localStorage */
export function applyTheme(themeId: string) {
  applyThemeVisual(themeId)
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, activeTheme.value)
    } catch {
      /* ignore */
    }
  }
}

function applyDarkLayer() {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  appliedDarkKeys.forEach(k => root.style.removeProperty(k))
  appliedDarkKeys = Object.keys(DARK_THEME.tokens)
  Object.entries(DARK_THEME.tokens).forEach(([k, v]) => root.style.setProperty(k, v))
  root.dataset.dark = 'true'
}

function clearDarkLayer() {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  appliedDarkKeys.forEach(k => root.style.removeProperty(k))
  appliedDarkKeys = []
  delete root.dataset.dark
}

/** 暗黑模式开关：开启=在当前配色主题之上叠加深色令牌；关闭=移除叠加层 */
export function setDarkMode(on: boolean) {
  darkMode.value = on
  if (on) applyDarkLayer()
  else clearDarkLayer()
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(DARK_STORAGE_KEY, on ? '1' : '')
    } catch {
      /* ignore */
    }
  }
}

export function useDarkMode() {
  return { darkMode: readonly(darkMode), setDarkMode }
}

/** 启动初始化：读取持久化主题并应用（在 initializeBranding 之后，主题与品牌解耦） */
export function initTheme() {
  applyTheme(loadPersistedTheme())
  // 暗黑模式独立持久化恢复（历史存储里的 dark 主题 id 已不在预设列表，自动回退默认）
  if (typeof window !== 'undefined') {
    try {
      if (window.localStorage.getItem(DARK_STORAGE_KEY) === '1') setDarkMode(true)
    } catch {
      /* ignore */
    }
  }
}

export function useTheme() {
  return {
    theme: readonly(activeTheme),
    options: THEME_PRESETS,
    applyTheme,
  }
}
