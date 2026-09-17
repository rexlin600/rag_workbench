/**
 * 文档嵌入 API 服务
 */
import api from '../axios'
import { markJobFinished, submitPipelineJob, watchPipelineJob } from './pipelineJobApi'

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
      batch_latency_ms?: number
      elapsed_ms?: number
      throughput_per_second?: number
      eta_seconds?: number
      retry_count?: number
      concurrency?: number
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
  try {
    const job = await submitPipelineJob('embed', formData)
    for await (const event of watchPipelineJob<EmbedStreamEvent>(job.id, signal)) {
      if ((event as { type?: string }).type === 'snapshot') continue
      if (event.type === 'done' || event.type === 'error') markJobFinished('embed')
      yield event
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '提交嵌入任务失败',
    }
  }
}
