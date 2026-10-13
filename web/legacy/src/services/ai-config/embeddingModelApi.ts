import api from '../axios'
import { normalizeListResponse, type ListResponse, type RawListResponse } from './listResponse'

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
  base_url: string | null
  api_key_env: string | null
  tokenizer_path: string | null
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export type EmbeddingModelListResponse = ListResponse<EmbeddingModel>

export async function getEmbeddingModels(
  page: number = 1,
  pageSize: number = 100
): Promise<EmbeddingModelListResponse> {
  const res = await api.get<RawListResponse<EmbeddingModel>>('/api/v1/embedding-configs', {
    params: { page, page_size: pageSize },
  })
  return normalizeListResponse(res)
}

export async function createEmbeddingModel(data: Partial<EmbeddingModel>): Promise<{ success: boolean; data: EmbeddingModel }> {
  return api.post('/api/v1/embedding-configs', data)
}

export async function updateEmbeddingModel(id: number, data: Partial<EmbeddingModel>): Promise<{ success: boolean; data: EmbeddingModel }> {
  return api.put(`/api/v1/embedding-configs/${id}`, data)
}

export async function toggleEmbeddingModel(id: number, enabled: boolean): Promise<{ success: boolean; data: EmbeddingModel }> {
  return api.put(`/api/v1/embedding-configs/${id}`, { is_enabled: enabled })
}

export async function deleteEmbeddingModel(id: number): Promise<void> {
  await api.delete(`/api/v1/embedding-configs/${id}`)
}

export async function getLocalEmbeddingModels(
  page: number = 1,
  pageSize: number = 100
): Promise<EmbeddingModelListResponse> {
  const res = await getEmbeddingModels(page, pageSize)
  return {
    success: res.success,
    message: res.message,
    data: {
      items: (res.data.items || []).filter((m) => m.is_local),
      pagination: res.data.pagination,
    },
  }
}
