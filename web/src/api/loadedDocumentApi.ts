/**
 * 加载文档 API 服务
 */
import api from './axios'
import type { PaginationResponse } from '@/types/common'

export interface LoadedDocumentListItem {
  id: string
  doc_id: string
  doc_name: string
  doc_category?: string
  doc_size?: number
  loading_code: string
  loading_name: string
  timestamp: string
  loading_duration: number
  file_path: string
  result_file_size?: number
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
  data: {
    items: LoadedDocumentListItem[]
    pagination: PaginationResponse
  }
}

export interface LoadedDocumentDetailResponse {
  success: boolean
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
  fileId: string,
  page: number = 1,
  pageSize: number = 20
): Promise<LoadedDocumentDetailResponse> {
  const response = await api.get<LoadedDocumentDetailResponse>(
    `/api/v1/loaded-documents/${fileId}`,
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

