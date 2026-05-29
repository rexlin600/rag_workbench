import api from '../axios'

export interface RerankModel {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  is_local: boolean
  description: string | null
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export async function getRerankModels(): Promise<RerankModel[]> {
  const res = await api.get<{ success: boolean; data: RerankModel[] }>('/api/v1/rerank-configs')
  return res.data ?? []
}
