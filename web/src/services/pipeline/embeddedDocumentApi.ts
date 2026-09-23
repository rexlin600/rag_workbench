/**
 * 嵌入文档 API 服务
 */
import api from '../axios'

export interface EmbeddedDocumentListItem {
  id: string
  doc_id: string
  doc_name: string
  doc_category?: string
  doc_size?: number
  provider_code: string
  provider_name: string
  embedding_model: string
  embedding_model_name: string
  embedding_params?: Record<string, unknown>
  timestamp: string
  total: number
  embedding_duration: number
  file_path: string
  result_file_size?: number
  status?: 'processing' | 'completed' | 'failed'
  job_id?: string | null
  error_message?: string | null
  // 前端使用的别名字段（用于兼容）
  embed_file_id?: string
  file_name?: string
  source_type?: string
  embedding_provider?: string
  embedding_model_display_name?: string
  dimension?: number
  total_items?: number
  embed_duration?: number
}

export interface EmbeddingInfo {
  provider_code: string
  provider_name: string
  embedding_model: string
  embedding_model_name: string
  embedding_params?: Record<string, unknown>
  embedding_duration: number
  total: number
}

export interface EmbeddedDocumentMetadata {
  id: string
  doc_id: string
  doc_name: string
  doc_category?: string
  doc_size?: number
  timestamp: string
  embedding: EmbeddingInfo
  // 前端使用的别名字段（用于兼容）
  embed_file_id?: string
  file_name?: string
  total_items?: number
}

export interface EmbeddingItem {
  embedding_id: string
  content: string
  word_count: number
  dimension?: number
  schema?: Record<string, unknown>
  vector?: number[]
  metadata?: {
    embedding_id?: string
    word_count?: number
    dimension?: number
    schema?: Record<string, unknown>
    [key: string]: any
  }
  record?: Record<string, unknown>
}

export interface EmbeddedDocumentDetail {
  metadata: EmbeddedDocumentMetadata
  embeddings: EmbeddingItem[]
}

export interface EmbeddedDocumentListResponse {
  items: EmbeddedDocumentListItem[]
  pagination: {
    page: number
    page_size: number
    total: number
    total_pages: number
  }
  message?: string
}

export interface EmbeddedDocumentListApiResponse {
  success: boolean
  data?: EmbeddedDocumentListResponse
  message?: string
}

export interface EmbeddedDocumentDetailApiResponse {
  success: boolean
  data?: EmbeddedDocumentDetail
  pagination?: {
    page: number
    page_size: number
    total: number
    total_pages: number
  }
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
    '/api/v1/embed-document/records',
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
    `/api/v1/embed-document/records/${embed_file_id}`,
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
    `/api/v1/embed-document/records/${embed_file_id}`
  )
  return response
}

