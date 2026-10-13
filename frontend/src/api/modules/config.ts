import request from '../request'

export interface AIConfig {
  mode: string
  api_base: string
  api_key: string
  model: string
}

export interface ModelItem {
  id: string
  object: string
  owned_by?: string
}

export function getAIConfig() {
  return request.get<AIConfig>('/config/ai')
}

export function updateAIConfig(data: Partial<AIConfig>) {
  return request.put<AIConfig>('/config/ai', data)
}

export function listModels() {
  return request.get<ModelItem[]>('/config/ai/models')
}
