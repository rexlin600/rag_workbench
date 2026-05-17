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


export interface AnswerLLMConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_mode?: string
  prompt_template_id?: number
}

export type EvaluationLLMConfig = AnswerLLMConfig

export interface FastLLMConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_config?: Array<{
    category: number
    enabled?: boolean
    summary_max_tokens?: number
    summary_update?: string
    prompt_template_id?: number
    prompt_template_mode?: string
  }>
}

export interface RetrievalConfig {
  retrieve_n?: number
  top_k?: number
  similarity_threshold?: number
  enable_rerank?: boolean
  rerank_model_id?: number | null
  rerank_top_n?: number
  rerank_threshold?: number
}

export interface MemoryConfig {
  enabled?: boolean
  recent_turns?: number
  denoise_enabled?: boolean
  dedup_threshold?: number
}

// 知识问答默认配置
export interface QAConfigDefaults {
  id: string
  created_at: string
  updated_at: string

  name?: string
  description?: string

  answer_llm_config: AnswerLLMConfig
  evaluation_llm_config: EvaluationLLMConfig
  fast_llm_config: FastLLMConfig
  retrieval_config: RetrievalConfig
  memory_config: MemoryConfig

  // 关联信息（可选，用于显示）
  prompt_template?: PromptTemplateConfig
  llm_config?: {
    id: number
    model_id?: number
    model_name: string
    provider: string
    provider_display_name: string
    model_display_name: string
    description: string | null
    parameters?: Record<string, any>
  }
  rerank_model?: {
    id: number
    provider: string
    provider_display_name: string
    model_name: string
    model_display_name: string
    description?: string | null
  }
}

// 更新请求
export interface UpdateQAConfigDefaultsRequest {
  name?: string
  description?: string
  answer_llm_config?: AnswerLLMConfig
  evaluation_llm_config?: EvaluationLLMConfig
  fast_llm_config?: FastLLMConfig
  retrieval_config?: RetrievalConfig
  memory_config?: MemoryConfig
  is_active?: boolean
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
