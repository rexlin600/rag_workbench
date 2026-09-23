import api from '../axios'

export interface ChunkedDocumentListItem {
  id: string
  doc_id: string
  doc_name: string
  doc_category?: string
  doc_size?: number
  chunk_code: string
  chunk_name: string
  timestamp: string
  total: number
  chunk_duration: number
  file_path: string
  result_file_size?: number
  status?: 'processing' | 'completed' | 'failed'
  job_id?: string | null
  error_message?: string | null
}

export interface ChunkInfo {
  chunk_code: string
  chunk_name: string
  chunk_params?: Record<string, unknown>
  chunk_duration: number
  total: number
}

export interface ChunkedDocumentMetadata {
  id: string
  doc_id: string
  doc_name: string
  doc_category?: string
  doc_size?: number
  timestamp: string
  chunk: ChunkInfo
}

export interface ChunkItem {
  chunk_id: string
  content: string
  word_count: number
  schema?: Record<string, unknown>
  chunk_level?: string
  parent_id?: string
}

export interface ChunkedDocumentDetail {
  metadata: ChunkedDocumentMetadata
  chunks: ChunkItem[]
}

export interface ChunkedDocumentListResponse {
  items: ChunkedDocumentListItem[]
  pagination: {
    page: number
    page_size: number
    total: number
    total_pages: number
  }
  message?: string
}

export interface ChunkedDocumentListApiResponse {
  success: boolean
  data?: ChunkedDocumentListResponse
  message?: string
}


export async function getChunkedDocuments(
  page: number,
  page_size: number
): Promise<ChunkedDocumentListApiResponse> {
  const response = await api.get<ChunkedDocumentListApiResponse>('/api/v1/chunk-document/records', {
    params: { page, page_size },
  })
  return response
}

export interface ChunkedDocumentDetailResponse {
  success: boolean
  data?: ChunkedDocumentDetail
  pagination?: {
    page: number
    page_size: number
    total: number
    total_pages: number
  }
  message?: string
}

export async function getChunkedDocumentDetail(
  doc_id: string,
  page: number = 1,
  page_size: number = 20
): Promise<ChunkedDocumentDetailResponse> {
  const response = await api.get<ChunkedDocumentDetailResponse>(
    `/api/v1/chunk-document/records/${doc_id}`,
    {
      params: {
        page,
        page_size,
      },
    }
  )
  return response
}

export async function deleteChunkedDocument(
  doc_id: string,
  cascade: boolean = false
): Promise<{ success: boolean; message?: string }> {
  const response = await api.delete<{ success: boolean; message?: string }>(`/api/v1/chunk-document/records/${doc_id}`, {
    params: { cascade },
  })
  return response
}

