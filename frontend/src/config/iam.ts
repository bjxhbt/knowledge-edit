/**
 * xhbt1 认证中心（OAuth2 授权码模式）配置 —— 授权地址获取 + 回调地址
 *
 * client_id / redirect_uri 配置只在后端（AUTH_CENTER_BASE / OAUTH2_* 环境变量），
 * 前端只按模式白名单启用；与 config/sso.ts（新1）、config/cos.ts（新2）互斥。
 */
import axios from 'axios'

const IAM_ENABLED_MODES = ['xhbt1']

/** 当前环境是否启用认证中心 OAuth 登录（未登录自动跳授权） */
export const iamEnabled = IAM_ENABLED_MODES.includes(import.meta.env.MODE)

/** 取当前前端的 base 路径，确保以 '/' 结尾 */
function getBase(): string {
  const raw = import.meta.env.VITE_BASE || '/'
  return raw.endsWith('/') ? raw : raw + '/'
}

/**
 * 从后端获取认证中心授权 URL（client_id / redirect_uri 配置只在后端，
 * 回调地址 = 登记在认证中心的 OAUTH2_REDIRECT_URI，前端不自行拼接）。
 * 用裸 axios 避免与 request 拦截器循环依赖。
 */
async function fetchOauthAuthorizeUrl(): Promise<string> {
  const res = await axios.get(`${getBase()}api/v1/auth/oauth/authorize-url`)
  return res.data.url as string
}

/** 获取授权地址并跳转（登录入口 / 401 重认证 / 路由守卫共用） */
export async function redirectToOauthAuth(): Promise<void> {
  window.location.href = await fetchOauthAuthorizeUrl()
}
