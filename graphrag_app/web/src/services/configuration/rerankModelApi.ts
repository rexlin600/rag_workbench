import platformApi from '../platformApi'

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
  const res = await platformApi.get<{ items: RerankModel[] }>('/api/v1/configuration/rerank-models')
  return res.items ?? []
}
