/**
 * 向量数据库 API 服务
 */
import api from './axios'

export interface VectorDatabase {
  id: number
  provider: string
  provider_display_name: string
  vector_db_name: string
  vector_db_display_name: string
  description: string | null
  is_local: boolean
  parameters: Array<Record<string, any>>
  enable: boolean
  created_at: string
  updated_at: string
}

export interface VectorDatabaseCreate {
  provider: string
  provider_display_name: string
  vector_db_name: string
  vector_db_display_name: string
  description?: string | null
  is_local?: boolean
  parameters: Array<Record<string, any>>
  enable?: boolean
}

export interface VectorDatabaseUpdate {
  provider?: string | null
  provider_display_name?: string | null
  vector_db_name?: string | null
  vector_db_display_name?: string | null
  description?: string | null
  is_local?: boolean | null
  parameters?: Array<Record<string, any>> | null
  enable?: boolean | null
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

export interface VectorDatabaseListResponse {
  success: boolean
  data: {
    items: VectorDatabase[]
    pagination: PaginationResponse
  }
}

export interface VectorDatabaseResponse {
  success: boolean
  message?: string
  data: VectorDatabase
}

/**
 * 分页查询向量数据库列表
 */
export async function getVectorDatabases(
  page: number = 1,
  pageSize: number = 20
): Promise<VectorDatabaseListResponse> {
  const response = await api.get<VectorDatabaseListResponse>(
    '/api/v1/vector-databases',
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
 * 根据供应商和名称获取向量数据库详情
 */
export async function getVectorDatabaseByProviderAndName(
  provider: string,
  vectorDbName: string
): Promise<VectorDatabaseResponse> {
  const response = await api.get<VectorDatabaseResponse>(
    `/api/v1/vector-databases/${provider}/${vectorDbName}`
  )
  return response
}

/**
 * 创建向量数据库
 */
export async function createVectorDatabase(
  data: VectorDatabaseCreate
): Promise<VectorDatabaseResponse> {
  const response = await api.post<VectorDatabaseResponse>(
    '/api/v1/vector-databases',
    data
  )
  return response
}

/**
 * 更新向量数据库
 */
export async function updateVectorDatabase(
  provider: string,
  vectorDbName: string,
  data: VectorDatabaseUpdate
): Promise<VectorDatabaseResponse> {
  const response = await api.put<VectorDatabaseResponse>(
    `/api/v1/vector-databases/${provider}/${vectorDbName}`,
    data
  )
  return response
}

/**
 * 启用向量数据库
 */
export async function enableVectorDatabase(
  provider: string,
  vectorDbName: string
): Promise<VectorDatabaseResponse> {
  const response = await api.patch<VectorDatabaseResponse>(
    `/api/v1/vector-databases/${provider}/${vectorDbName}/enable`
  )
  return response
}

/**
 * 禁用向量数据库
 */
export async function disableVectorDatabase(
  provider: string,
  vectorDbName: string
): Promise<VectorDatabaseResponse> {
  const response = await api.patch<VectorDatabaseResponse>(
    `/api/v1/vector-databases/${provider}/${vectorDbName}/disable`
  )
  return response
}
