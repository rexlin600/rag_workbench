/**
 * 加载文档 API 服务
 */
import api from './axios'
import type { PaginationParams, PaginationResponse } from './chunkStrategyApi'

export interface LoadedDocumentListItem {
  file_id: string
  file_name: string
  loader_id: string
  loader_name: string
  chunk_strategy_code: string
  timestamp: string
  total_chunks: number
  load_duration: number
  file_path: string
}

export interface ChunkMetadata {
  file_id?: string
  chunk_index?: number
  chunk_id?: string
  word_count?: number
  page_number?: number
  page_range?: any
  source?: string
  type?: string
  file_type?: string
  encoding?: string
  autodetect_encoding?: boolean
  source_document_index?: number
  [key: string]: any
}

export interface Chunk {
  content: string
  metadata: ChunkMetadata
}

export interface LoadedDocumentMetadata {
  file_id: string
  file_name: string
  loader_id: string
  loader_name: string
  chunk_strategy_code: string
  chunk_strategy_params: Record<string, any>
  timestamp: string
  total_documents: number
  total_chunks: number
  load_duration: number
}

export interface LoadedDocumentDetail {
  metadata: LoadedDocumentMetadata
  chunks: Chunk[]
}

export interface LoadedDocumentListResponse {
  success: boolean
  data: {
    items: LoadedDocumentListItem[]
    pagination: PaginationResponse
  }
}

export interface LoadedDocumentDetailResponse {
  success: boolean
  data: LoadedDocumentDetail
}

export interface LoadedDocumentDeleteResponse {
  success: boolean
  message?: string
}

/**
 * 分页查询加载文档列表
 */
export async function getLoadedDocuments(
  page: number = 1,
  pageSize: number = 20
): Promise<LoadedDocumentListResponse> {
  const response = await api.get<LoadedDocumentListResponse>(
    '/api/v1/loaded-documents',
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
 * 查看加载文档详情
 */
export async function getLoadedDocumentDetail(
  fileId: string
): Promise<LoadedDocumentDetailResponse> {
  const response = await api.get<LoadedDocumentDetailResponse>(
    `/api/v1/loaded-documents/${fileId}`
  )
  return response
}

/**
 * 删除加载文档
 */
export async function deleteLoadedDocument(
  fileId: string
): Promise<LoadedDocumentDeleteResponse> {
  const response = await api.delete<LoadedDocumentDeleteResponse>(
    `/api/v1/loaded-documents/${fileId}`
  )
  return response
}

