import request from '../request'

export interface KBConfig {
  classify_concurrency: number
  metadata_concurrency: number
  sync_concurrency: number
  chat_similarity_threshold: number
  chat_relative_cutoff: number
  search_similarity_threshold: number
  auto_sync_enabled: boolean
  chat_context_expand: number
  chat_context_max_chars: number
  hybrid_search_enabled: boolean
  keyword_top_n: number
  rrf_k: number
  rrf_semantic_weight: number
  rrf_keyword_weight: number
  freshness_enabled: boolean
  freshness_weight: number
  freshness_half_life_days: number
}

export function getKBConfig() {
  return request.get<KBConfig>('/system-config/kb')
}

export function updateKBConfig(data: Partial<KBConfig>) {
  return request.put<KBConfig>('/system-config/kb', data)
}
