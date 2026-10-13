/**
 * 加载文档 API 服务
 */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'
import type { PaginationResponse } from '@/types/common'
import { createLogger } from '@/utils/logger'

const logger = createLogger('loadedDocumentApi')

export interface LoadedDocumentListItem {
  id: string
  doc_id: string
  doc_name: string
  doc_category?: string
  doc_size?: number
  loading_code: string
  loading_name: string
  loading_params?: Record<string, unknown>
  timestamp: string
  loading_duration: number
  file_path: string
  result_file_size?: number
  status?: 'processing' | 'completed' | 'failed'
  job_id?: string | null
  error_message?: string | null
}

export interface ChunkMetadata {
  file_id?: string
  chunk_index?: number
  chunk_id?: string
  word_count?: number
  page_number?: number
  page_range?: unknown
  source?: string
  type?: string
  file_type?: string
  encoding?: string
  autodetect_encoding?: boolean
  source_document_index?: number
  [key: string]: unknown
}

export interface Chunk {
  content: string
  metadata: ChunkMetadata
}

export interface LoadingInfo {
  loading_code: string
  loading_name: string
  loading_params?: Record<string, unknown>
  loading_duration: number
}

export interface LoadedDocumentMetadata {
  id: string
  doc_id: string
  doc_name: string
  doc_category?: string
  doc_size?: number
  timestamp: string
  loading: LoadingInfo
}

export interface LoadedDocumentDetail {
  metadata: LoadedDocumentMetadata
  documents?: unknown[]
}

export interface LoadedDocumentListResponse {
  success: boolean
  message?: string
  data: {
    items: LoadedDocumentListItem[]
    pagination: PaginationResponse
  }
}

export interface LoadedDocumentDetailResponse {
  success: boolean
  message?: string
  data: LoadedDocumentDetail
  pagination?: {
    page: number
    page_size: number
    total: number
    total_pages: number
  }
}

export interface LoadedDocumentDeleteResponse {
  success: boolean
  message?: string
}

// ==================== 流式加载类型定义 ====================

export type DetailStreamEventType = 'progress' | 'metadata' | 'document_batch' | 'done' | 'error'

export interface DetailStreamProgressEvent {
  type: 'progress'
  value: number
  message: string
}

export interface DetailStreamMetadataEvent {
  type: 'metadata'
  data: LoadedDocumentMetadata
}

export interface DetailStreamDocumentBatchEvent {
  type: 'document_batch'
  documents: Array<{
    document_id: string
    content: string
    word_count: number
  }>
  batch_index: number
  batch_size: number
  total: number
}

export interface DetailStreamDoneEvent {
  type: 'done'
  total: number
}

export interface DetailStreamErrorEvent {
  type: 'error'
  message: string
}

export type DetailStreamEvent = DetailStreamProgressEvent | DetailStreamMetadataEvent | DetailStreamDocumentBatchEvent | DetailStreamDoneEvent | DetailStreamErrorEvent

/**
 * 分页查询加载文档列表
 */
export async function getLoadedDocuments(
  page: number = 1,
  pageSize: number = 20
): Promise<LoadedDocumentListResponse> {
  const response = await api.get<LoadedDocumentListResponse>(
    '/api/v1/load-document/records',
    {
      params: {
        page,
        page_size: pageSize,
      },
    }
  )
  return response
}

/**
 * 查看加载文档详情（非流式）
 */
export async function getLoadedDocumentDetail(
  fileId: string,
  page: number = 1,
  pageSize: number = 20
): Promise<LoadedDocumentDetailResponse> {
  const response = await api.get<LoadedDocumentDetailResponse>(
    `/api/v1/load-document/records/${fileId}`,
    {
      params: {
        page,
        page_size: pageSize,
      },
    }
  )
  return response
}

/**
 * 流式查看加载文档详情（SSE）
 * @param fileId 文件ID
 * @param batchSize 每批返回的文档数量
 * @returns AsyncGenerator，每次 yield 一个 DetailStreamEvent
 */
export async function* getLoadedDocumentDetailStream(
  fileId: string,
  batchSize: number = 10,
  signal?: AbortSignal
): AsyncGenerator<DetailStreamEvent, void, unknown> {
  const url = `${API_BASE_URL}/api/v1/load-document/records/${fileId}/stream?page_size=${batchSize}`
  const token = localStorage.getItem('access_token')

  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  const pending: DetailStreamEvent[] = []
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
    // 网络错误或其他错误
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '未知错误'
    }
  }
}

/**
 * 删除加载文档
 */
export async function deleteLoadedDocument(
  fileId: string,
  cascade: boolean = false
): Promise<LoadedDocumentDeleteResponse> {
  const response = await api.delete<LoadedDocumentDeleteResponse>(
    `/api/v1/load-document/records/${fileId}`,
    { params: { cascade } }
  )
  return response
}
