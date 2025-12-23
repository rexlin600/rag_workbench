/**
 * 文档加载 API 服务
 */
import api from './axios'

export interface LoadDocumentRequest {
  file: File
  loader_id: string
  chunk_strategy: string
  loader_params?: Record<string, any>
  chunk_strategy_params?: Record<string, any>
}

export interface LoadDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: {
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
    chunks: Array<{
      content: string
      metadata: Record<string, any>
      chunk_id: string
    }>
  }
  message?: string
}

/**
 * 开始加载文档
 */
export async function loadDocument(
  request: LoadDocumentRequest
): Promise<LoadDocumentResponse> {
  const formData = new FormData()
  formData.append('file', request.file)
  formData.append('loader_id', request.loader_id)
  formData.append('chunk_strategy', request.chunk_strategy)
  
  if (request.loader_params) {
    formData.append('loader_params', JSON.stringify(request.loader_params))
  }
  
  if (request.chunk_strategy_params) {
    formData.append(
      'chunk_strategy_params',
      JSON.stringify(request.chunk_strategy_params)
    )
  }

  const response = await api.post<LoadDocumentResponse>(
    '/api/v1/load-document/start',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    }
  )
  return response
}
