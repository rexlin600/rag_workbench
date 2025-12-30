/**
 * 集合管理 API 服务
 */
import api from './axios'
import type { PaginationResponse } from '@/types/common'

export interface CollectionCreate {
  name: string
  description?: string
  parameters?: Record<string, unknown>
  dimension: number
  metric_type: string
  vector_type?: string
  schema_fields?: Array<{name: string, type: string}>
}

export interface CollectionUpdate {
  description?: string
  parameters?: Record<string, unknown>
}

export interface CollectionInfo {
  name: string
  description: string | null
  parameters: Record<string, unknown>
  dimension: number
  metric_type: string | null
  vector_type?: string | null
  status: string | null
  count: number | null
  created_at: string | null
  fields_schema?: Record<string, string>
}

export interface CollectionListResponse {
  success: boolean
  data: {
    items: CollectionInfo[]
    pagination: {
      page: number
      page_size: number
      total: number
      total_pages: number
    }
  }
}

export interface CollectionDetailResponse {
  success: boolean
  data: CollectionInfo
}

/**
 * 分页查询集合列表
 */
export async function listCollections(
  provider: string,
  vectorDbName: string,
  page: number = 1,
  pageSize: number = 20
): Promise<CollectionListResponse> {
  const response = await api.get<CollectionListResponse>(
    `/api/v1/collections/${provider}/${vectorDbName}`,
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
 * 获取集合详情
 */
export async function getCollection(
  provider: string,
  vectorDbName: string,
  name: string
): Promise<CollectionDetailResponse> {
  const response = await api.get<CollectionDetailResponse>(
    `/api/v1/collections/${provider}/${vectorDbName}/${name}`
  )
  return response
}

/**
 * 新增集合
 */
export async function createCollection(
  provider: string,
  vectorDbName: string,
  data: CollectionCreate
): Promise<any> {
  const response = await api.post<any>(
    `/api/v1/collections/${provider}/${vectorDbName}`,
    data
  )
  return response
}

/**
 * 更新集合
 */
export async function updateCollection(
  provider: string,
  vectorDbName: string,
  name: string,
  data: CollectionUpdate
): Promise<any> {
  const response = await api.put<any>(
    `/api/v1/collections/${provider}/${vectorDbName}/${name}`,
    data
  )
  return response
}

/**
 * 删除集合
 */
export async function deleteCollection(
  provider: string,
  vectorDbName: string,
  name: string
): Promise<any> {
  const response = await api.delete<any>(
    `/api/v1/collections/${provider}/${vectorDbName}/${name}`
  )
  return response
}
