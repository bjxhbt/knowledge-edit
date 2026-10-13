import request from '../request'

export interface InlineDiff {
  type: string
  text: string
}

export interface DiffItem {
  type: 'equal' | 'insert' | 'delete' | 'replace' | 'format'
  text_a: string | null
  text_b: string | null
  html_a?: string | null
  html_b?: string | null
  inline_diffs?: InlineDiff[]
}

export interface CompareResult {
  diffs: DiffItem[]
  stats: {
    total: number
    equal: number
    inserted: number
    deleted: number
    replaced?: number
    format_changed?: number
    similarity: number
  }
}

export function compareDocuments(textA: string, textB: string) {
  return request.post<CompareResult>('/compare/', {
    text_a: textA,
    text_b: textB,
  })
}

export function compareStoredDocuments(sourceA: { doc_id: string; version_number?: number }, sourceB: { doc_id: string; version_number?: number }) {
  return request.post<CompareResult>('/compare/documents', {
    source_a: sourceA,
    source_b: sourceB,
  })
}
