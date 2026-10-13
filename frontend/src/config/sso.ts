/**
 * 单点登录（SSO）配置 —— 回调地址构造 + 授权地址获取
 *
 * SSO 端点/client_id 配置只在后端，前端不存；授权地址通过后端接口获取。
 * redirect_uri 用当前 origin 动态拼，登录页（发起授权）与回调页（换 token）必须一致。
 */
import axios from 'axios'

// SSO 开放环境白名单：仅新1(production)——部署环境自动跳单点登录。
// 本地(development)/测试(test)不开 SSO，走本地登录页，便于用本地账号登录开发联调；
// 新2(production2/development2)走协同办公 cos 路径（见 config/cos.ts），与本开关互斥。
const SSO_ENABLED_MODES = ['production']

/** 当前环境是否开放 SSO（仅按构建模式白名单，配置全在后端） */
export const ssoEnabled = SSO_ENABLED_MODES.includes(import.meta.env.MODE)

// 登录页「单点登录」入口按钮的显示环境：部署(production) + 本地(development)。
// 与 ssoEnabled（未登录时自动跳 SSO，仅 production）区分——本地不自动跳、但保留手动入口，
// 方便本地用账号密码登录联调，也能手测新1单点流程。
const SSO_ENTRY_MODES = ['development', 'production']
/** 登录页是否显示「单点登录」入口按钮 */
export const ssoEntryEnabled = SSO_ENTRY_MODES.includes(import.meta.env.MODE)

/** 取当前前端的 base 路径，确保以 '/' 结尾 */
function getBase(): string {
  const raw = import.meta.env.VITE_BASE || '/'
  return raw.endsWith('/') ? raw : raw + '/'
}

/** 取当前 origin，兼容老浏览器（IE11 无 location.origin） */
function getOrigin(): string {
  const loc = window.location
  return loc.origin || loc.protocol + '//' + loc.host
}

/** SSO 回调地址（授权请求与换 token 时都用它，必须完全一致） */
export function getSsoRedirectUri(): string {
  return `${getOrigin()}${getBase()}sso/callback`
}

/**
 * 从后端获取主平台授权 URL（client_id 等配置只在后端）。
 * 用裸 axios 避免与 request 拦截器循环依赖；axios 自带参数序列化，不依赖 URLSearchParams。
 */
async function fetchSsoAuthUrl(): Promise<string> {
  const res = await axios.get(`${getBase()}api/v1/auth/sso/auth-url`, {
    params: { redirect_uri: getSsoRedirectUri() },
  })
  return res.data.url as string
}

/** 获取授权地址并跳转（登录入口 / 注销回跳 / 401 重认证 共用） */
export async function redirectToSsoAuth(): Promise<void> {
  window.location.href = await fetchSsoAuthUrl()
}

// ── 登录后原样回跳（文档中台落地页等带参直达页依赖）─────────────────
// 守卫发现未登录需要跳 SSO 时，把目标完整地址暂存 sessionStorage；
// SsoCallback 换到登录态后取出校验并原样回去。会话级：关标签即失效。

const SSO_RETURN_URL_KEY = 'sso-return-url'

/** 记录登录后要回的完整地址（仅接受本站 URL，防开放跳转） */
export function stashSsoReturnUrl(url: string): void {
  try {
    const parsed = new URL(url, window.location.origin)
    if (parsed.origin !== window.location.origin) return
    sessionStorage.setItem(SSO_RETURN_URL_KEY, parsed.pathname + parsed.search + parsed.hash)
  } catch {
    // 非法 URL 直接忽略，登录后回默认首页
  }
}

/** 取出并清除暂存的回跳地址（无记录或非本站返回 null） */
export function popSsoReturnUrl(): string | null {
  const raw = sessionStorage.getItem(SSO_RETURN_URL_KEY)
  if (!raw) return null
  sessionStorage.removeItem(SSO_RETURN_URL_KEY)
  if (!raw.startsWith('/') || raw.startsWith('//')) return null
  // 暂存的是带 base 前缀的浏览器地址（如 /kht/docassist/edit?...），而
  // router.push/replace 吃的是剥掉 base 的路由路径（写 history 时才补回 base）；
  // 不剥会因多出 /kht 前缀匹配不到路由，落进 catch-all 兜底被甩到 /management
  const base = (import.meta.env.VITE_BASE || '/').replace(/\/$/, '')
  if (base && raw.startsWith(`${base}/`)) return raw.slice(base.length) || '/'
  return raw
}
