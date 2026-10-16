import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { register as apiRegister, login as apiLogin, ssoLogin as apiSsoLogin, oauthExchange as apiOauthExchange, cosLogin as apiCosLogin, embedExchange as apiEmbedExchange, getMe, type UserInfo, type SsoDeptCache } from '../api/modules/auth'
import { STORAGE_KEYS } from '../config/storage'
import { setActiveBrand } from '../config/branding'
import { applyTheme } from '../config/themes'
import { handle401 } from '../api/request'

export const useUserStore = defineStore('user', () => {
  const token = ref<string>(localStorage.getItem(STORAGE_KEYS.token) || '')
  const user = ref<UserInfo | null>(null)

  // Initialize user from localStorage
  const savedUser = localStorage.getItem(STORAGE_KEYS.user)
  if (savedUser && token.value) {
    try {
      user.value = JSON.parse(savedUser)
    } catch {
      localStorage.removeItem(STORAGE_KEYS.user)
    }
  }

  // 部门缓存（仅前端，SSO 登录带回，不入后端库）
  const dept = ref<SsoDeptCache | null>(null)
  const savedDept = localStorage.getItem(STORAGE_KEYS.ssoDept)
  if (savedDept) {
    try {
      dept.value = JSON.parse(savedDept)
    } catch {
      localStorage.removeItem(STORAGE_KEYS.ssoDept)
    }
  }

  // 登录方式（响应式）：SSO 限权的主判定信号，登录时即写入，不依赖后端返回字段
  const loginType = ref<string>(localStorage.getItem(STORAGE_KEYS.loginType) || '')

  const isLoggedIn = computed(() => !!token.value && !!user.value)
  const permissions = computed<Set<string>>(() => new Set(user.value?.permissions || []))
  const isSuperAdmin = computed(() => user.value?.role_code === 'super_admin')
  // isAdmin 聚合：超管或持有 system:manage（用于系统管理菜单块 + ArticleDetailPage 的 meta_error，审查确认该处应保持 admin-only）
  const isAdmin = computed(() => isSuperAdmin.value || permissions.value.has('system:manage'))
  // SSO/协同办公用户：无本地密码，隐藏修改密码入口（与角色权限无关，是身份源限制）
  const isSso = computed(() => loginType.value === 'sso' || !!user.value?.sso_subject)

  // 超管直通：role_code=super_admin 自动持有全部权限（即使 permissions 异常为空也放行）。
  // 组件层统一用 hasPermission / hasAnyPermission，无需再单独判断 isSuperAdmin / isAdmin
  function hasPermission(code: string): boolean {
    return isSuperAdmin.value || permissions.value.has(code)
  }
  function hasAnyPermission(codes: string[]): boolean {
    return isSuperAdmin.value || codes.some(c => permissions.value.has(c))
  }

  // 统一写入 store + localStorage（单一数据源，避免守卫读 localStorage 与 store 漂移）
  function setUser(u: UserInfo) {
    user.value = u
    localStorage.setItem(STORAGE_KEYS.user, JSON.stringify(u))
    // 租户外观绑定：品牌主色（登录/刷新即套用）
    if (u.tenant_brand) {
      setActiveBrand({ id: u.tenant_code || 'default', ...u.tenant_brand })
    }
    // 主题：非超管强制租户主题（含刷新）；超管由切换器管理（initTheme 读 localStorage 偏好），setUser 不覆盖、防刷新回退
    if (u.role_code !== 'super_admin') {
      applyTheme(u.tenant_theme || 'default')
    }
  }

  // 旧 localStorage（迁移前无 permissions 字段）需刷新；main.ts bootstrap 会触发 fetchUser
  const needsRefresh = computed(() => !!user.value && !Array.isArray(user.value.permissions))

  // 启动期会话校验完成信号：main.ts bootstrap 调 fetchUser 校验旧登录态，守卫在放行
  // 需要登录/权限的路由前必须等它结束——否则初始导航拿着 localStorage 旧快照放行、
  // 随后校验失败清空登录态，会渲染出「无用户名、菜单全空、又不跳登录」的空壳页
  let resolveBootstrapAuth: () => void = () => {}
  const bootstrapAuth = new Promise<void>(resolve => {
    resolveBootstrapAuth = resolve
  })
  function finishBootstrapAuth() {
    resolveBootstrapAuth()
  }
  function waitBootstrapAuth() {
    return bootstrapAuth
  }

  async function login(username: string, password: string, captcha?: { captcha_id: string; captcha_code: string }) {
    const res = await apiLogin(username, password, captcha)
    const data = res.data
    token.value = data.access_token
    setUser(data.user)
    localStorage.setItem(STORAGE_KEYS.token, data.access_token)
    localStorage.setItem(STORAGE_KEYS.loginType, 'local')
    loginType.value = 'local'
    dept.value = null
    localStorage.removeItem(STORAGE_KEYS.ssoDept)
    localStorage.removeItem(STORAGE_KEYS.portalHome)
  }

  /** 体验版注册：成功即登录（返回与登录同构） */
  async function register(username: string, password: string, display_name?: string, captcha?: { captcha_id: string; captcha_code: string }) {
    const res = await apiRegister(username, password, display_name, captcha)
    const data = res.data
    token.value = data.access_token
    setUser(data.user)
    localStorage.setItem(STORAGE_KEYS.token, data.access_token)
    localStorage.setItem(STORAGE_KEYS.loginType, 'local')
    loginType.value = 'local'
    dept.value = null
  }

  async function ssoLogin(code: string, redirect_uri: string) {
    const res = await apiSsoLogin(code, redirect_uri)
    const data = res.data
    token.value = data.access_token
    setUser(data.user)
    dept.value = data.dept
    localStorage.setItem(STORAGE_KEYS.token, data.access_token)
    localStorage.setItem(STORAGE_KEYS.loginType, 'sso')
    loginType.value = 'sso'
    if (data.home) localStorage.setItem(STORAGE_KEYS.portalHome, data.home)
    if (data.dept) localStorage.setItem(STORAGE_KEYS.ssoDept, JSON.stringify(data.dept))
    else localStorage.removeItem(STORAGE_KEYS.ssoDept)
  }

  // xhbt1 认证中心 OAuth 登录：回调页拿 code 换登录态（redirect_uri 在后端配置）
  async function oauthLogin(code: string) {
    const res = await apiOauthExchange(code)
    const data = res.data
    token.value = data.access_token
    setUser(data.user)
    dept.value = data.dept
    localStorage.setItem(STORAGE_KEYS.token, data.access_token)
    localStorage.setItem(STORAGE_KEYS.loginType, 'oauth')
    loginType.value = 'oauth'
    if (data.home) localStorage.setItem(STORAGE_KEYS.portalHome, data.home)
    if (data.dept) localStorage.setItem(STORAGE_KEYS.ssoDept, JSON.stringify(data.dept))
    else localStorage.removeItem(STORAGE_KEYS.ssoDept)
  }

  // 新2（协同办公）伪单点登录
  async function cosLogin(cosToken: string, cosSource: string) {
    const res = await apiCosLogin(cosToken, cosSource)
    const data = res.data
    token.value = data.access_token
    setUser(data.user)
    localStorage.setItem(STORAGE_KEYS.token, data.access_token)
    localStorage.setItem(STORAGE_KEYS.loginType, 'cos')
    loginType.value = 'cos'
    dept.value = null
    localStorage.removeItem(STORAGE_KEYS.ssoDept)
    localStorage.removeItem(STORAGE_KEYS.portalHome)
  }

  // 嵌入协同免登录落地：collab-session 签发的 station-login 票据换取登录态（文档中台用户）
  async function embedExchange(loginTicket: string) {
    const res = await apiEmbedExchange(loginTicket)
    const data = res.data
    token.value = data.access_token
    setUser(data.user)
    localStorage.setItem(STORAGE_KEYS.token, data.access_token)
    localStorage.setItem(STORAGE_KEYS.loginType, 'sso')
    loginType.value = 'sso'
    dept.value = null
    localStorage.removeItem(STORAGE_KEYS.ssoDept)
    localStorage.removeItem(STORAGE_KEYS.portalHome)
  }

  async function fetchUser() {
    try {
      const res = await getMe()
      setUser(res.data)
    } catch {
      // 会话校验失败（401 过期 / 后端不可达 / 超时）：本地登录态不可信。
      // handle401 按 login_type 跳对应登录页（必须在 logout 抹掉 login_type 之前调用，
      // 否则 SSO/OAuth/COS 用户会被错送到本地登录页），logout 同步清空 store 状态
      handle401()
      logout()
    }
  }

  // 注销：清空状态。返回「退出前的 login_type」，供调用方决定退出跳转目标
  function logout(): string {
    const lt = localStorage.getItem(STORAGE_KEYS.loginType) || ''
    token.value = ''
    user.value = null
    dept.value = null
    loginType.value = ''
    localStorage.removeItem(STORAGE_KEYS.token)
    localStorage.removeItem(STORAGE_KEYS.user)
    localStorage.removeItem(STORAGE_KEYS.loginType)
    localStorage.removeItem(STORAGE_KEYS.ssoDept)
    return lt
  }

  return {
    token,
    user,
    dept,
    isLoggedIn,
    permissions,
    isSuperAdmin,
    isAdmin,
    isSso,
    needsRefresh,
    hasPermission,
    hasAnyPermission,
    setUser,
    login,
    register,
    ssoLogin,
    oauthLogin,
    cosLogin,
    embedExchange,
    fetchUser,
    logout,
    finishBootstrapAuth,
    waitBootstrapAuth,
  }
})
