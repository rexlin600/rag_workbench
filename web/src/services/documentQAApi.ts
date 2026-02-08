/**
 * 文档知识问答 (Document QA) API 服务
 */
import api from './axios'

// ==================== 类型定义 ====================

export interface DocumentQARequest {
  // 知识库配置
  provider: string
  vector_db_name: string
  collection_name: string

  // 问题
  question: string
  session_id?: number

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
  prompt_template_mode: 'system' | 'custom'
  prompt_template_id?: number
  custom_system_prompt?: string
  custom_user_prompt_template?: string

  // LLM 配置
  llm_provider: string
  llm_model: string
  llm_parameters: Record<string, any>
}

export interface DocumentQAStats {
  search_time: number
  reasoning_time?: number
  generation_time: number
  total_time: number
  search_tokens?: number
  reasoning_tokens?: number
  input_tokens: number
  output_tokens: number
  total_tokens: number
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

export type StreamChunkType = 'search_result' | 'reasoning_chunk' | 'answer_chunk' | 'done' | 'error'

export interface StreamChunk {
  type: StreamChunkType
  content?: string
  data?: any
  stats?: DocumentQAStats
  error?: string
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

/**
 * 知识问答流式输出
 * 返回 AsyncGenerator，每次 yield 一个 StreamChunk
 */
export async function* documentQAStream(
  request: DocumentQARequest
): AsyncGenerator<StreamChunk, void> {
  const baseUrl = import.meta.env.VITE_API_URL || 'http://localhost:8080'
  const url = `${baseUrl}/api/v1/document-qa/stream`
  const token = localStorage.getItem('access_token')

  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Accept': 'text/event-stream',
      'Content-Type': 'application/json',
      ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(`HTTP ${response.status}: ${errorText}`)
  }

  const reader = response.body?.getReader()
  if (!reader) {
    throw new Error('Response body is not readable')
  }

  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })

    // 按 SSE 格式分割数据 (data: {...}\n\n)
    const lines = buffer.split('\n\n')
    buffer = lines.pop() || ''  // 保留未完成的行

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        const jsonStr = line.slice(6)  // 移除 "data: " 前缀
        try {
          const chunk: StreamChunk = JSON.parse(jsonStr)
          yield chunk
        } catch (e) {
          console.error('Failed to parse SSE chunk:', e, jsonStr)
        }
      }
    }
  }
}
