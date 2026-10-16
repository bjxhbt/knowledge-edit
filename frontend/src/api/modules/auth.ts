import request from '../request'

export interface UserInfo {
  id: string
  username: string
  display_name: string | null
  role: string // 旧列，值与 role_code 同步（admin/user/tenant_admin…）；鉴权以 role_id/permissions 为准
  role_id: string | null
  role_code: string | null
  role_name: string | null
  is_active: boolean
  discoverable: boolean
  sso_subject: string | null // 非 null 表示 SSO/协同办公用户（无本地密码，禁用重置密码）
  source: 'local' | 'sso' | 'cos'
  permissions: string[]
  created_at: string
  updated_at: string
  // 租户归属与外观绑定（品牌/主题由超管指定到租户，租户自身不可改）
  tenant_id: string | null
  tenant_code: string | null
  tenant_brand: { primary?: string; productName?: string; shortName?: string; logo?: string } | null
  tenant_theme: string | null
  must_change_password: boolean
  // 当前部门（一人一部门；无关联为 null）
  department_id: string | null
  // 部门全路径名（如「XX局-XX处-XX科」，仅用户列表接口返回）
  department_path?: string | null
}

export interface LoginResult {
  access_token: string
  user: UserInfo
}

export interface SsoDeptCache {
  deptNo: string | null
  deptName: string | null
  deptParentNo: number | string | null
  deptParentName: string | null
}

export interface SsoLoginResult extends LoginResult {
  dept: SsoDeptCache | null
  home: string // 主平台门户根（SSO_AUTH_BASE），退出时跳转用
}

export interface UserListResult {
  items: UserInfo[]
  total: number
  page: number
  page_size: number
}

export interface CaptchaResult {
  captcha_id: string
  image_base64: string
  ttl_seconds: number
}

/** 图形验证码（体验模式注册/登录用），一次性消费 */
export function getCaptcha() {
  return request.get<CaptchaResult>('/auth/captcha')
}

/** 用户名占用即时检测（注册页防抖调用；注册时服务端仍会最终校验） */
export function checkUsername(username: string) {
  return request.get<{ available: boolean; reason: string | null }>('/auth/check-username', {
    params: { username },
  })
}

/** 自服务协作可发现性开关：关=不出现在协作者选人搜索 */
export function setDiscoverability(enabled: boolean) {
  return request.patch('/auth/me/discoverability', { enabled })
}

export function login(username: string, password: string, captcha?: { captcha_id: string; captcha_code: string }) {
  return request.post<LoginResult>('/auth/login', { username, password, ...captcha })
}

/** 体验版注册（仅 TRIAL_MODE 演示部署开放，返回与登录同构，可直接进入系统） */
export function register(username: string, password: string, display_name?: string, captcha?: { captcha_id: string; captcha_code: string }) {
  return request.post<LoginResult>('/auth/trial-register', { username, password, display_name, ...captcha })
}

/** 体验版注册开放状态（登录页显隐注册入口） */
export function registerStatus() {
  return request.get<{ enabled: boolean }>('/auth/register/status')
}

export function ssoLogin(code: string, redirect_uri: string) {
  return request.post<SsoLoginResult>('/auth/sso', { code, redirect_uri })
}

// xhbt1 认证中心 OAuth：回调页拿 code 换登录态（redirect_uri 由后端配置，前端不传）
export function oauthExchange(code: string) {
  return request.post<SsoLoginResult>('/auth/oauth/exchange', { code })
}

// 新2（协同办公）伪单点：新2菜单带 token+source 访问，透传给后端 /auth/cos 验证建立登录态
export function cosLogin(token: string, source: string) {
  return request.post<LoginResult>('/auth/cos', { token, source })
}

// 嵌入协同免登录：collab-session 签发的 station-login 票据（60 秒）换标准登录态
export function embedExchange(login_ticket: string) {
  return request.post<LoginResult>('/auth/embed-exchange', { login_ticket })
}

export function getMe() {
  return request.get<UserInfo>('/auth/me')
}

export function getWatermark() {
  return request.get<{ text: string; name: string; time: string; ip: string }>('/auth/watermark')
}

export function changePassword(old_password: string, new_password: string) {
  return request.put('/auth/password', { old_password, new_password })
}

export function listUsers(params?: { search?: string; role_id?: string; is_active?: boolean; source?: 'local' | 'sso' | 'cos'; tenant_id?: string; department_id?: string; page?: number; page_size?: number }) {
  return request.get<UserListResult>('/auth/users', { params })
}

export function registerUser(data: { username: string; password: string; display_name?: string; role?: string; role_id?: string; tenant_id?: string; department_id?: string }) {
  return request.post<UserInfo>('/auth/register', data)
}

export function updateUser(
  id: string,
  data: {
    display_name?: string
    role?: string
    is_active?: boolean
    role_id?: string
    tenant_id?: string
    /** 变更部门：传 id 换绑、传 null 清除；不传不处理 */
    department_id?: string | null
  },
) {
  return request.patch<UserInfo>(`/auth/users/${id}`, data)
}

export function deleteUser(id: string) {
  return request.delete(`/auth/users/${id}`)
}

// 管理员重置他人密码（SSO/COS 用户后端拒绝）
export function resetPassword(id: string, new_password: string) {
  return request.post(`/auth/users/${id}/reset-password`, { new_password })
}

export function batchUsers(ids: string[], action: 'enable' | 'disable' | 'delete') {
  return request.post('/auth/users/batch', { ids, action })
}
