import request from '../request'

export interface PlagiarismMatch {
  matched_text: string
  source_title: string
  similarity: number
}

export interface PlagiarismChunk {
  chunk_index: number
  chunk_text: string
  is_duplicated: boolean
  matches: PlagiarismMatch[]
}

export interface PlagiarismResult {
  chunks: PlagiarismChunk[]
  duplicated_count: number
  total_chunks: number
  duplicate_rate: number
  avg_similarity: number
  error?: string
}

export function checkPlagiarism(content: string, threshold = 0.7, docId?: string, contentHtml?: string) {
  return request.post<PlagiarismResult>('/plagiarism/check', {
    content,
    threshold,
    doc_id: docId || undefined,
    content_html: contentHtml || undefined,
  })
}
