import api from '../axios'

export interface SearchConfig {
  id: number
  name: string
  description: string | null
  vector_db_name: string
  provider_config: Record<string, unknown>
  default_collection: string | null
  default_top_k: number
  default_score_threshold: number
  is_active: boolean
  created_at: string
  updated_at: string
}

export async function getSearchConfigs(): Promise<SearchConfig[]> {
  const res = await api.get<{ success: boolean; data: SearchConfig[] }>('/api/v1/search-configs')
  return res.data ?? []
}

export async function getActiveSearchConfig(): Promise<SearchConfig> {
  const res = await api.get<{ success: boolean; data: SearchConfig }>('/api/v1/search-configs/active')
  return res.data
}

export async function activateSearchConfig(id: number): Promise<SearchConfig> {
  const res = await api.patch<{ success: boolean; data: SearchConfig }>(`/api/v1/search-configs/${id}/activate`)
  return res.data
}
