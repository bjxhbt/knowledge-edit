import { editorFetch as fetchWithAuth } from '../client'

export interface HistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatStreamParams {
  message: string
  session_id?: string
  document_id?: string
  editor_doc_id?: string
  history?: HistoryMessage[]
  model?: string
}

export function chatStream(params: ChatStreamParams & { signal?: AbortSignal }) {
  const body: Record<string, unknown> = { message: params.message }
  if (params.session_id) {
    body.session_id = params.session_id
  }
  if (params.document_id) {
    body.document_id = params.document_id
  }
  if (params.editor_doc_id) {
    body.editor_doc_id = params.editor_doc_id
  }
  if (params.history && params.history.length > 0) {
    body.history = params.history
  }
  if (params.model) {
    body.model = params.model
  }
  return fetchWithAuth('/api/v1/ai/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: params.signal,
  })
}

export async function listModels(): Promise<{ data: { id: string; name?: string }[] }> {
  const res = await fetchWithAuth('/api/v1/ai/models')
  const data = await res.json()
  return { data }
}

export function localRewriteStream(params: { selected_text: string; instruction: string; mode?: string; signal?: AbortSignal }) {
  return fetchWithAuth('/api/v1/ai/rewrite-local/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      selected_text: params.selected_text,
      instruction: params.instruction,
      mode: params.mode || 'rewrite',
    }),
    signal: params.signal,
  })
}
