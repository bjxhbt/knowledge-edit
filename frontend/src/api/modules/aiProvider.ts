import request from '../request'

export interface AIProvider {
  id: string
  name: string
  api_base: string
  api_key: string
  default_model: string
  is_active: boolean
  timeout_chat: number
  timeout_stream: number
  timeout_metadata: number
  temperature: number
  top_p: number
  num_ctx: number
  num_predict: number
  scene_overrides: Record<string, any> | null
  created_at: string | null
  updated_at: string | null
}

export interface EmbeddingProvider {
  id: string
  name: string
  api_base: string
  api_key: string
  model: string
  is_active: boolean
  timeout: number
  created_at: string | null
  updated_at: string | null
}

export interface ModelItem {
  id: string
  object: string
  owned_by?: string
}

// ---- Chat Provider ----

export function listProviders() {
  return request.get<AIProvider[]>('/config/ai/providers')
}

export function createProvider(data: { name: string; api_base: string; api_key?: string; default_model: string; is_active?: boolean; timeout_chat?: number; timeout_stream?: number; timeout_metadata?: number; temperature?: number; top_p?: number; num_ctx?: number; num_predict?: number; scene_overrides?: Record<string, any> | null }) {
  return request.post<AIProvider>('/config/ai/providers', data)
}

export function updateProvider(
  id: string,
  data: {
    name?: string
    api_base?: string
    api_key?: string
    default_model?: string
    timeout_chat?: number
    timeout_stream?: number
    timeout_metadata?: number
    temperature?: number
    top_p?: number
    num_ctx?: number
    num_predict?: number
    scene_overrides?: Record<string, any> | null
  },
) {
  return request.put<AIProvider>(`/config/ai/providers/${id}`, data)
}

export function deleteProvider(id: string) {
  return request.delete(`/config/ai/providers/${id}`)
}

export function activateProvider(id: string) {
  return request.put<AIProvider>(`/config/ai/providers/${id}/activate`)
}

export function testProviderConnection(id: string) {
  return request.post<{ ok: boolean; models_count: number }>(`/config/ai/providers/${id}/test`)
}

export function fetchProviderModels(id: string) {
  return request.get<ModelItem[]>(`/config/ai/providers/${id}/models`)
}

// ---- Embedding Provider ----

export function listEmbProviders() {
  return request.get<EmbeddingProvider[]>('/config/ai/emb-providers')
}

export function createEmbProvider(data: { name: string; api_base: string; api_key?: string; model?: string; is_active?: boolean; timeout?: number }) {
  return request.post<EmbeddingProvider>('/config/ai/emb-providers', data)
}

export function updateEmbProvider(
  id: string,
  data: {
    name?: string
    api_base?: string
    api_key?: string
    model?: string
    timeout?: number
  },
) {
  return request.put<EmbeddingProvider>(`/config/ai/emb-providers/${id}`, data)
}

export function deleteEmbProvider(id: string) {
  return request.delete(`/config/ai/emb-providers/${id}`)
}

/** 激活 embedding provider；force=true 跳过维度检测强制激活（维度不一致时后端返回 409 警告） */
export function activateEmbProvider(id: string, force = false) {
  return request.put<EmbeddingProvider>(`/config/ai/emb-providers/${id}/activate`, undefined, {
    params: { force },
  })
}

export function testEmbProviderConnection(id: string) {
  return request.post<{ ok: boolean; dimensions: number }>(`/config/ai/emb-providers/${id}/test`)
}

export function fetchEmbProviderModels(id: string) {
  return request.get<ModelItem[]>(`/config/ai/emb-providers/${id}/models`)
}

// ---- Rerank Provider ----

export interface RerankProvider {
  id: string
  name: string
  api_base: string
  api_key: string
  model: string
  is_active: boolean
  timeout: number
  candidate_n: number
  top_k: number
  created_at: string | null
  updated_at: string | null
}

export function listRerankProviders() {
  return request.get<RerankProvider[]>('/config/ai/rerank-providers')
}

export function createRerankProvider(data: { name: string; api_base: string; api_key?: string; model?: string; is_active?: boolean; timeout?: number; candidate_n?: number; top_k?: number }) {
  return request.post<RerankProvider>('/config/ai/rerank-providers', data)
}

export function updateRerankProvider(
  id: string,
  data: {
    name?: string
    api_base?: string
    api_key?: string
    model?: string
    timeout?: number
    candidate_n?: number
    top_k?: number
  },
) {
  return request.put<RerankProvider>(`/config/ai/rerank-providers/${id}`, data)
}

export function deleteRerankProvider(id: string) {
  return request.delete(`/config/ai/rerank-providers/${id}`)
}

export function activateRerankProvider(id: string) {
  return request.put<RerankProvider>(`/config/ai/rerank-providers/${id}/activate`)
}

export function testRerankProviderConnection(id: string) {
  return request.post<{ ok: boolean; results_count: number }>(`/config/ai/rerank-providers/${id}/test`)
}

export function fetchRerankProviderModels(id: string) {
  return request.get<ModelItem[]>(`/config/ai/rerank-providers/${id}/models`)
}

// ---- Correction Provider ----

export interface CorrectionProvider {
  id: string
  name: string
  api_base: string
  timeout: number
  is_active: boolean
  created_at: string | null
  updated_at: string | null
}

export function listCorrectionProviders() {
  return request.get<CorrectionProvider[]>('/config/ai/correction-providers')
}

export function createCorrectionProvider(data: { name: string; api_base: string; timeout?: number }) {
  return request.post<CorrectionProvider>('/config/ai/correction-providers', data)
}

export function updateCorrectionProvider(id: string, data: { name?: string; api_base?: string; timeout?: number }) {
  return request.put<CorrectionProvider>(`/config/ai/correction-providers/${id}`, data)
}

export function deleteCorrectionProvider(id: string) {
  return request.delete(`/config/ai/correction-providers/${id}`)
}

export function activateCorrectionProvider(id: string) {
  return request.put<CorrectionProvider>(`/config/ai/correction-providers/${id}/activate`)
}

export function testCorrectionProviderConnection(id: string) {
  return request.post<{ ok: boolean; model_id: string; loaded: boolean }>(`/config/ai/correction-providers/${id}/test`)
}
