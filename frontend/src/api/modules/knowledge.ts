import request from '../request'

export interface UploadedDoc {
  id: string
  title: string
  file_key: string | null
  summary: string | null
  suggested_questions: string[] | null
  is_chunked: boolean
  chunk_count?: number
  created_at: string
  updated_at: string
}

export function uploadDocument(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return request.post<UploadedDoc>('/knowledge/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000,
  })
}

export function listUploadedDocs() {
  return request.get<UploadedDoc[]>('/knowledge/')
}

export function getUploadedDoc(id: string) {
  return request.get<UploadedDoc>(`/knowledge/${id}`)
}

export function deleteUploadedDoc(id: string) {
  return request.delete(`/knowledge/${id}`)
}

export function generateDocSummary(id: string) {
  return request.post<{ summary: string; questions: string[] }>(`/knowledge/${id}/generate-summary`)
}
