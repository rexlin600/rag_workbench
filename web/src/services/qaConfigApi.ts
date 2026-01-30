/**
 * 知识问答默认配置 API 服务
 */
import api from './axios'

// 提示词模板配置
export interface PromptTemplateConfig {
  id: number
  template_name: string
  template_type: number
  system_prompt: string
  user_prompt_template: string
  is_default: boolean
  is_enabled: boolean
}

// LLM 配置参数
export interface LLMParameterConfig {
  name: string
  label?: string
  type: string
  widget?: string
  min?: number
  max?: number
  step?: number
  default?: any
  options?: Array<{ value: any; label: string }>
  description?: string
}

// LLM 配置
export interface LLMConfigItem {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  description: string | null
  parameters: LLMParameterConfig[]
  is_enabled: boolean
}

// 知识问答默认配置
export interface QAConfigDefaults {
  id: string
  created_at: string
  updated_at: string

  // 提示词配置
  prompt_template: PromptTemplateConfig

  // LLM 配置
  llm_config: {
    id: number
    model_id: number
    model_name: string
    provider: string
    provider_display_name: string
    model_display_name: string
    description: string | null
    parameters: Record<string, any>
  }

  // 检索配置
  retrieve_n?: number
  top_k?: number
  similarity_threshold?: number
  enable_rerank?: boolean
  rerank_model_id?: number | null
  rerank_top_n?: number
  rerank_threshold?: number

  // Rerank 模型信息
  rerank_model?: {
    id: number
    provider: string
    provider_display_name: string
    model_name: string
    model_display_name: string
    description?: string | null
  }

  // LLM 参数（调用时的参数覆盖）
  llm_parameters?: Record<string, any>
}

// 更新请求
export interface UpdateQAConfigDefaultsRequest {
  prompt_template_id?: number
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  // 检索配置
  retrieve_n?: number
  top_k?: number
  similarity_threshold?: number
  // Rerank 配置
  enable_rerank?: boolean
  rerank_model_id?: number | null
  rerank_top_n?: number
  rerank_threshold?: number
}

export interface QAConfigDefaultsResponse {
  success: boolean
  message?: string
  data: QAConfigDefaults
}

/**
 * 获取知识问答默认配置
 */
export async function getQAConfigDefaults(): Promise<QAConfigDefaultsResponse> {
  const response = await api.get<QAConfigDefaultsResponse>(
    '/api/v1/qa-config/defaults'
  )
  return response
}

/**
 * 更新知识问答默认配置
 */
export async function updateQAConfigDefaults(
  data: UpdateQAConfigDefaultsRequest
): Promise<QAConfigDefaultsResponse> {
  const response = await api.put<QAConfigDefaultsResponse>(
    '/api/v1/qa-config/defaults',
    data
  )
  return response
}

/**
 * 重置知识问答默认配置
 */
export async function resetQAConfigDefaults(): Promise<QAConfigDefaultsResponse> {
  const response = await api.post<QAConfigDefaultsResponse>(
    '/api/v1/qa-config/defaults/reset'
  )
  return response
}
