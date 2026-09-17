/**
 * 文档知识问答 (Document QA) API 服务
 */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'
import { createLogger } from '@/utils/logger'

const logger = createLogger('documentQAApi')

// ==================== 类型定义 ====================

export interface DocumentQARequest {
  // 知识库配置
  provider: string
  vector_db_name: string
  collection_name: string

  // 问题
  question: string
  session_id?: number
  scenario?: 'qa'

  // 检索配置
  embedding_provider: string
  embedding_model: string
  dimension?: number
  top_k: number
  threshold?: number

  // 向量检索参数
  filter_expression?: string
  metric_type?: string
  search_params?: Record<string, any>
  output_fields?: string[]
  partition_names?: string[]
  consistency_level?: string
  timeout?: number
  offset?: number

  // Rerank 配置
  rerank_provider?: string
  rerank_model?: string
  recall_top_k?: number
  rerank_top_n?: number
  rerank_threshold?: number

  // 提示词配置
  prompt_template_mode: 'system'
  prompt_template_id?: number

  // LLM 配置
  answer_llm_config_id?: number
  thinking_enabled?: boolean
  llm_provider?: string
  llm_model?: string
  llm_parameters?: Record<string, any>
}

export interface DocumentQAStats {
  search_time: number
  rerank_time?: number
  reasoning_time?: number
  generation_time: number
  total_time: number
  search_tokens?: number
  rerank_tokens?: number
  reasoning_tokens?: number
  input_tokens: number
  output_tokens: number
  total_tokens: number
  // 查询重写 debug 字段
  original_query?: string
  retrieval_query?: string
  rewrite_applied?: boolean
  // 记忆注入 debug 字段
  memory_relevance_mode?: string
  memory_related_injected?: number
  memory_used?: boolean
  memory_reason?: string
  memory_summary_preview?: string
  memory_recent_turns_preview?: Array<{
    q_id?: number
    a_id?: number
    q_preview?: string
    a_preview?: string
    rel_score?: number | null
  }>
  // 意图路由
  early_reason?: string
}

export interface PromptUsed {
  system_prompt: string
  user_prompt: string
}

export interface DocumentQAResponseData {
  search_results: any // VectorSearchResponseData | RerankSearchResponseData
  answer: string
  reasoning_content?: string
  prompt_used: PromptUsed
  stats: DocumentQAStats
}

export interface DocumentQAResponse {
  success: boolean
  message?: string
  data?: DocumentQAResponseData
}

// ==================== 流式输出类型 ====================

export type StreamChunkType =
  | 'search_result'
  | 'reasoning_chunk'
  | 'answer_chunk'
  | 'done'
  | 'error'
  | 'heartbeat'
  | 'node_progress'  // 新增：节点执行进度
  | 'cancelled'

export interface StreamChunk {
  type: StreamChunkType | string  // 允许未知类型，保持向后兼容
  content?: string
  data?: any
  stats?: DocumentQAStats
  error?: string
  task_id?: string | null
  turn_id?: string | null
}

// ==================== API 函数 ====================

/**
 * 知识问答（非流式）
 */
export async function documentQASearch(
  request: DocumentQARequest
): Promise<DocumentQAResponse> {
  const response = await api.post<DocumentQAResponse>(
    '/api/v1/document-qa/search',
    request
  )
  return response
}

// ==================== 任务式异步接口 ====================

export interface QASubmitResponse {
  task_id: string
  status: 'generating' | 'queued'
  turn_id?: string | null
  user_message_id?: number | null
  user_client_id?: string | null
  question?: string | null
}

export interface QASessionStatusResponse {
  active_task_id: string | null
  active_task_status: string | null
  active_turn_id?: string | null
  active_user_message_id?: number | null
  active_user_client_id?: string | null
  active_question?: string | null
  has_queued: boolean
  queued_task_id?: string | null
  queued_turn_id?: string | null
  queued_user_message_id?: number | null
  queued_user_client_id?: string | null
  queued_question?: string | null
}

export interface QAActiveTaskItem {
  session_id: number
  task_id: string
  status: 'generating' | 'queued' | string
  turn_id?: string | null
  user_message_id?: number | null
  user_client_id?: string | null
  question?: string | null
}

export interface QAActiveTasksResponse {
  items: QAActiveTaskItem[]
}

/**
 * 异步提交问答任务
 * 后台继续生成，即使页面刷新也不中断
 */
