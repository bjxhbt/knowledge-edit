import request from '../request'

/** 部门节点（平铺） */
export interface DepartmentInfo {
  id: string
  name: string
  code: string
  parent_id: string | null
  tenant_id: string
  sso_subject: string | null
  path: string
  is_active: boolean
  sort_order: number
  member_count: number
}

/** 部门树节点（含 children） */
export interface DepartmentTreeNode extends DepartmentInfo {
  children: DepartmentTreeNode[]
}

/** 部门成员 */
export interface DepartmentMember {
  user_id: string
  username: string
  display_name: string | null
  is_active: boolean
  department_id: string
  department_name: string
  /** 与用户管理列表对齐：角色显示名、账号来源（local/sso/cos）、创建时间 */
  role?: string | null
  source?: string
  created_at?: string
}

/** 获取部门树（管理端） */
export function getDepartmentTree(params?: { tenant_id?: string; include_inactive?: boolean }) {
  return request.get<DepartmentTreeNode[]>('/departments/tree', { params })
}

/** 获取平铺部门列表 */
export function getDepartmentList(params?: { tenant_id?: string; include_inactive?: boolean }) {
  return request.get<DepartmentInfo[]>('/departments/list', { params })
}

/** 新建部门入参 */
export interface DepartmentCreateData {
  name: string
  /** 已不在页面填写；缺省由后端自动生成（保持租户内唯一） */
  code?: string
  parent_id?: string | null
  tenant_id?: string | null
  sso_subject?: string | null
  sort_order?: number
  is_active?: boolean
}

/** 新建部门 */
export function createDepartment(data: DepartmentCreateData) {
  return request.post<DepartmentInfo>('/departments/', data)
}

/** 编辑部门入参（部分字段可选） */
export interface DepartmentUpdateData {
  name?: string
  code?: string
  sso_subject?: string | null
  sort_order?: number
  is_active?: boolean
  /** 变更所属租户（仅超管）：子树部门与成员用户整体迁移到目标租户 */
  tenant_id?: string
}

/** 编辑部门 */
export function updateDepartment(id: string, data: DepartmentUpdateData) {
  return request.put<DepartmentInfo>(`/departments/${id}`, data)
}

/** 移动部门（换父节点；parent_id=null 表示移到顶层） */
export function moveDepartment(id: string, parent_id: string | null) {
  return request.put<DepartmentInfo>(`/departments/${id}/move`, { parent_id })
}

/** 删除部门（有子部门/有成员时后端拒绝） */
export function deleteDepartment(id: string) {
  return request.delete(`/departments/${id}`)
}

/** 部门成员列表 */
export function listDepartmentMembers(id: string) {
  return request.get<DepartmentMember[]>(`/departments/${id}/members`)
}

/** 添加/变更成员（一期一人一部门，已有部门则整体替换） */
export function addDepartmentMember(id: string, user_id: string) {
  return request.put<DepartmentMember>(`/departments/${id}/members`, { user_id })
}

/** 移除成员（仅解除关联，不删用户） */
export function removeDepartmentMember(id: string, user_id: string) {
  return request.delete(`/departments/${id}/members/${user_id}`)
}

/** 只读部门平铺列表（文章表单选部门用，knowledge:use 即可访问） */
export function getDepartmentListReadonly(params?: { include_inactive?: boolean }) {
  return request.get<Omit<DepartmentInfo, 'member_count'>[]>('/departments/readonly/tree', { params })
}
