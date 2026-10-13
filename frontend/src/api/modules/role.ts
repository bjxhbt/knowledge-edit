import request from '../request'

export interface RoleInfo {
  id: string
  name: string
  code: string
  description: string | null
  permissions: string[]
  is_system: boolean
  user_count: number
  created_at: string
  updated_at: string
}

export interface PermissionMeta {
  code: string
  name: string
  description: string
  group: string
}

export function listRoles() {
  return request.get<RoleInfo[]>('/roles')
}

export function getPermissions() {
  return request.get<PermissionMeta[]>('/roles/permissions')
}

export function createRole(data: { name: string; code: string; description?: string; permissions: string[] }) {
  return request.post<RoleInfo>('/roles', data)
}

export function updateRole(
  id: string,
  data: {
    name?: string
    description?: string
    permissions?: string[]
  },
) {
  return request.patch<RoleInfo>(`/roles/${id}`, data)
}

export function deleteRole(id: string) {
  return request.delete(`/roles/${id}`)
}
