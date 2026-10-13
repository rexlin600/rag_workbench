import api from '../axios'
import { normalizeListResponse, type ListResponse, type RawListResponse } from './listResponse'

export interface RerankModel {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  is_local: boolean
  description: string | null
  base_url: string | null
  api_key_env: string | null
  score_direction: string
  score_min: number | null
  score_max: number | null
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export type RerankModelListResponse = ListResponse<RerankModel>

export async function getRerankModels(
  page: number = 1,
  pageSize: number = 100
): Promise<RerankModelListResponse> {
  const res = await api.get<RawListResponse<RerankModel>>('/api/v1/rerank-configs', {
    params: { page, page_size: pageSize },
  })
  return normalizeListResponse(res)
}

export async function createRerankModel(data: Partial<RerankModel>): Promise<{ success: boolean; data: RerankModel }> {
  return api.post('/api/v1/rerank-configs', data)
}

export async function updateRerankModel(id: number, data: Partial<RerankModel>): Promise<{ success: boolean; data: RerankModel }> {
  return api.put(`/api/v1/rerank-configs/${id}`, data)
}

export async function deleteRerankModel(id: number): Promise<void> {
  await api.delete(`/api/v1/rerank-configs/${id}`)
}
