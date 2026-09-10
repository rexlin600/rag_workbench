import api from '../axios'
import { normalizeListResponse, type ListResponse, type RawListResponse } from './listResponse'

export interface LLMConfig {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  model_type: string
  description: string | null
  base_url: string | null
  api_key_env: string | null
  supports_streaming: boolean
  supports_vision: boolean
  supports_function: boolean
  supports_reasoning: boolean
  context_window: number | null
  max_input_tokens: number | null
  max_output_tokens: number | null
  default_parameters: Record<string, unknown>
  provider_extra: Record<string, unknown>
  is_enabled: boolean
  sort_order: number
  created_at: string
  updated_at: string
}

export type LLMConfigListResponse = ListResponse<LLMConfig>

export async function getLLMConfigs(
  page: number = 1,
  pageSize: number = 100
): Promise<LLMConfigListResponse> {
  const res = await api.get<RawListResponse<LLMConfig>>('/api/v1/llm-configs', {
    params: { page, page_size: pageSize },
  })
  return normalizeListResponse(res)
}

export async function createLLMConfig(data: Partial<LLMConfig>): Promise<{ success: boolean; data: LLMConfig }> {
  return api.post('/api/v1/llm-configs', data)
}

export async function updateLLMConfig(id: number, data: Partial<LLMConfig>): Promise<{ success: boolean; data: LLMConfig }> {
  return api.put(`/api/v1/llm-configs/${id}`, data)
}

export async function toggleLLMConfig(id: number, enabled: boolean): Promise<{ success: boolean; data: LLMConfig }> {
  return api.patch(`/api/v1/llm-configs/${id}/${enabled ? 'enable' : 'disable'}`)
}

export async function deleteLLMConfig(id: number): Promise<void> {
  await api.delete(`/api/v1/llm-configs/${id}`)
}

export async function reorderLLMConfigs(orders: Array<{ id: number; sort_order: number }>): Promise<void> {
  await api.patch('/api/v1/llm-configs/reorder', orders)
}
