/**
 * 文档切块 API 服务
 */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'
import { createLogger } from '@/utils/logger'

const logger = createLogger('chunkDocumentApi')

export interface ChunkDocumentRequest {
  file_id: string
  chunk_strategy: string
  chunk_strategy_params?: Record<string, unknown>
}

export interface ChunkDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: {
      id: string
      doc_id: string
      doc_name: string
      doc_category?: string
      doc_size?: number
      timestamp: string
      chunk: {
        chunk_code: string
        chunk_name: string
        chunk_params: Record<string, unknown>
        chunk_duration: number
        total: number
        parent_total?: number
        child_total?: number
        preview_total?: number
        is_truncated?: boolean
      }
    }
    chunks: Array<{
      chunk_id: string
      content: string
      word_count: number
      schema?: Record<string, unknown>
      chunk_level?: string
      parent_id?: string
    }>
  }
  message?: string
}

// ==================== 流式切块类型定义 ====================

export type ChunkStreamEventType = 'progress' | 'done' | 'error'

export interface ChunkStreamProgressEvent {
  type: 'progress'
  value: number
  message: string
}

export interface ChunkStreamDoneEvent {
  type: 'done'
  metadata: NonNullable<ChunkDocumentResponse['data']>['metadata']
  chunks: Array<{
    chunk_id: string
    content: string
    word_count: number
    schema: Record<string, unknown>
    chunk_level?: string
    parent_id?: string
  }>
  total: number
}

export interface ChunkStreamErrorEvent {
  type: 'error'
  message: string
}

export type ChunkStreamEvent = ChunkStreamProgressEvent | ChunkStreamDoneEvent | ChunkStreamErrorEvent

// ==================== API 函数 ====================

// ==================== 正则验证 ====================

export interface ValidateSeparatorResponse {
  success: boolean
  error?: string
  data?: {
    match_count: number
    segment_count: number
    total_chars: number
    preview: Array<{
      index: number
      char_count: number
      content_preview: string
    }>
  }
}

/**
 * 验证父层分隔符正则，预览切分结果
 */
export async function validateSeparator(
  fileId: string,
  parentSeparator: string,
  isSeparatorRegex: boolean = true,
  maxPreview: number = 5
): Promise<ValidateSeparatorResponse> {
  const formData = new FormData()
  formData.append('file_id', fileId)
  formData.append('parent_separator', parentSeparator)
  formData.append('is_separator_regex', String(isSeparatorRegex))
  formData.append('max_preview', String(maxPreview))

  const response = await api.post<ValidateSeparatorResponse>(
    '/api/v1/chunk-document/validate-separator',
    formData
  )
  return response
}

/**
 * 开始切块文档
 */
export async function chunkDocument(
  request: ChunkDocumentRequest
): Promise<ChunkDocumentResponse> {
  const formData = new FormData()
  formData.append('file_id', request.file_id)
  formData.append('chunk_strategy', request.chunk_strategy)
  
  if (request.chunk_strategy_params) {
    formData.append('chunk_strategy_params', JSON.stringify(request.chunk_strategy_params))
  }

  const response = await api.post<ChunkDocumentResponse>(
    '/api/v1/chunk-document/start',
    formData
  )
  return response
}

/**
 * 流式切块文档（SSE）
 * @param request 切块请求
 * @param signal AbortSignal，组件卸载时用于中止请求
 * @returns AsyncGenerator，每次 yield 一个 ChunkStreamEvent
 */
export async function* chunkDocumentStream(
  request: ChunkDocumentRequest,
  signal?: AbortSignal
): AsyncGenerator<ChunkStreamEvent, void, unknown> {
  const url = `${API_BASE_URL}/api/v1/chunk-document/stream`
  const token = localStorage.getItem('access_token')

  const formData = new FormData()
  formData.append('file_id', request.file_id)
  formData.append('chunk_strategy', request.chunk_strategy)

  if (request.chunk_strategy_params) {
    formData.append('chunk_strategy_params', JSON.stringify(request.chunk_strategy_params))
  }

  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  const pending: ChunkStreamEvent[] = []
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
    // 主动取消（组件卸载/页面跳转）不上报错误
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '未知错误'
    }
  }
}

