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
  enabled_by_default?: boolean
  budget?: number
}

export interface AnswerLLMPreset {
  id: string
  label: string
  llm_config_id: number
  llm_parameters: Record<string, any>
  thinking?: ThinkingConfig
  is_default: boolean
  prompt_template_id?: number
}

export interface AnswerLLMConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_mode?: string
  prompt_template_id?: number
  presets?: AnswerLLMPreset[]
}

// 场景 LLM 配置（摘要生成、查询重写等）
export interface SceneLLMConfig {
  enabled: boolean
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_id?: number
  prompt_template_mode?: string
}

export interface SummarySceneConfig extends SceneLLMConfig {
  summary_max_tokens?: number
  summary_update?: 'on_overflow' | 'every_turn'
}

export interface RewriteSceneConfig extends SceneLLMConfig {}

export interface GradingSceneConfig extends SceneLLMConfig {}

export interface CRAGConfig {
  enabled: boolean
  max_correction_rounds?: number
}

export interface AdaptiveRoutingConfig {
  enabled: boolean
}

export interface WebSearchFallbackConfig {
  enabled: boolean
  web_search_config_id?: number | null
  max_results?: number
}

export interface ConflictCheckConfig {
  enabled: boolean
  top_k_to_check?: number
  llm_config_id?: number | null
}

export interface ExpansionSceneConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
}

export interface IntentLLMConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_id?: number
}

export interface FastLLMConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  // 旧格式兼容
  prompt_template_config?: Array<{
    category: number
    enabled?: boolean
    summary_max_tokens?: number
    summary_update?: string
    prompt_template_id?: number
    prompt_template_mode?: string
  }>
  // 新字段
  intent: IntentLLMConfig
  prompt_optimize: IntentLLMConfig
}

export interface CompressionSceneConfig {
  enabled?: boolean
  mode?: 'embedding' | 'llm'
  similarity_threshold?: number
  min_segments?: number
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_id?: number
  max_extracted_tokens?: number
}

export interface RetrievalConfig {
  retrieve_n?: number
  top_k?: number
  similarity_threshold?: number
  enable_rerank?: boolean
  rerank_model_id?: number | null
  rerank_top_n?: number
  rerank_threshold?: number
  enable_hybrid_search?: boolean
  enable_bm25?: boolean // 兼容旧字段
  hybrid_fallback_strategy?: 'dense_only' | 'reject'
  query_expansion_enabled?: boolean
  query_expansion_count?: number
  expansion_scene?: ExpansionSceneConfig
  rewrite_scene?: RewriteSceneConfig
  // 父子切块 Small-to-Big：命中子块后注入父块作为生成上下文
  enable_parent_context?: boolean
  inject_parent_content?: boolean
  parent_window_tokens?: number
  parent_max_tokens?: number
  grading_scene?: GradingSceneConfig
  crag_config?: CRAGConfig
  compression_scene?: CompressionSceneConfig
  adaptive_routing?: AdaptiveRoutingConfig
  web_search_fallback?: WebSearchFallbackConfig
  conflict_check?: ConflictCheckConfig
}

export interface MemoryConfig {
  // 新字段：解耦重写上下文参考 vs 答案注入
  rewrite_context_enabled?: boolean
  inject_enabled?: boolean
  // 注入过滤参数（仅在 inject_enabled=true 时生效）
  related_top_n?: number
  relevance_min_score?: number
  dedup_threshold?: number
  // 已废弃字段（向后兼容）
  /** @deprecated 请使用 rewrite_context_enabled / inject_enabled */
  enabled?: boolean
  scan_limit_turns?: number
  denoise_enabled?: boolean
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
  fast_llm_config: FastLLMConfig
  retrieval_config: RetrievalConfig
  memory_config: MemoryConfig
  rewrite_scene?: RewriteSceneConfig | null
  expansion_scene?: ExpansionSceneConfig | null

  // 兼容旧字段
  intent_llm_config?: IntentLLMConfig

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
  fast_llm_config?: FastLLMConfig
  retrieval_config?: RetrievalConfig
  memory_config?: MemoryConfig
  rewrite_scene?: RewriteSceneConfig | null
  expansion_scene?: ExpansionSceneConfig | null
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

export interface WebSearchConfigItem {
  id: number
  provider: string
  provider_display_name: string
  config_name: string
  api_key_env: string
  base_url?: string | null
  parameters: Record<string, unknown>
  is_enabled: boolean
  description?: string | null
  created_at?: string
  updated_at?: string
}

export async function fetchWebSearchConfigs(provider?: string): Promise<WebSearchConfigItem[]> {
  const params = provider ? { provider } : {}
  const res = await api.get<{ data: WebSearchConfigItem[] }>('/api/v1/web-search-configs', { params })
  return res?.data ?? []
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
