import request from '../request'

export interface PromptTemplate {
  id: string
  code: string
  name: string
  category: string
  description: string
  content: string
  variable_schema: Array<{
    name: string
    label: string
    type: string
    required: boolean
  }> | null
  is_active: boolean
  is_builtin: boolean
  sort_order: number
  created_at: string | null
  updated_at: string | null
}

export interface Category {
  code: string
  label: string
}

export function listTemplates(category?: string) {
  const params = category ? { category } : {}
  return request.get<PromptTemplate[]>('/prompt-templates', { params })
}

export function getTemplate(code: string) {
  return request.get<PromptTemplate>(`/prompt-templates/${code}`)
}

export function updateTemplate(
  code: string,
  data: {
    name?: string
    description?: string
    content?: string
    is_active?: boolean
  },
) {
  return request.put<PromptTemplate>(`/prompt-templates/${code}`, data)
}

export function resetTemplate(code: string) {
  return request.post<PromptTemplate>(`/prompt-templates/${code}/reset`)
}

export function listCategories() {
  return request.get<Category[]>('/prompt-templates/categories')
}
