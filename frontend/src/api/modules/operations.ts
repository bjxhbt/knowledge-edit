import request from '../request'

export interface OperationRecord {
  id: string
  op_type: string
  input_summary: string | null
  result_summary: string | null
  metadata_: Record<string, any> | null
  created_at: string | null
}

export interface OperationTypeStats {
  count: number
  total_tokens: number
  avg_duration: number
}

export interface DailyTrendItem {
  date: string
  count: number
  tokens: number
}

export interface OperationStatistics {
  summary: {
    total_operations: number
    total_tokens: number
    today_operations: number
  }
  by_type: Record<string, OperationTypeStats>
  daily_trend: DailyTrendItem[]
}

export function listOperations(opType?: string, offset?: number, limit = 20) {
  return request.get<{ data: OperationRecord[] }>('/operations/', {
    params: { op_type: opType || undefined, offset, limit },
  })
}

export function getOperation(id: string) {
  return request.get<{ data: OperationRecord }>(`/operations/${id}`)
}

export function deleteOperation(id: string) {
  return request.delete(`/operations/${id}`)
}

export function updateOperationMetadata(id: string, metadata: Record<string, any>) {
  return request.patch(`/operations/${id}`, { metadata_: metadata })
}

export function getStatistics(startDate?: string, endDate?: string) {
  return request.get<OperationStatistics>('/operations/statistics', {
    params: { start_date: startDate || undefined, end_date: endDate || undefined },
  })
}

// --- Dashboard ---

export interface DashboardStats {
  total_documents: number
  total_articles: number
  total_users: number
  total_operations: number
  total_tokens: number
  today_operations: number
}

export function getDashboard() {
  return request.get<DashboardStats>('/operations/dashboard')
}

// --- Admin Log Management ---

export interface AdminLogRecord {
  id: string
  user_id: string
  username: string
  display_name: string | null
  op_type: string
  input_summary: string | null
  metadata_: Record<string, any> | null
  created_at: string | null
}

export interface AdminLogResponse {
  data: AdminLogRecord[]
  total: number
  page: number
  page_size: number
}

export interface AdminOperationStatistics extends OperationStatistics {}

export function getAdminLogs(params: { page?: number; page_size?: number; user_id?: string; op_type?: string; start_date?: string; end_date?: string }) {
  return request.get<AdminLogResponse>('/operations/admin/logs', { params })
}

export function getAdminStatistics(startDate?: string, endDate?: string) {
  return request.get<AdminOperationStatistics>('/operations/admin/statistics', {
    params: { start_date: startDate || undefined, end_date: endDate || undefined },
  })
}
