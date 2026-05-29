import api from '../axios'

export interface SimilaritySearchRequest {
  query: string
  top_k?: number
  score_threshold?: number
  collection?: string
  enable_rerank?: boolean
  rerank_top_n?: number
  rerank_model_id?: number
}

export interface SearchResult {
  doc_id: string
  title: string | null
  raw_content: string
  score: number
}

export interface RerankSearchResult {
  doc_id: string
  title: string | null
  raw_content: string
  score: number
  relevance_score: number
}

export async function similaritySearch(request: SimilaritySearchRequest): Promise<{
  results: SearchResult[] | RerankSearchResult[]
  total: number
}> {
  const res = await api.post<{ success: boolean; data: any }>('/api/v1/similarity-search', request)
  return res.data
}
