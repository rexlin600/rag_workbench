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


export interface AnswerLLMConfig {
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_mode?: string
  prompt_template_id?: number
}

// 场景 LLM 配置（摘要生成、查询重写等）
export interface SceneLLMConfig {
  enabled: boolean
  llm_config_id?: number
  llm_parameters?: Record<string, any>
  prompt_template_id?: number
  prompt_template_mode?: string
}

export interface RewriteSceneConfig extends SceneLLMConfig {
  max_query_chars?: number
}

export interface AdaptiveRoutingConfig {
  enabled: boolean
  direct_generation_prompt_template_id?: number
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
  // 评测任务 RAGAS 评分裁判（问答编排 → 工具配置 → 评测 LLM）
  eval?: IntentLLMConfig
  // 图谱构建窗口抽取场景（问答编排 → 工具配置 → 抽取 LLM）
  graph_extract?: IntentLLMConfig
}

export type RetrievalMode = 'vector' | 'hybrid' | 'local' | 'global' | 'graph' | 'mix'

export interface RetrievalModeOption {
  value: RetrievalMode
  label: string
  enabled: boolean
  milestone: string | null
  paths: string[]
}

export interface RetrievalConfig {
  retrieval_mode?: RetrievalMode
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
  graph_store?: 'neo4j'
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

export interface KnowledgeBaseBinding {
  provider: string
  vector_db_name: string
  collection_name: string
  embedding_config_id: number
  dimension: number
  // 同租户多集合问答：附加集合（须与主集合同向量库同维度）
  collection_names?: string[]
}

// 检索预设：场景化一键配置（retrieval_config 补丁，选中后合并进表单保存）
export interface QAConfigPreset {
  key: string
  label: string
  description: string
  retrieval_config: Partial<RetrievalConfig>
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
  rewrite_scene?: RewriteSceneConfig | null
  knowledge_base?: KnowledgeBaseBinding | null

  // 后端配置一致性检查产生的告警（如父子切块标志不一致）
  warnings?: string[]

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
  rewrite_scene?: RewriteSceneConfig | null
  knowledge_base?: KnowledgeBaseBinding | null

  is_active?: boolean
  /** 后端一致性软校验提示（如父块注入与集合父子切块声明不一致） */
  warnings?: string[]
}

// 问答请求扩展字段（前端调用时附加）
export interface QAChatOverride {
  answer_llm_config_id?: number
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

// 检索模式可用性（后端注册表派生：模式一次定义、全量可见、分期可用）
export async function getRetrievalModes(): Promise<RetrievalModeOption[]> {
  const response = await api.get<{ modes: RetrievalModeOption[] }>(
    '/api/v1/rag-graph/retrieval-modes'
  )
  return response?.modes ?? []
}

// 检索预设列表（场景化一键配置；接口不可用时前端保留内置兜底）
export async function getQAPresets(): Promise<QAConfigPreset[]> {
  const response = await api.get<{ success: boolean; data: QAConfigPreset[] }>(
    '/api/v1/qa-config/defaults/presets'
  )
  return response?.data ?? []
}
