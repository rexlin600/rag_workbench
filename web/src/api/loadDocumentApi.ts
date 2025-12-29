/**
 * 文档加载 API 服务
 */
import api from './axios'

export interface LoadDocumentRequest {
  file: File
  loader_id: string
  loader_params?: Record<string, unknown>
}

export interface LoadDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: {
      file_id: string
      file_name: string
      file_type?: string
      file_size?: number
      loader_id: string
      loader_name: string
      loader_params?: Record<string, unknown>
      timestamp: string
      total_documents: number
      load_duration: number
    }
    documents?: Array<{
      content: string
      metadata?: Record<string, unknown>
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
  
  if (request.loader_params) {
    formData.append('loader_params', JSON.stringify(request.loader_params))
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
