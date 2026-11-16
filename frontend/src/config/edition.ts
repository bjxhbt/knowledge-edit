/**
 * 运行时版本态：vite define 注入的 __EDITION__（来自 editions.config.ts 表）
 * 的类型声明与封装出口。此前 branding/themes/ui/sso/iam/cos 五处各自维护
 * `import.meta.env.MODE` 白名单数组，现统一读本表。
 */
export interface EditionRuntime {
  /** edition 名（= vite mode 名，定制层 customizations/editions.ts 按它登记版本定制） */
  name: string
  /** 品牌 id（branding 内置品牌表键） */
  brand: string
  /** 布局风格缺省 */
  layout: 'portal' | 'classic'
  /** portal 变体 */
  variant: 'kjb' | 'xtjs'
  /** index.html 图标文件名 */
  favicon: string
  /** index.html 标题 */
  title: string
  /** 未登录自动跳新1 SSO */
  sso: boolean
  /** 登录页「单点登录」手动入口 */
  ssoEntry: boolean
  /** 认证中心 OAuth（xhbt1） */
  iam: boolean
  /** 协同办公新2集成 */
  cos: boolean
  /** 主题切换限超管 */
  adminOnlyTheme: boolean
}

declare const __EDITION__: EditionRuntime

export const edition: EditionRuntime = __EDITION__
