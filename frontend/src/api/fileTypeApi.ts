/**
 * 文件类型 API 服务
 */
import api from './axios'

export interface FileType {
  id: number
  type_code: string
  display_name: string
  extensions: string[]
  sort_order: number
  created_at: string
  updated_at: string
}

export interface FileTypeCreate {
  type_code: string
  display_name: string
  extensions: string[]
  sort_order?: number
}

export interface FileTypeUpdate {
  display_name?: string
  extensions?: string[]
  sort_order?: number
}

export interface PaginationParams {
  page: number
  page_size: number
}

export interface PaginationResponse {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface FileTypeListResponse {
  success: boolean
  data: {
    items: FileType[]
    pagination: PaginationResponse
  }
}

export interface FileTypeResponse {
  success: boolean
  message?: string
  data: FileType
}

/**
 * 分页查询文件类型列表
 */
export async function getFileTypes(
  page: number = 1,
  pageSize: number = 20
): Promise<FileTypeListResponse> {
  const response = await api.get<FileTypeListResponse>('/api/v1/file-types', {
    params: {
      page,
      page_size: pageSize,
    },
  })
  return response
}

/**
 * 根据类型代码获取文件类型详情
 */
export async function getFileTypeByCode(
  typeCode: string
): Promise<FileTypeResponse> {
  const response = await api.get<FileTypeResponse>(
    `/api/v1/file-types/${typeCode}`
  )
  return response
}

/**
 * 创建文件类型
 */
export async function createFileType(
  data: FileTypeCreate
): Promise<FileTypeResponse> {
  const response = await api.post<FileTypeResponse>(
    '/api/v1/file-types',
    data
  )
  return response
}

/**
 * 更新文件类型
 */
export async function updateFileType(
  typeCode: string,
  data: FileTypeUpdate
): Promise<FileTypeResponse> {
  const response = await api.put<FileTypeResponse>(
    `/api/v1/file-types/${typeCode}`,
    data
  )
  return response
}

/**
 * 根据扩展名获取文件类型
 */
export async function getFileTypeByExtension(
  extension: string
): Promise<FileTypeResponse> {
  const response = await api.get<FileTypeResponse>(
    `/api/v1/file-types/by-extension/${extension}`
  )
  return response
}
