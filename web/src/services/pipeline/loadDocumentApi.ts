/**
 * 文档加载 API 服务
 */
import api from '../axios'
import { markJobFinished, submitLoadJob, watchPipelineJob } from './pipelineJobApi'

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
  const formData = new FormData()
  formData.append('file', request.file)
  formData.append('loader_id', request.loader_id)
  formData.append('batch_size', batchSize.toString())
  if (request.loader_params) {
    formData.append('loader_params', JSON.stringify(request.loader_params))
  }
  try {
    const job = await submitLoadJob(formData)
    for await (const event of watchPipelineJob<StreamEvent>(job.id, signal)) {
      if ((event as { type?: string }).type === 'snapshot') continue
      if (event.type === 'done' || event.type === 'error') markJobFinished('load')
      yield event
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '提交加载任务失败',
    }
  }
}
