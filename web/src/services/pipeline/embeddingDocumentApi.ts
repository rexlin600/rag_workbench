/**
 * 文档嵌入 API 服务
 */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'
import { createLogger } from '@/utils/logger'

const logger = createLogger('embeddingDocumentApi')

export interface EmbedDocumentRequest {
  source_type: 'loaded' | 'chunked'
  source_id: string
  provider: string
  model_name: string
  dimension?: number | null
  max_input_length?: number | null
}

export interface EmbeddingVectorItem {
  content: string
  metadata: Record<string, unknown>
  vector: number[]
  dimension: number
}

export interface EmbedDocumentMetadata {
  embed_file_id: string
  source_type: 'loaded' | 'chunked'
  file_id?: string
  chunk_file_id?: string
  file_name: string
  loader_id?: string
  loader_name?: string
  chunk_strategy_code?: string
  chunk_strategy_name?: string
  embedding_provider: string
  embedding_model_name: string
  embedding_model_display_name: string
  dimension: number
  max_input_length: number | null
  timestamp: string
  total_items: number
  embed_duration: number
}

export interface EmbedDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: EmbedDocumentMetadata
    embeddings: EmbeddingVectorItem[]
  }
  message?: string
}

export type EmbedStreamEvent =
  | { type: 'started'; total: number; provider?: string; model?: string; dimension?: number }
  | { type: 'preprocessing'; current: number; total: number }
  | {
      type: 'batch'
      batch_index: number
      batch_total?: number
      current: number
      total: number
      batch_size: number
      sub_range?: [number, number]
      latency_ms: number
    }
  | { type: 'progress'; current: number; total: number }
  | { type: 'done'; data: EmbedDocumentResponse['data'] }
  | { type: 'error'; message: string }

/**
 * 开始向量嵌入
 */
export async function embedDocument(
  request: EmbedDocumentRequest
): Promise<EmbedDocumentResponse> {
  const formData = new FormData()
  formData.append('source_type', request.source_type)
  formData.append('source_id', request.source_id)
  formData.append('provider', request.provider)
  formData.append('model_name', request.model_name)
  
  if (request.dimension !== null && request.dimension !== undefined) {
    formData.append('dimension', request.dimension.toString())
  }
  
  if (request.max_input_length !== null && request.max_input_length !== undefined) {
    formData.append('max_input_length', request.max_input_length.toString())
  }

  const response = await api.post<EmbedDocumentResponse>(
    '/api/v1/embed-document/start',
    formData
  )
  return response
}

/**
 * 流式向量嵌入（SSE 进度）
 */
export async function* embedDocumentStream(
  request: EmbedDocumentRequest,
  signal?: AbortSignal
): AsyncGenerator<EmbedStreamEvent, void, unknown> {
  const url = `${API_BASE_URL}/api/v1/embed-document/stream`
  const token = localStorage.getItem('access_token')

  const formData = new FormData()
  formData.append('source_type', request.source_type)
  formData.append('source_id', request.source_id)
  formData.append('provider', request.provider)
  formData.append('model_name', request.model_name)

  if (request.dimension !== null && request.dimension !== undefined) {
    formData.append('dimension', request.dimension.toString())
  }

  if (request.max_input_length !== null && request.max_input_length !== undefined) {
    formData.append('max_input_length', request.max_input_length.toString())
  }

  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  const pending: EmbedStreamEvent[] = []
  const parser = createParser({
    onEvent: (event) => {
      try {
        pending.push(JSON.parse(event.data))
      } catch (e) {
        logger.error('Failed to parse SSE chunk:', e, event.data)
      }
    },
  })

  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Accept': 'text/event-stream',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
      },
      body: formData,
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

    reader = response.body?.getReader()
    if (!reader) {
      throw new Error('Response body is not readable')
    }

    const decoder = new TextDecoder()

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
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '未知错误',
    }
  }
}
