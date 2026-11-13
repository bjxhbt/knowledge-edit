import { editorHttp } from '../client'

// 送审单：送审批阅流程的状态唯一事实源（pending/submitted 为活跃态）
export type ReviewStatus = 'pending' | 'submitted' | 'done' | 'cancelled'

export interface ReviewRequestOut {
  id: string
  document_id: string
  requester_id: string
  requester_name: string | null
  reviewer_id: string
  reviewer_name: string | null
  status: ReviewStatus
  message: string | null
  baseline_version_id: string | null
  track_version_id: string | null
  resolved_at: string | null
  created_at: string
  updated_at: string
}

export interface PendingReviewOut {
  id: string
  document_id: string
  document_title: string
  requester_id: string
  requester_name: string | null
  message: string | null
  created_at: string
}

/** 送审选人结果：本地用户 / 主平台用户（SSO 部门树，后端按 userNo 自动建档） */
export type PickedReviewer = { kind: 'local'; id: string; name: string } | { kind: 'platform'; userNo: string; username?: string | null; nickname?: string | null; name: string }

/** 送审：选定批阅人 + 留言；content_html 用于送审前定格工作稿 */
export function sendReview(
  docId: string,
  data: {
    reviewer_id?: string
    platform_reviewer?: { userNo: string; username?: string | null; nickname?: string | null }
    message?: string
    content_html?: string
  },
) {
  return editorHttp().post<ReviewRequestOut>(`/documents/${docId}/review-requests`, data)
}

/** 当前活跃送审单（pending/submitted），无则 null */
export function getActiveReview(docId: string) {
  return editorHttp().get<ReviewRequestOut | null>(`/documents/${docId}/review-requests/active`)
}

/** 作者撤回送审（仅 pending） */
export function cancelReview(docId: string, reviewId: string) {
  return editorHttp().post<ReviewRequestOut>(`/documents/${docId}/review-requests/${reviewId}/cancel`)
}

/** 批阅人提交批阅；content_html 与基线相同或缺省视为「已阅无修订」 */
export function submitReview(docId: string, reviewId: string, data: { content_html?: string } = {}) {
  return editorHttp().post<ReviewRequestOut>(`/documents/${docId}/review-requests/${reviewId}/submit`, data)
}

/** 待我批阅列表（跨文档，pending 且我是批阅人） */
export function myPendingReviews() {
  return editorHttp().get<PendingReviewOut[]>('/reviews/my-pending')
}
