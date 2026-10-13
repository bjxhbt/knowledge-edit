import request from '../request'

export interface TenantBrand {
  primary?: string
  productName?: string
  shortName?: string
  logo?: string
}

export interface TenantAiConfig {
  chat_provider_id?: string | null
  embedding_provider_id?: string | null
  correction_provider_id?: string | null
}

export interface TenantInfo {
  id: string
  name: string
  code: string
  is_default: boolean
  brand: TenantBrand | null
  theme_id: string | null
  ai_config: TenantAiConfig | null
  is_active: boolean
  member_count: number
  created_at: string
  updated_at: string
}

export function listTenants() {
  return request.get<TenantInfo[]>('/tenants')
}

export function createTenant(data: { name: string; code: string; brand?: TenantBrand; theme_id?: string | null; is_active?: boolean }) {
  return request.post<TenantInfo>('/tenants', data)
}

export function updateTenant(
  id: string,
  data: {
    name?: string
    brand?: TenantBrand
    theme_id?: string | null
    ai_config?: TenantAiConfig
    is_active?: boolean
  },
) {
  return request.patch<TenantInfo>(`/tenants/${id}`, data)
}

export function deleteTenant(id: string) {
  return request.delete(`/tenants/${id}`)
}

export function listTenantMembers(id: string) {
  return request.get<{ id: string; username: string; display_name: string; is_active: boolean }[]>(`/tenants/${id}/members`)
}
