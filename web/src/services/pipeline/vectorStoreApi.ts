/**
 * 向量存储 API 服务
 */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'
import { createLogger } from '@/utils/logger'

const logger = createLogger('vectorStoreApi')

export interface VectorStoreRequest {
  file_path: string
  provider: string
  vector_db_name: string
  collection_name: string
  dimension: number
  batch_size?: number
}

export interface VectorStoreResponse {
  success: boolean
  data?: {
    store_id: string
    source_id: string
    collection_name: string
    provider: string
    vector_db_name: string
    dimension: number
    total_vectors: number
    stored_count: number
    failed_count: number
    duration: number
    success_rate: number
    batch_size: number
    batch_count: number
    log_file: string
  }
  message?: string
}

/**
 * 开始向量存储
 */
export async function startVectorStore(
  request: VectorStoreRequest
): Promise<VectorStoreResponse> {
  const formData = new FormData()
  formData.append('file_path', request.file_path)
  formData.append('provider', request.provider)
  formData.append('vector_db_name', request.vector_db_name)
  formData.append('collection_name', request.collection_name)
  formData.append('dimension', request.dimension.toString())

  if (request.batch_size !== null && request.batch_size !== undefined) {
    formData.append('batch_size', request.batch_size.toString())
  }

  const response = await api.post<VectorStoreResponse>(
    '/api/v1/vector-store/start',
    formData
  )
  return response
}

export type VectorStoreStreamEvent =
  | {
      type: 'batch'
      batch_index: number
      stored_count: number
      total_count: number
      batch_size: number
    }
  | {
      type: 'done'
      stored_count: number
      total_count: number
      failed_count: number
      duration: number
    }
  | { type: 'error'; message: string }

/**
 * 流式向量存储（SSE 进度）
 */
export async function* startVectorStoreStream(
  request: VectorStoreRequest,
  signal?: AbortSignal
): AsyncGenerator<VectorStoreStreamEvent, void, unknown> {
  const url = `${API_BASE_URL}/api/v1/vector-store/stream`
  const token = localStorage.getItem('access_token')

  const formData = new FormData()
  formData.append('file_path', request.file_path)
  formData.append('provider', request.provider)
  formData.append('vector_db_name', request.vector_db_name)
  formData.append('collection_name', request.collection_name)
  formData.append('dimension', request.dimension.toString())
  if (request.batch_size !== null && request.batch_size !== undefined) {
    formData.append('batch_size', request.batch_size.toString())
  }

  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  const pending: VectorStoreStreamEvent[] = []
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
        Accept: 'text/event-stream',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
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
