import request from '../request'

export interface ClassifItem {
  id: number
  dict_type: string
  label: string
  description: string | null
  parent_id: number | null
  sort_order: number
  is_active: boolean
}

export interface ClassifGroup {
  id: number
  dict_type: string
  label: string
  description: string | null
  sort_order: number
  is_active: boolean
  children: ClassifItem[]
}

export interface ClassifItemIn {
  dict_type: string
  label: string
  description?: string | null
  parent_id?: number | null
  sort_order?: number
  is_active?: boolean
}

export interface ClassifItemUpdate {
  label?: string | null
  description?: string | null
  parent_id?: number | null
  sort_order?: number | null
  is_active?: boolean | null
}

export function getClassificationTree(params?: { dict_type?: string; include_inactive?: boolean }) {
  return request.get<ClassifGroup[]>('/classifications/tree', {
    params: params || {},
  })
}

export function getClassificationList(params: { dict_type: string; parent_id?: number | null; include_inactive?: boolean }) {
  return request.get<ClassifItem[]>('/classifications/list', { params })
}

export function createClassificationItem(data: ClassifItemIn) {
  return request.post<ClassifItem>('/classifications/', data)
}

export function updateClassificationItem(id: number, data: ClassifItemUpdate) {
  return request.put<ClassifItem>(`/classifications/${id}`, data)
}

export function deactivateClassificationItem(id: number) {
  return request.put<ClassifItem>(`/classifications/${id}/deactivate`)
}

export function activateClassificationItem(id: number) {
  return request.put<ClassifItem>(`/classifications/${id}/activate`)
}

export function deleteClassificationItem(id: number) {
  return request.delete<{ ok: boolean; message: string }>(`/classifications/${id}`)
}
