import api from './axios'

export interface ChunkedDocumentListItem {
  chunk_file_id: string
  file_id: string
  file_name: string
  file_type?: string
  file_size?: number
  loader_id: string
  loader_name: string
  chunk_strategy_code: string
  chunk_strategy_name?: string
  timestamp: string
  total_documents: number
  total_chunks: number
  chunk_duration: number
  file_path: string
}

export interface ChunkedDocumentMetadata {
  chunk_file_id: string
  file_id: string
  file_name: string
  file_type?: string
  file_size?: number
  loader_id: string
  loader_name: string
  chunk_strategy_code: string
  chunk_strategy_name?: string
  chunk_strategy_params?: Record<string, any>
  timestamp: string
  total_documents: number
  total_chunks: number
  chunk_duration: number
}

export interface ChunkedDocumentDetail {
  metadata: ChunkedDocumentMetadata
  chunks: Array<{
    content: string
    metadata: Record<string, any>
    chunk_id?: string
  }>
}

export interface ChunkedDocumentListResponse {
  items: ChunkedDocumentListItem[]
  pagination: {
    page: number
    page_size: number
    total: number
    total_pages: number
  }
}

export interface ChunkedDocumentListApiResponse {
  success: boolean
  data?: ChunkedDocumentListResponse
  message?: string
}

export interface ChunkedDocumentDetailApiResponse {
  success: boolean
  data?: ChunkedDocumentDetail
  message?: string
}

export async function getChunkedDocuments(
  page: number,
  page_size: number
): Promise<ChunkedDocumentListApiResponse> {
  const response = await api.get<ChunkedDocumentListApiResponse>('/api/v1/chunked-documents', {
    params: { page, page_size },
  })
  return response
}

export async function getChunkedDocumentDetail(
  chunk_file_id: string,
  page: number = 1,
  page_size: number = 20
): Promise<ChunkedDocumentDetailApiResponse> {
  const response = await api.get<ChunkedDocumentDetailApiResponse>(
    `/api/v1/chunked-documents/${chunk_file_id}`,
    {
      params: {
        page,
        page_size,
      },
    }
  )
  return response
}

export async function deleteChunkedDocument(chunk_file_id: string): Promise<{ success: boolean; message?: string }> {
  const response = await api.delete<{ success: boolean; message?: string }>(`/api/v1/chunked-documents/${chunk_file_id}`)
  return response
}

