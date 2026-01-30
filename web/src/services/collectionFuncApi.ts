/**
 * 集合功能调试 API 服务 - 仅提供新增集合功能
 */
import api from './axios'

export interface CollectionFuncCreate {
  name: string
  description?: string
  parameters?: Record<string, unknown>
  dimension: number
  metric_type: string
  vector_type?: string
  schema_fields?: Array<{name: string, type: string}>
}

/**
 * 新增集合（功能调试）
 */
export async function createCollectionFunc(
  provider: string,
  vectorDbName: string,
  data: CollectionFuncCreate
): Promise<any> {
  const response = await api.post<any>(
    `/api/v1/collections-func/${provider}/${vectorDbName}`,
    data
  )
  return response
}
