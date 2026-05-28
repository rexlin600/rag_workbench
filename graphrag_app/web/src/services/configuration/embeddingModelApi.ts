import platformApi from '../platformApi'

export interface EmbeddingModel {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  is_local: boolean
  description: string | null
  dimensions: number[]
  max_input_length: number | null
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export async function getEmbeddingModels(): Promise<EmbeddingModel[]> {
  const res = await platformApi.get<{ items: EmbeddingModel[] }>('/api/v1/configuration/embedding-models')
  return res.items ?? []
}
