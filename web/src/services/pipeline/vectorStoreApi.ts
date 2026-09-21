/**
 * 向量存储 API 服务
 */
import api from '../axios'
import { markJobFinished, submitPipelineJob, watchPipelineJob } from './pipelineJobApi'

export interface VectorStoreRequest {
  file_path: string
  provider: string
  vector_db_name: string
  collection_name: string
  dimension: number
  batch_size?: number
  field_map?: Record<string, string>
  schema_types?: Record<string, string>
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
  if (request.field_map && Object.keys(request.field_map).length > 0) {
    formData.append('field_map', JSON.stringify(request.field_map))
  }
  if (request.schema_types && Object.keys(request.schema_types).length > 0) {
    formData.append('schema_types', JSON.stringify(request.schema_types))
  }

  const response = await api.post<VectorStoreResponse>(
    '/api/v1/vector-store/start',
    formData
  )
  return response
}

export type VectorStoreStreamEvent =
  | {
      type: 'started'
      current: number
      total_count: number
    }
  | {
      type: 'batch'
      batch_index: number
      stored_count: number
      total_count: number
      batch_size?: number
      failed_in_batch?: number
      error?: string
      elapsed_ms?: number
      throughput_per_second?: number
      eta_seconds?: number
      retry_count?: number
      concurrency?: number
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
  const formData = new FormData()
  formData.append('file_path', request.file_path)
  formData.append('provider', request.provider)
  formData.append('vector_db_name', request.vector_db_name)
  formData.append('collection_name', request.collection_name)
  formData.append('dimension', request.dimension.toString())
  if (request.batch_size !== null && request.batch_size !== undefined) {
    formData.append('batch_size', request.batch_size.toString())
  }
  if (request.field_map && Object.keys(request.field_map).length > 0) {
    formData.append('field_map', JSON.stringify(request.field_map))
  }
  if (request.schema_types && Object.keys(request.schema_types).length > 0) {
    formData.append('schema_types', JSON.stringify(request.schema_types))
  }
  try {
    const job = await submitPipelineJob('store', formData)
    for await (const event of watchPipelineJob<VectorStoreStreamEvent>(job.id, signal)) {
      if ((event as { type?: string }).type === 'snapshot') continue
      if (event.type === 'done' || event.type === 'error') markJobFinished('store')
      yield event
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '提交写入任务失败',
    }
  }
}

