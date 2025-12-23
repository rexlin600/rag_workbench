/**
 * 文档加载器 API 服务
 */
import api from './axios'

export interface DocumentLoader {
  id: number
  loader_code: string
  file_type_code: string
  display_name: string
  description: string | null
  class_path: string
  is_enable: boolean
  parameters: Array<Record<string, any>> | null
  supported_chunk_strategy: string[] | null
  created_at: string
  updated_at: string
}

export interface DocumentLoaderCreate {
  loader_code: string
  file_type_code: string
  display_name: string
  description?: string | null
  class_path: string
  is_enable?: boolean
  parameters?: Array<Record<string, any>> | null
  supported_chunk_strategy?: string[] | null
}

export interface DocumentLoaderUpdate {
  display_name?: string | null
  description?: string | null
  class_path?: string | null
  parameters?: Array<Record<string, any>> | null
  supported_chunk_strategy?: string[] | null
}

export interface DocumentLoaderGroup {
  file_type_code: string
  loaders: DocumentLoader[]
}

export interface DocumentLoaderListResponse {
  success: boolean
  data: DocumentLoaderGroup[]
}

export interface DocumentLoaderListByFileTypeResponse {
  success: boolean
  data: DocumentLoader[]
}

export interface DocumentLoaderResponse {
  success: boolean
  message?: string
  data: DocumentLoader
}

/**
 * 查询文档加载器列表（按文件类型分组）
 */
export async function getDocumentLoaders(): Promise<DocumentLoaderListResponse> {
  const response = await api.get<DocumentLoaderListResponse>(
    '/api/v1/document-loaders'
  )
  return response
}

/**
 * 创建文档加载器
 */
export async function createDocumentLoader(
  data: DocumentLoaderCreate
): Promise<DocumentLoaderResponse> {
  const response = await api.post<DocumentLoaderResponse>(
    '/api/v1/document-loaders',
    data
  )
  return response
}

/**
 * 更新文档加载器
 */
export async function updateDocumentLoader(
  loaderCode: string,
  data: DocumentLoaderUpdate
): Promise<DocumentLoaderResponse> {
  const response = await api.put<DocumentLoaderResponse>(
    `/api/v1/document-loaders/${loaderCode}`,
    data
  )
  return response
}

/**
 * 启用文档加载器
 */
export async function enableDocumentLoader(
  loaderCode: string
): Promise<DocumentLoaderResponse> {
  const response = await api.patch<DocumentLoaderResponse>(
    `/api/v1/document-loaders/${loaderCode}/enable`
  )
  return response
}

/**
 * 禁用文档加载器
 */
export async function disableDocumentLoader(
  loaderCode: string
): Promise<DocumentLoaderResponse> {
  const response = await api.patch<DocumentLoaderResponse>(
    `/api/v1/document-loaders/${loaderCode}/disable`
  )
  return response
}

/**
 * 根据文件类型代码查询文档加载器列表
 */
export async function getDocumentLoadersByFileType(
  fileTypeCode: string
): Promise<DocumentLoaderListByFileTypeResponse> {
  const response = await api.get<DocumentLoaderListByFileTypeResponse>(
    `/api/v1/document-loaders/by-file-type/${fileTypeCode}`
  )
  return response
}

/**
 * 根据加载器代码查询文档加载器
 */
export async function getDocumentLoaderByCode(
  loaderCode: string
): Promise<DocumentLoaderResponse> {
  const response = await api.get<DocumentLoaderResponse>(
    `/api/v1/document-loaders/${loaderCode}`
  )
  return response
}
