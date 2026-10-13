import { fetchWithAuth } from '../request'

export interface ProofreadIssue {
  position: string
  type: string
  original: string
  suggestion: string
  severity: '高' | '中' | '低' | 'high' | 'medium' | 'low'
  reason: string
  confidence: number
  /** runtime-only: whether this issue was matched in the document HTML */
  _matched?: boolean
  /** runtime-only: 0-based index of this issue in the array */
  _idx?: number
  /** runtime-only: adopted or ignored by user */
  _status?: 'pending' | 'adopted' | 'ignored'
}

export interface ProofreadResult {
  issues: ProofreadIssue[]
  summary: string
}

export function proofreadStream(content: string, scope: string = 'all', model?: string, docId?: string) {
  const body: Record<string, unknown> = { content, scope }
  if (model) {
    body.model = model
  }
  if (docId) {
    body.doc_id = docId
  }
  return fetchWithAuth('/api/v1/proofread/check', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export interface TokenUsage {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

export function proofreadCorrect(content: string, docId?: string) {
  const body: Record<string, unknown> = { content }
  if (docId) {
    body.doc_id = docId
  }
  return fetchWithAuth('/api/v1/proofread/correct', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).then(async r => {
    if (!r.ok) {
      const err = await r.json().catch(() => ({}))
      throw new Error(err.detail || `请求失败 (${r.status})`)
    }
    return r.json() as Promise<ProofreadResult & { record_id?: string | null }>
  })
}

export function getCorrectionStatus() {
  return fetchWithAuth('/api/v1/proofread/correction-status').then(r => r.json()) as Promise<{ available: boolean }>
}
