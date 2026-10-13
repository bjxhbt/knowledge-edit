import type { UserInfo } from '../api/modules/auth'

export const KNOWLEDGE_MENU_PERMISSIONS = {
  search: 'search:use',
  knowledgeBase: 'kb:manage',
  searchTerms: 'search_term:manage',
} as const

type PermissionChecker = (code: string) => boolean

/**
 * 判断当前用户是否为超级管理员，超级管理员默认拥有全部菜单入口。
 */
function isSuperAdmin(user: UserInfo | null) {
  return user?.role_code === 'super_admin'
}

/**
 * 判断文件库检索菜单是否显示。
 */
export function canShowKnowledgeSearch(user: UserInfo | null, hasPermission: PermissionChecker) {
  return isSuperAdmin(user) || hasPermission(KNOWLEDGE_MENU_PERMISSIONS.search)
}

/**
 * 判断知识库菜单是否显示。
 */
export function canShowKnowledgeBase(user: UserInfo | null, hasPermission: PermissionChecker) {
  return isSuperAdmin(user) || hasPermission(KNOWLEDGE_MENU_PERMISSIONS.knowledgeBase)
}

/**
 * 判断检索词管理菜单是否显示。
 */
export function canShowSearchTermManage(user: UserInfo | null, hasPermission: PermissionChecker) {
  return isSuperAdmin(user) || hasPermission(KNOWLEDGE_MENU_PERMISSIONS.searchTerms)
}

/**
 * 判断是否显示知识库相关菜单分组。
 */
export function canShowAnyKnowledgeMenu(user: UserInfo | null, hasPermission: PermissionChecker) {
  return canShowKnowledgeSearch(user, hasPermission) || canShowKnowledgeBase(user, hasPermission) || canShowSearchTermManage(user, hasPermission)
}
