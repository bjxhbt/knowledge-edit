/**
 * 本系统 localStorage key 统一命名空间
 *
 * 本系统与主平台同源部署（主平台在根路径 /，本系统在 /kht/），localStorage 按 origin
 * 共享、不按路径隔离。裸 key（如 user/token）会被主平台或其他同源子系统覆盖，导致
 * 登录态错乱（右上角人名丢失、管理员页面不可入）。所有 key 统一加 __aiga_ 前缀
 * （对齐 stores/ui.ts 的 __ui_ 风格）做物理隔离。
 */
const PREFIX = '__aiga_'

export const STORAGE_KEYS = {
  token: PREFIX + 'token',
  user: PREFIX + 'user',
  loginType: PREFIX + 'login_type',
  ssoDept: PREFIX + 'sso_dept',
  portalHome: PREFIX + 'portal_home',
  rememberUsername: PREFIX + 'remember-username',
  savedUsername: PREFIX + 'saved-username',
  aiCustomTemplates: PREFIX + 'ai-custom-templates',
} as const
