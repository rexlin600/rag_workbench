import api from '../axios'

export interface SimilaritySearchRequest {
  provider: string
  vector_db_name: string
  collection_name: string
  query_text: string
  embedding_provider: string
  embedding_model: string
  dimension?: number
  top_k?: number
  threshold?: number
  metric_type?: string
  enable_bm25?: boolean
  rerank_provider?: string
  rerank_model?: string
  recall_top_k?: number
  rerank_top_n?: number
  rerank_threshold?: number
  enable_hybrid_search?: boolean
  hybrid_fallback_strategy?: string
}

export interface SearchResultItem {
  id: string
  content: string
  score: number
  rank: number
  metadata?: Record<string, any>
  custom_fields?: Record<string, any>
  original_score?: number
  original_raw_score?: number
  rerank_score?: number
  rerank_rank?: number
  score_delta?: number
  rank_delta?: number
}

export interface SimilaritySearchResponse {
  results: SearchResultItem[]
  total: number
  model_used?: string
  recall_count?: number
  search_latency_ms?: number
  rerank_tokens?: number
}

export async function similaritySearch(request: SimilaritySearchRequest): Promise<{
  success: boolean
  data: SimilaritySearchResponse
}> {
  const res = await api.post<{ success: boolean; data: SimilaritySearchResponse }>('/api/v1/similarity-search', request)
  return res
}
