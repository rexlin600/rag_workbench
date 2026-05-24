/**
 * 向量存储 API 服务
 */
import api from '../axios'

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
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    }
  )
  return response
}
