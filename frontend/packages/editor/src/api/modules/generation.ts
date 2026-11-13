import { editorHttp, editorFetch as fetchWithAuth } from '../client'

export interface TemplateItem {
  code: string
  name: string
  category: string
  description: string | null
  attribute_schema: { name: string; label: string; type: string; required: boolean }[] | null
}

export function listTemplates(category?: string) {
  return editorHttp().get<TemplateItem[]>('/templates/', { params: { category } })
}

export function getTemplate(code: string) {
  return editorHttp().get<TemplateItem>(`/templates/${code}`)
}

export function generateStream(templateCode: string, attributes: Record<string, string>, options?: { length?: string; formality?: string; detail_level?: string; lock_titles?: boolean; custom_requirements?: string }) {
  return fetchWithAuth('/api/v1/generation/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      template_code: templateCode,
      attributes,
      length: options?.length || 'medium',
      formality: options?.formality || 'formal',
      detail_level: options?.detail_level || 'balanced',
      lock_titles: options?.lock_titles ?? true,
      custom_requirements: options?.custom_requirements || '',
    }),
  })
}
