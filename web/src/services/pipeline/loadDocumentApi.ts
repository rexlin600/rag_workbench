/**
 * 文档加载 API 服务
 */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'
import { createLogger } from '@/utils/logger'

const logger = createLogger('loadDocumentApi')

export interface LoadDocumentRequest {
  file: File
  loader_id: string
  loader_params?: Record<string, unknown>
}

export interface LoadDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: {
      file_id: string
      file_name: string
      file_type?: string
      file_size?: number
      loader_id: string
      loader_name: string
      loader_params?: Record<string, unknown>
      timestamp: string
      total_documents: number
      load_duration: number
    }
    documents?: Array<{
      content: string
      metadata?: Record<string, unknown>
    }>
  }
  message?: string
}

// ==================== 流式加载类型定义 ====================

export type StreamEventType = 'progress' | 'document_batch' | 'done' | 'error'

export interface StreamProgressEvent {
  type: 'progress'
  value: number
  message: string
}

export interface StreamDocumentBatchEvent {
  type: 'document_batch'
  documents: Array<{
    content: string
    metadata?: Record<string, unknown>
  }>
  batch_index: number
  batch_size: number
}

export interface StreamDoneEvent {
  type: 'done'
  metadata: {
    id: string
    doc_id: string
    doc_name: string
    doc_category?: string
    doc_size?: number
    timestamp: string
    source_type: string
    loading: {
      loading_code: string
      loading_name: string
      loading_params?: Record<string, unknown>
      loading_duration: number
      total: number
    }
    original_file_path?: string
  }
  total_documents: number
  file_path: string
  load_duration: number
}

export interface StreamErrorEvent {
  type: 'error'
  message: string
}

export type StreamEvent = StreamProgressEvent | StreamDocumentBatchEvent | StreamDoneEvent | StreamErrorEvent

/**
 * 开始加载文档（非流式）
 */
export async function loadDocument(
  request: LoadDocumentRequest
): Promise<LoadDocumentResponse> {
  const formData = new FormData()
  formData.append('file', request.file)
  formData.append('loader_id', request.loader_id)

  if (request.loader_params) {
    formData.append('loader_params', JSON.stringify(request.loader_params))
  }

  const response = await api.post<LoadDocumentResponse>(
    '/api/v1/load-document/start',
    formData
  )
  return response
}

/**
 * 流式加载文档（SSE）
 * @param request 加载请求
 * @param batchSize 每批返回的文档数量
 * @returns AsyncGenerator，每次 yield 一个 StreamEvent
 */
export async function* loadDocumentStream(
  request: LoadDocumentRequest,
  batchSize: number = 10,
  signal?: AbortSignal
): AsyncGenerator<StreamEvent, void, unknown> {
  const url = `${API_BASE_URL}/api/v1/load-document/stream`
  const token = localStorage.getItem('access_token')

  const formData = new FormData()
  formData.append('file', request.file)
  formData.append('loader_id', request.loader_id)
  formData.append('batch_size', batchSize.toString())

  if (request.loader_params) {
    formData.append('loader_params', JSON.stringify(request.loader_params))
  }

  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  const parser = createParser({
    onEvent: (event) => {
      try {
        pending.push(JSON.parse(event.data))
      } catch (e) {
        logger.error('Failed to parse SSE chunk:', e, event.data)
      }
    },
  })
  const pending: StreamEvent[] = []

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
    // Intentional cancellations (unmount / navigation) should not surface as errors
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '未知错误'
    }
  }
}
