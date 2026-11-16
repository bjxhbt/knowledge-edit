/**
 * 布局预设注册表（定制层配套）：把「布局风格 + portal 变体」及未来的壳外观
 * 轴收敛成可命名预设，供定制层引用——新增预设在本文件或
 * customizations/editions.ts 内 registerLayoutPreset 登记，不散落 if 分支。
 */
import type { LayoutStyle, PortalVariant } from '../stores/ui'

export interface LayoutPreset {
  /** 布局风格 */
  layout: LayoutStyle
  /** portal 变体 */
  variant: PortalVariant
  /** 预设说明（登记处可见用途） */
  description?: string
}

const PRESETS: Record<string, LayoutPreset> = {}

/** 登记一个布局预设（同名覆盖，便于定制层覆写内置项） */
export function registerLayoutPreset(id: string, preset: LayoutPreset): void {
  PRESETS[id] = preset
}

/** 取预设；未登记时警告并返回 null（调用方回退 editions 表缺省值） */
export function resolveLayoutPreset(id: string): LayoutPreset | null {
  const preset = PRESETS[id]
  if (!preset) {
    console.warn(`[presets] 布局预设「${id}」未登记（现有：${Object.keys(PRESETS).join(', ') || '无'}）`)
    return null
  }
  return preset
}

// 内置预设：与 ui store dev 三态循环（旧 / 新1 / 新2）同款组合
registerLayoutPreset('classic', { layout: 'classic', variant: 'kjb', description: '经典布局' })
registerLayoutPreset('portal-kjb', { layout: 'portal', variant: 'kjb', description: '门户布局 · 新1' })
registerLayoutPreset('portal-xtjs', { layout: 'portal', variant: 'xtjs', description: '门户布局 · 新2' })
