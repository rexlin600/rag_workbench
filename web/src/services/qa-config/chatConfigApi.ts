/**
 * Chat 配置 API 服务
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
  llm_is_enabled?: boolean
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

export interface AdaptiveRoutingConfig {
  enabled: boolean
}

export interface WebSearchFallbackConfig {
  enabled: boolean
  web_search_config_id?: number | null
  max_results?: number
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
  enable_graph_retrieve?: boolean
  graph_max_hops?: number
  graph_result_limit?: number
  graph_edge_type_allowlist?: string[]
  graph_id?: string
  graph_store?: 'memory' | 'neo4j'
  // 稀疏配额：确定性选择 N 个信息锚点逐词宽召回，有效命中保底进入重排候选池
  sparse_quota_terms?: number
  sparse_quota_top_k?: number
  rewrite_scene?: RewriteSceneConfig
  // 父子切块 Small-to-Big：命中子块后注入父块作为生成上下文
  enable_parent_context?: boolean
  inject_parent_content?: boolean
  parent_inject_mode?: 'window' | 'full'
  parent_window_tokens?: number
  parent_max_tokens?: number
  adaptive_routing?: AdaptiveRoutingConfig
  web_search_fallback?: WebSearchFallbackConfig
}

export interface LongTermMemoryConfig {
  enabled?: boolean
  llm_config_id?: number
  embedding_config_id?: number
  vector_db_provider?: string
  vector_db_name?: string
  retrieval_top_k?: number
  retrieval_threshold?: number
  collection_isolation?: boolean
  profile_enabled?: boolean
  profile_max_items?: number
  profile_max_chars?: number
  flush_every_n_turns?: number
}

export interface MemoryConfig {
  stm_enabled?: boolean
  stm_tail_turns?: number
  memory_token_budget?: number
  rewrite_context_enabled?: boolean
  inject_enabled?: boolean
  related_top_n?: number
  relevance_min_score?: number
  dedup_threshold?: number
  /** @deprecated 请使用 rewrite_context_enabled / stm_enabled */
  enabled?: boolean
  scan_limit_turns?: number
  denoise_enabled?: boolean
  coreference_detection_enabled?: boolean
  rewrite_context_min_score?: number
  summary_scene?: SummarySceneConfig
  long_term?: LongTermMemoryConfig
}

export interface KnowledgeBaseBinding {
  provider: string
  vector_db_name: string
  collection_name: string
  embedding_config_id: number
  dimension: number
}

// Chat 配置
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
  knowledge_base?: KnowledgeBaseBinding | null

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
  knowledge_base?: KnowledgeBaseBinding | null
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
 * 获取 Chat 配置
 */
export async function getQAConfigDefaults(): Promise<QAConfigDefaultsResponse> {
  const response = await api.get<QAConfigDefaultsResponse>(
    '/api/v1/qa-config/defaults'
  )
  return response
}

/**
 * 更新 Chat 配置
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
