/**
 * 向量数据管理 API 服务
 */
import api from '../axios'

export interface VectorData {
  id: string  // 改为字符串类型，避免 JavaScript 精度丢失问题（Milvus ID 可能超过 2^53）
  content: string
  vector: number[]
  metadata: Record<string, any>
  custom_fields: Record<string, any>
}

export interface VectorDataListResponse {
  items: VectorData[]
  total: number
  page: number
  page_size: number
  total_pages: number
  message?: string
}

export interface VectorDataListResult {
  success: boolean
  message?: string
  data: VectorDataListResponse
}

export interface VectorDataResult {
  success: boolean
  message?: string
  data: VectorData
}

/**
 * 分页查询向量数据
 */
export async function queryVectorData(
  provider: string,
  vectorDbName: string,
  collectionName: string,
  page: number = 1,
  pageSize: number = 20,
  expr?: string
): Promise<VectorDataListResult> {
  const params = new URLSearchParams()
  params.append('page', page.toString())
  params.append('page_size', pageSize.toString())
  if (expr) {
    params.append('expr', expr)
  }

  const response = await api.get<VectorDataListResult>(
    `/api/v1/vector-store/vectors/${provider}/${vectorDbName}/${collectionName}?${params.toString()}`
  )
  return response
}

/**
 * 获取向量数据详情
 */
export async function getVectorDataById(
  provider: string,
  vectorDbName: string,
  collectionName: string,
  vectorId: string  // 改为字符串类型
): Promise<VectorDataResult> {
  const response = await api.get<VectorDataResult>(
    `/api/v1/vector-store/vectors/${provider}/${vectorDbName}/${collectionName}/${vectorId}`
  )
  return response
}

/**
 * 删除向量数据
 */
export async function deleteVectorData(
  provider: string,
  vectorDbName: string,
  collectionName: string,
  ids: string[]  // 改为字符串数组类型
): Promise<{ success: boolean; message: string }> {
  const response = await api.delete<{ success: boolean; message: string }>(
    `/api/v1/vector-store/vectors/${provider}/${vectorDbName}/${collectionName}`,
    { data: { ids } }
  )
  return response
}
