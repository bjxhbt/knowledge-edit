import request from '../request'

export interface DocumentComment {
  id: string
  document_id: string
  author_id: string
  author_name: string | null
  content: string
  quote: string | null
  status: 'open' | 'resolved'
  replies: Array<{ id: string; author_id: string; author_name?: string | null; content: string; created_at: string }>
  created_at: string
  updated_at: string
}

export function listComments(docId: string, reviewRequestId?: string) {
  return request.get<DocumentComment[]>(`/documents/${docId}/comments`, {
    params: reviewRequestId ? { review_request_id: reviewRequestId } : undefined,
  })
}
export function createComment(docId: string, data: { content: string; quote?: string }) {
  return request.post<DocumentComment>(`/documents/${docId}/comments`, data)
}
export function replyComment(docId: string, commentId: string, content: string) {
  return request.post<DocumentComment>(`/documents/${docId}/comments/${commentId}/replies`, { content })
}
export function updateCommentStatus(docId: string, commentId: string, status: 'open' | 'resolved') {
  return request.patch<DocumentComment>(`/documents/${docId}/comments/${commentId}`, { status })
}
export function deleteComment(docId: string, commentId: string) {
  return request.delete(`/documents/${docId}/comments/${commentId}`)
}
