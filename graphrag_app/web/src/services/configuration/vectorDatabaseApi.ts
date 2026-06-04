import api from '../axios'
import { normalizeListResponse, type ListResponse, type RawListResponse } from './listResponse'

export interface VectorDatabase {
  id: number
  provider: string
  provider_display_name: string
  vector_db_name: string
  vector_db_display_name: string
  description: string | null
  is_local: boolean
  parameters: Array<Record<string, unknown>>
  enable: boolean
  /** 混合检索支持级别: "native"（原生支持 BM25+向量 RRF 融合）| "none"（不支持，纯向量检索） */
  hybrid_support: 'native' | 'none'
  created_at: string
  updated_at: string
}

export type VectorDatabaseListResponse = ListResponse<VectorDatabase>

/**
 * 分页查询向量数据库列表
 */
export async function getVectorDatabases(
  page: number = 1,
  pageSize: number = 100
): Promise<VectorDatabaseListResponse> {
  const res = await api.get<RawListResponse<VectorDatabase>>('/api/v1/vector-databases', {
    params: {
      page,
      page_size: pageSize,
    },
  })
  return normalizeListResponse(res)
}

/**
 * 根据供应商和名称获取向量数据库详情
 */
export async function getVectorDatabaseByProviderAndName(
  provider: string,
  vectorDbName: string
): Promise<{ success: boolean; data: VectorDatabase }> {
  return api.get(`/api/v1/vector-databases/${provider}/${vectorDbName}`)
}

/**
 * 创建向量数据库
 */
export async function createVectorDatabase(
  data: Partial<VectorDatabase>
): Promise<{ success: boolean; data: VectorDatabase }> {
  return api.post('/api/v1/vector-databases', data)
}

/**
 * 更新向量数据库
 */
export async function updateVectorDatabase(
  provider: string,
  vectorDbName: string,
  data: Partial<VectorDatabase>
): Promise<{ success: boolean; data: VectorDatabase }> {
  return api.put(`/api/v1/vector-databases/${provider}/${vectorDbName}`, data)
}

/**
 * 启用向量数据库
 */
export async function enableVectorDatabase(
  provider: string,
  vectorDbName: string
): Promise<{ success: boolean; data: VectorDatabase }> {
  return api.patch(`/api/v1/vector-databases/${provider}/${vectorDbName}/enable`)
}

/**
 * 禁用向量数据库
 */
export async function disableVectorDatabase(
  provider: string,
  vectorDbName: string
): Promise<{ success: boolean; data: VectorDatabase }> {
  return api.patch(`/api/v1/vector-databases/${provider}/${vectorDbName}/disable`)
}