export async function submitQATask(
  request: DocumentQARequest,
  userClientId: string,
  persistUser = true
): Promise<QASubmitResponse> {
  const payload: Record<string, unknown> = {
    ...request,
    user_client_id: userClientId,
    persist_user: persistUser,
  }
  Object.keys(payload).forEach((key) => {
    if (payload[key] === undefined) delete payload[key]
  })
  return await api.post<QASubmitResponse>('/api/v1/document-qa/submit', payload)
}

/**
 * 订阅指定任务的 SSE 流（支持从 fromIndex 断点续传）
 * fromIndex = 0 可重放全部 chunks，适合页面刷新后重连
 */
export async function* subscribeTaskStream(
  taskId: string,
  fromIndex: number = 0,
  signal?: AbortSignal
): AsyncGenerator<StreamChunk, void> {
  const url = `${API_BASE_URL}/api/v1/document-qa/tasks/${taskId}/stream?from=${fromIndex}`
  const token = localStorage.getItem('access_token')

  const response = await fetch(url, {
    method: 'GET',
    headers: {
      'Accept': 'text/event-stream',
      ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
    },
    signal,
  })

  if (!response.ok) {
    if (response.status === 401) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('user_info')
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    }
    const errorText = await response.text()
    throw new Error(`HTTP ${response.status}: ${errorText}`)
  }

  const reader = response.body?.getReader()
  if (!reader) throw new Error('Response body is not readable')

  const decoder = new TextDecoder()
  const pending: StreamChunk[] = []
  const parser = createParser({
    onEvent: (event) => {
      try {
        const chunk = JSON.parse(event.data) as StreamChunk
        if (chunk.type !== 'heartbeat') pending.push(chunk)
      } catch (e) {
        logger.error('Failed to parse SSE chunk:', e, event.data)
      }
    },
  })

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) {
        const tail = decoder.decode(undefined, { stream: false })
        if (tail) parser.feed(tail)
        yield* pending.splice(0)
        break
      }
      parser.feed(decoder.decode(value, { stream: true }))
      yield* pending.splice(0)
    }
  } finally {
    parser.reset()
    try { reader.releaseLock() } catch { /* already released */ }
  }
}

/**
 * 查询会话当前任务状态（用于页面刷新后判断是否需要重连）
 */
export async function getSessionQAStatus(sessionId: number): Promise<QASessionStatusResponse> {
  return await api.get<QASessionStatusResponse>(
    `/api/v1/document-qa/sessions/${sessionId}/status`
  )
}

export async function listActiveQATasks(): Promise<QAActiveTasksResponse> {
  return await api.get<QAActiveTasksResponse>('/api/v1/document-qa/active-tasks')
}

export async function cancelQATask(taskId: string): Promise<{ task_id: string; status: string }> {
  return await api.post<{ task_id: string; status: string }>(
    `/api/v1/document-qa/tasks/${taskId}/cancel`
  )
}

/**
 * 知识问答流式输出
 * 返回 AsyncGenerator，每次 yield 一个 StreamChunk
 */
export async function* documentQAStream(
  request: DocumentQARequest,
  signal?: AbortSignal
): AsyncGenerator<StreamChunk, void> {
  const url = `${API_BASE_URL}/api/v1/document-qa/stream`
  const token = localStorage.getItem('access_token')

  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Accept': 'text/event-stream',
      'Content-Type': 'application/json',
      ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(request),
    signal,
  })

  if (!response.ok) {
    if (response.status === 401) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('user_info')
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    }
    const errorText = await response.text()
    throw new Error(`HTTP ${response.status}: ${errorText}`)
  }

  const reader = response.body?.getReader()
  if (!reader) {
    throw new Error('Response body is not readable')
  }

  const decoder = new TextDecoder()
  const pending: StreamChunk[] = []
  const parser = createParser({
    onEvent: (event) => {
      try {
        const chunk = JSON.parse(event.data)
        if (chunk.type !== 'heartbeat') pending.push(chunk)
      } catch (e) {
        logger.error('Failed to parse SSE chunk:', e, event.data)
      }
    },
  })

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) {
        const tail = decoder.decode(undefined, { stream: false })
        if (tail) parser.feed(tail)
        yield* pending.splice(0)
        break
      }
      parser.feed(decoder.decode(value, { stream: true }))
      yield* pending.splice(0)
    }
  } finally {
    parser.reset()
    try { reader.releaseLock() } catch { /* already released */ }
  }
}
