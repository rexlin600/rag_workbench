/**
 * 嵌入文档 API 服务（资源管理）
 */
import api from './axios'

export interface EmbeddedDocumentListItem {
  embed_file_id: string
  source_type: 'loaded' | 'chunked'
  file_id?: string
  chunk_file_id?: string
  file_name: string
  file_type?: string
  file_size?: number
  loader_id?: string
  loader_name?: string
  chunk_strategy_code?: string
  chunk_strategy_name?: string
  embedding_provider: string
  embedding_model_name: string
  embedding_model_display_name: string
  dimension?: number
  max_input_length?: number | null
  timestamp: string
  total_items: number
  embed_duration: number
  file_path: string
}

export interface EmbeddedDocumentMetadata {
  embed_file_id: string
  source_type: 'loaded' | 'chunked'
  file_id?: string
  chunk_file_id?: string
  file_name: string
  file_type?: string
  file_size?: number
  loader_id?: string
  loader_name?: string
  chunk_strategy_code?: string
  chunk_strategy_name?: string
  embedding_provider: string
  embedding_model_name: string
  embedding_model_display_name: string
  dimension: number
  max_input_length?: number | null
  timestamp: string
  total_items: number
  embed_duration: number
}

export interface EmbeddedDocumentDetail {
  metadata: EmbeddedDocumentMetadata
  embeddings: Array<{
    content: string
    metadata: Record<string, any>
    embedding: number[]
    dimension: number
  }>
}

export interface EmbeddedDocumentListResponse {
  items: EmbeddedDocumentListItem[]
  pagination: {
    page: number
    page_size: number
    total: number
    total_pages: number
  }
}

export interface EmbeddedDocumentListApiResponse {
  success: boolean
  data?: EmbeddedDocumentListResponse
  message?: string
}

export interface EmbeddedDocumentDetailApiResponse {
  success: boolean
  data?: EmbeddedDocumentDetail
  message?: string
}

/**
 * 分页查询嵌入文档列表
 */
export async function getEmbeddedDocuments(
  page: number = 1,
  page_size: number = 20
): Promise<EmbeddedDocumentListApiResponse> {
  const response = await api.get<EmbeddedDocumentListApiResponse>(
    '/api/v1/embedded-documents',
    {
      params: {
        page,
        page_size,
      },
    }
  )
  return response
}

/**
 * 查看嵌入文档详情
 */
export async function getEmbeddedDocumentDetail(
  embed_file_id: string,
  page: number = 1,
  page_size: number = 20
): Promise<EmbeddedDocumentDetailApiResponse> {
  const response = await api.get<EmbeddedDocumentDetailApiResponse>(
    `/api/v1/embedded-documents/${embed_file_id}`,
    {
      params: {
        page,
        page_size,
      },
    }
  )
  return response
}

/**
 * 删除嵌入文档
 */
export async function deleteEmbeddedDocument(
  embed_file_id: string
): Promise<{ success: boolean; message?: string }> {
  const response = await api.delete<{ success: boolean; message?: string }>(
    `/api/v1/embedded-documents/${embed_file_id}`
  )
  return response
}

