/**
 * LLM配置 API 服务
 */
import api from '../axios'
import type { PaginationResponse } from '@/types/common'

// Re-export PaginationResponse for convenience
export type { PaginationResponse }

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
  api_version: string | null
  region: string | null
  auth_type: string
  supports_reasoning: boolean
  supports_streaming: boolean
  supports_vision: boolean
  supports_function: boolean
  context_window: number | null
  max_input_tokens: number | null
  max_output_tokens: number | null
  default_parameters: Record<string, unknown>
  provider_extra: Record<string, unknown>
  extra_headers: Record<string, string> | null
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export interface LLMConfigCreate {
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  model_type?: string
  description?: string | null
  base_url?: string | null
  api_key_env?: string | null
  api_version?: string | null
  region?: string | null
  auth_type?: string
  supports_reasoning?: boolean
  supports_streaming?: boolean
  supports_vision?: boolean
  supports_function?: boolean
  context_window?: number | null
  max_input_tokens?: number | null
  max_output_tokens?: number | null
  default_parameters?: Record<string, unknown>
  provider_extra?: Record<string, unknown>
  extra_headers?: Record<string, string> | null
  is_enabled?: boolean
}

export interface LLMConfigUpdate {
  provider?: string | null
  provider_display_name?: string | null
  model_name?: string | null
  model_display_name?: string | null
  model_type?: string | null
  description?: string | null
  base_url?: string | null
  api_key_env?: string | null
  api_version?: string | null
  region?: string | null
  auth_type?: string | null
  supports_reasoning?: boolean | null
  supports_streaming?: boolean | null
  supports_vision?: boolean | null
  supports_function?: boolean | null
  context_window?: number | null
  max_input_tokens?: number | null
  max_output_tokens?: number | null
  default_parameters?: Record<string, unknown> | null
  provider_extra?: Record<string, unknown> | null
  extra_headers?: Record<string, string> | null
  is_enabled?: boolean | null
}

export interface LLMConfigListResponse {
  success: boolean
  message?: string
  data: {
    items: LLMConfig[]
    pagination: PaginationResponse
  }
}

export interface LLMConfigResponse {
  success: boolean
  message?: string
  data: LLMConfig
}

export interface LLMConfigTestResponse {
  ok: boolean
  latency_ms: number | null
  sample_response: string | null
  error: string | null
}

/**
 * 分页查询LLM配置列表
 */
export async function getLLMConfigs(
  page: number = 1,
  pageSize: number = 20,
  provider?: string
): Promise<LLMConfigListResponse> {
  const response = await api.get<LLMConfigListResponse>(
    '/api/v1/llm-configs',
    {
      params: {
        page,
        page_size: pageSize,
        ...(provider && { provider }),
      },
    }
  )
  return response
}

/**
 * 根据供应商和模型名称获取LLM配置详情
 */
export async function getLLMConfigByProviderAndModel(
  provider: string,
  modelName: string
): Promise<LLMConfigResponse> {
  const response = await api.get<LLMConfigResponse>(
    `/api/v1/llm-configs/${provider}/${encodeURIComponent(modelName)}`
  )
  return response
}

/**
 * 创建LLM配置
 */
export async function createLLMConfig(
  data: LLMConfigCreate
): Promise<LLMConfigResponse> {
  const response = await api.post<LLMConfigResponse>(
    '/api/v1/llm-configs',
    data
  )
  return response
}

/**
 * 更新LLM配置
 */
export async function updateLLMConfig(
  provider: string,
  modelName: string,
  data: LLMConfigUpdate
): Promise<LLMConfigResponse> {
  const response = await api.put<LLMConfigResponse>(
    `/api/v1/llm-configs/${provider}/${encodeURIComponent(modelName)}`,
    data
  )
  return response
}

/**
 * 启用LLM配置
 */
export async function enableLLMConfig(
  provider: string,
  modelName: string
): Promise<LLMConfigResponse> {
  const response = await api.patch<LLMConfigResponse>(
    `/api/v1/llm-configs/${provider}/${encodeURIComponent(modelName)}/enable`
  )
  return response
}

/**
 * 禁用LLM配置
 */
export async function disableLLMConfig(
  provider: string,
  modelName: string
): Promise<LLMConfigResponse> {
  const response = await api.patch<LLMConfigResponse>(
    `/api/v1/llm-configs/${provider}/${encodeURIComponent(modelName)}/disable`
  )
  return response
}

/**
 * 测试 LLM 配置连通性
 */
export async function testLLMConfig(
  configId: number,
  prompt?: string,
  timeout?: number
): Promise<LLMConfigTestResponse> {
  const response = await api.post<LLMConfigTestResponse>(
    `/api/v1/llm-configs/${configId}/test`,
    { prompt, timeout }
  )
  return response
}
