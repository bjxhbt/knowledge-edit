import axios from 'axios'
import { redirectToSsoAuth, stashSsoReturnUrl } from '../config/sso'
import { iamEnabled, redirectToOauthAuth } from '../config/iam'
import { getCosLoginUrl } from '../config/cos'
import { isEmbedPath } from '../config/embed'
import { STORAGE_KEYS } from '../config/storage'

const BASE = import.meta.env.VITE_BASE || '/'

// 防止多个并发 401 重复触发跳转（第一个决定目标，后续忽略）
let isHandling401 = false

// 会话失效统一出口：axios 拦截器与启动期会话校验（stores/user.ts 的 fetchUser）共用。
// 导出以便后者在登录态不可信时按登录方式跳对应登录页——它先于此处读 login_type
// 再清键，SSO/OAuth/COS 用户才不会被错送到本地登录页
export function handle401() {
  if (isHandling401) return
  // 会话失效：按登录方式决定回哪 —— sso/oauth→单点授权重认证、cos→协同办公登录页、
  // 本地（含新2管理员）→本地登录页
  const loginType = localStorage.getItem(STORAGE_KEYS.loginType)
  localStorage.removeItem(STORAGE_KEYS.token)
  localStorage.removeItem(STORAGE_KEYS.user)
  localStorage.removeItem(STORAGE_KEYS.loginType)
  // 嵌入页面向外部访客（嵌入令牌鉴权，无账号体系）：同源 localStorage 残留的平台过期
  // 登录态只清不跳，绝不能把 edit_url 打开的访客甩到平台登录页
  if (isEmbedPath()) return
  if (!window.location.pathname.startsWith(`${BASE}login`)) {
    isHandling401 = true
    if (loginType === 'sso') {
      // 新1 SSO：回授权地址重新认证；获取失败回退本地登录页
      redirectToSsoAuth().catch(() => {
        window.location.href = `${BASE}login`
      })
    } else if (loginType === 'oauth' && iamEnabled) {
      // xhbt1 认证中心：回授权地址重新认证（认证中心会话存活时无感回归）；失败回退本地登录页。
      // 先暂存当前地址，OAuthSuccess 换到登录态后原样回来——401 可能发生在编辑页，
      // 不暂存会默认落回 /management 丢掉编辑上下文
      stashSsoReturnUrl(window.location.href)
      redirectToOauthAuth().catch(() => {
        window.location.href = `${BASE}login`
      })
    } else if (loginType === 'cos') {
      // 新2 协同办公：回协同办公登录页
      window.location.href = getCosLoginUrl()
    } else {
      // 本地账号（含新2环境的管理员）：回本地登录页
      window.location.href = `${BASE}login`
    }
  }
}

const request = axios.create({
  baseURL: `${BASE}api/v1`,
  timeout: 30000,
})

// Request interceptor: attach JWT token
request.interceptors.request.use(config => {
  const token = localStorage.getItem(STORAGE_KEYS.token)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Response interceptor: handle 401
request.interceptors.response.use(
  response => response,
  error => {
    // SSO / OAuth / COS 登录接口的 401 是「登录失败」而非「会话过期」，交给回调页展示错误，不自动跳转。
    // 注意：axios dispatchRequest 会把 config.url 拼成完整路径（baseURL+url，如 /kht/api/v1/auth/sso），
    // 用 !== 全等判断会对完整路径失效、误触发 handle401 把回调页用户跳走；必须用 endsWith 兜底。
    const url = error.config?.url || ''
    if (error.response?.status === 401 && !url.endsWith('/auth/sso') && !url.endsWith('/auth/oauth/exchange') && !url.endsWith('/auth/cos')) {
      handle401()
    }
    return Promise.reject(error)
  },
)

/**
 * Unified fetch wrapper — attaches JWT token and handles 401 automatically.
 * Use this for streaming endpoints where axios cannot be used.
 */
export function fetchWithAuth(url: string, init?: RequestInit): Promise<Response> {
  const token = localStorage.getItem(STORAGE_KEYS.token)
  const headers = new Headers(init?.headers)
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (!headers.has('Content-Type') && init?.body) {
    headers.set('Content-Type', 'application/json')
  }

  const fullUrl = url.startsWith('/') ? `${BASE}${url.slice(1)}` : url
  return fetch(fullUrl, { ...init, headers }).then(res => {
    if (res.status === 401) {
      handle401()
      return Promise.reject(new Error('未授权，请重新登录'))
    }
    return res
  })
}

/**
 * 从 axios 错误中提取后端 detail 文案：各页面 catch 里统一用它替代
 * `(e as {response?:...}).response?.data?.detail || '操作失败'` 样板。
 * FastAPI 校验错误（detail 为数组/对象）取第一条 msg，避免弹 [object Object]。
 */
export function getApiErrorMessage(error: unknown, fallback = '操作失败'): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } } | null)?.response?.data?.detail
  if (typeof detail === 'string' && detail) return detail
  if (detail && typeof detail === 'object') {
    const first = Array.isArray(detail) ? detail[0] : detail
    const msg = (first as { msg?: unknown } | undefined)?.msg
    if (typeof msg === 'string' && msg) return msg
  }
  return fallback
}

export default request
