/**
 * 知识问答默认配置 API 服务
 */
import api from '../axios'

// 提示词模板配置
export interface PromptTemplateConfig {
  id: number
  template_name: string
  template_type: number
  system_prompt: string
  user_prompt_template: string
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


export interface ThinkingConfig {
  supported: boolean
  enabled_by_default: boolean
  budget: number
}

export interface AnswerLLMPreset {
  id: string
  label: string
  llm_config_id: number
  llm_parameters: Record<string, any>
  thinking?: ThinkingConfig
  is_default: boolean
}

export interface AnswerLLMConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_mode?: string
  prompt_template_id?: number
  presets?: AnswerLLMPreset[]
}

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

// 场景 LLM 配置（摘要生成、查询重写等）
export interface SceneLLMConfig {
  enabled: boolean
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_id?: number
}

export interface SummarySceneConfig extends SceneLLMConfig {
  summary_max_tokens?: number
  summary_update?: 'on_overflow' | 'every_turn'
}

export interface RewriteSceneConfig extends SceneLLMConfig {}

export interface RetrievalConfig {
  retrieve_n?: number
  top_k?: number
  similarity_threshold?: number
  enable_rerank?: boolean
  rerank_model_id?: number | null
  rerank_top_n?: number
  rerank_threshold?: number
  enable_bm25?: boolean
  query_expansion_enabled?: boolean
  query_expansion_count?: number
  rewrite_scene?: RewriteSceneConfig
  // 父子切块 Small-to-Big：命中子块后注入父块作为生成上下文
  enable_parent_context?: boolean
  parent_max_tokens?: number
}

export interface MemoryConfig {
  enabled?: boolean
  related_top_n?: number
  scan_limit_turns?: number
  relevance_min_score?: number
  dedup_threshold?: number
  coreference_detection_enabled?: boolean
  rewrite_context_min_score?: number
  summary_scene?: SummarySceneConfig
}

// 知识问答默认配置
export interface QAConfigDefaults {
  id: string
  created_at: string
  updated_at: string

  name?: string
  description?: string

  answer_llm_config: AnswerLLMConfig
  fast_llm_config?: FastLLMConfig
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
  retrieval_config?: RetrievalConfig
  memory_config?: MemoryConfig
  is_active?: boolean
}

// 问答请求扩展字段（前端调用时附加）
export interface QAChatOverride {
  preset_id?: string
  thinking_enabled?: boolean
}

export interface QAConfigDefaultsResponse {
  success: boolean
  message?: string
  data: QAConfigDefaults | null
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
