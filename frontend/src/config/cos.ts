/**
 * 新2（协同办公 / COS）伪单点配置 —— 环境开关 + 登录页地址
 *
 * 新2不是真正的单点登录：新2通过自己的菜单访问我们时，会在 URL 里带 token+source，
 * 我们拿到后调后端 /auth/cos 验证建立登录态。仅新2环境启用：
 * - 工作网（协同办公）= production2 构建模式
 * - 开发环境（协同办公）= development2 构建模式
 * 登录页地址一律由 VITE_COS_LOGIN_URL 提供（两种模式的 .env 已显式配置），
 * 代码不落具体主机名。与新1 SSO（ssoEnabled，仅 production）互斥，互不影响。
 */

/** 新2 启用的构建模式（工作网 + 开发环境） */
const COS_ENABLED_MODES = ['production2', 'development2']

/** 当前环境是否启用新2集成 */
export const cosEnabled = COS_ENABLED_MODES.includes(import.meta.env.MODE)

/** 新2登录页地址（未登录 / 会话失效时跳转目标；cos 模式构建必须配置 VITE_COS_LOGIN_URL） */
export function getCosLoginUrl(): string {
  return import.meta.env.VITE_COS_LOGIN_URL || ''
}
