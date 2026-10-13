/**
 * 开放 API 嵌入页（/embed/…，edit_url 落点）判定。
 *
 * 嵌入页面向外部访客：嵌入令牌鉴权、无账号体系。同源部署（或本地 127.0.0.1 与
 * localhost 并存）时该 origin 的 localStorage 可能残留平台过期登录态——启动引导
 * 不得据此刷新登录态，任何共享请求 401 也不得把嵌入页访客甩到平台登录页。
 */
export function isEmbedPath(): boolean {
  if (typeof window === 'undefined') return false
  const base = import.meta.env.BASE_URL || '/'
  const prefix = base.endsWith('/') ? `${base}embed` : `${base}/embed`
  return window.location.pathname === prefix || window.location.pathname.startsWith(`${prefix}/`)
}
