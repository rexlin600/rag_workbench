/**
 * 文档切块 API 服务
 */
import api from '../axios'

export interface ChunkDocumentRequest {
  file_id: string
  chunk_strategy: string
  chunk_strategy_params?: Record<string, unknown>
}

export interface ChunkDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: {
      id: string
      doc_id: string
      doc_name: string
      doc_category?: string
      doc_size?: number
      timestamp: string
      chunk: {
        chunk_code: string
        chunk_name: string
        chunk_params: Record<string, unknown>
        chunk_duration: number
        total: number
      }
    }
    chunks: Array<{
      chunk_id: string
      content: string
      word_count: number
      schema: Record<string, unknown>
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

