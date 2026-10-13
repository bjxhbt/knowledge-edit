/**
 * 退出登录跳转目标 —— 按登录类型决定退出后去哪
 *
 * 主动「退出」与 401 会话失效的语义不同：
 * - 退出（主动）：返回主系统门户，不再重认证（跳门户首页，不触发 OAuth）。
 * - 401（被动）：仍由 request.ts 的 handle401 静默重认证（续命），不走这里。
 *
 * 门户根地址（sso）由后端 SSO_AUTH_BASE 在登录时下发、前端缓存为 portal_home，
 * 避免前端重复配置；缺失时兜底回本地登录页。
 */
import { getCosLoginUrl } from './cos'
import { STORAGE_KEYS } from './storage'

const BASE = import.meta.env.VITE_BASE || '/'

export function getExitTarget(loginType: string): string {
  if (loginType === 'sso' || loginType === 'oauth') {
    // 门户根（登录时后端下发：sso=SSO_AUTH_BASE、oauth/xhbt1=AUTH_CENTER_BASE，缓存为
    // portal_home）——「返回主系统」真正回认证中心门户；缺失兜底本地登录页
    return localStorage.getItem(STORAGE_KEYS.portalHome) || `${BASE}login`
  }
  if (loginType === 'cos') {
    return getCosLoginUrl()
  }
  // 本地：回本地登录页
  return `${BASE}login`
}
