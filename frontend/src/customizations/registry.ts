/**
 * 定制层注册表：版本差异的第三类合法落点（模块组合 / 配置主题之外）。
 * 壳级差异（布局预设、首页路由、菜单可见性）经登记表声明，禁止散落
 * `if 版本` 分支进内核组件——customizations/editions.ts 是唯一声明处，
 * 主壳与 apps/* 薄壳共用同一份（appShell 装配时统一加载）。
 */
import { edition } from '../config/edition'

export interface ShellCustomization {
  /** 布局预设 id（layouts/presets 注册表键；缺省用 editions 表 layout/variant） */
  layoutPreset?: string
  /** 登录后首页路由路径（须指向无 requiresPermission 的路由，防权限回跳循环） */
  home?: string
  /** 隐藏的侧边菜单项（路由 path 清单，如定制版隐藏「查重检测」） */
  hideMenus?: string[]
  /** 企业能力菜单（协同/问答/检索/查重）显示「企业版 Beta」标；缺省回退品牌缺省（default 品牌即体验/社区形态） */
  menuBetaBadges?: boolean
}

const REGISTRY: Record<string, ShellCustomization> = {}

/** 登记版本定制（customizations/editions.ts 调用；'*' 对全部版本生效，具名版本键优先） */
export function registerCustomization(editionName: string, customization: ShellCustomization): void {
  REGISTRY[editionName] = { ...REGISTRY[editionName], ...customization }
}

/** 当前版本生效定制：'*' 打底 + 具名版本覆盖（均未登记时为空对象=全走缺省） */
export function resolveCustomization(): ShellCustomization {
  return { ...(REGISTRY['*'] ?? {}), ...(REGISTRY[edition.name] ?? {}) }
}

/** 当前版本首页（定制层 home 优先，缺省 /management）。只用于 '/' 与兜底重定向；
 *  权限不足的回跳仍固定 /management（无权限门槛，不构成循环） */
export function editionHome(): string {
  return resolveCustomization().home ?? '/management'
}
