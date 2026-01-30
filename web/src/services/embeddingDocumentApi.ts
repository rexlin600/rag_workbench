/**
 * 文档嵌入 API 服务
 */
import api from './axios'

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
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    }
  )
  return response
}
