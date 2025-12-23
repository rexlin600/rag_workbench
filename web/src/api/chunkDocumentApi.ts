/**
 * 文档切块 API 服务
 */
import api from './axios'

export interface ChunkDocumentRequest {
  file_id: string
  chunk_strategy: string
  chunk_strategy_params?: Record<string, any>
}

export interface ChunkDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: {
      chunk_file_id: string
      file_id: string
      file_name: string
      file_type?: string
      file_size?: number
      loader_id: string
      loader_name: string
      chunk_strategy_code: string
      chunk_strategy_name: string
      chunk_strategy_params: Record<string, any>
      timestamp: string
      total_documents: number
      total_chunks: number
      chunk_duration: number
    }
    chunks: Array<{
      content: string
      metadata: Record<string, any>
      chunk_id: string
    }>
  }
  message?: string
}

/**
 * 开始切块文档
 */
export async function chunkDocument(
  request: ChunkDocumentRequest
): Promise<ChunkDocumentResponse> {
  const formData = new FormData()
  formData.append('file_id', request.file_id)
  formData.append('chunk_strategy', request.chunk_strategy)
  
  if (request.chunk_strategy_params) {
    formData.append('chunk_strategy_params', JSON.stringify(request.chunk_strategy_params))
  }

  const response = await api.post<ChunkDocumentResponse>(
    '/api/v1/chunk-document/start',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    }
  )
  return response
}

