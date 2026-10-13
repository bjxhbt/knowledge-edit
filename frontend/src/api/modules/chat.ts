import request from '../request'

export interface ChatSessionItem {
  id: string
  title: string | null
  document_id: string | null
  session_type: string
  is_archived: boolean
  created_at: string
  updated_at: string
}

export interface ChatMessageItem {
  id: string
  session_id: string
  role: string
  content: string
  metadata_: Record<string, unknown> | null
}

export function listSessions() {
  return request.get<ChatSessionItem[]>('/chat/sessions')
}

export function createSession(data?: { title?: string; document_id?: string; session_type?: string }) {
  return request.post<ChatSessionItem>('/chat/sessions', data || {})
}

export function getSessionMessages(sessionId: string) {
  return request.get<ChatMessageItem[]>(`/chat/sessions/${sessionId}/messages`)
}

export function updateSession(sessionId: string, data: { title?: string; is_archived?: boolean }) {
  return request.patch<ChatSessionItem>(`/chat/sessions/${sessionId}`, data)
}

export function deleteSession(sessionId: string) {
  return request.delete(`/chat/sessions/${sessionId}`)
}

export function appendMessage(sessionId: string, data: { role: string; content: string; metadata_?: Record<string, unknown> }) {
  return request.post<ChatMessageItem>(`/chat/sessions/${sessionId}/messages`, data)
}

export function deleteMessage(sessionId: string, messageId: string) {
  return request.delete(`/chat/sessions/${sessionId}/messages/${messageId}`)
}

export function generateSessionTitle(sessionId: string, message: string) {
  return request.post<{ title: string }>(`/chat/sessions/${sessionId}/generate-title`, { message })
}
