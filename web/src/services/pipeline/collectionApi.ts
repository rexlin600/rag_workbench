/**
 * 集合管理 API 服务
 */
import api from '../axios'

export interface CollectionCreate {
  name: string
  description?: string
  parameters?: Record<string, unknown>
  dimension: number
  metric_type: string
  vector_type?: string
  schema_fields?: Array<{name: string, type: string}>
  // 嵌入模型信息（记录推荐的嵌入模型，用于文本查询时参考）
  embedding_provider?: string | null
  embedding_model?: string | null
  enable_hybrid_search?: boolean
  // 父子切块（Small-to-Big）：自动声明 chunk_level / parent_id 字段
  enable_parent_child?: boolean
  // DashVector 高级参数（顶层透传）
  dtype?: 'FLOAT' | 'INT'
  quantize_type?: string
  timeout?: number
}

export interface CollectionInfo {
  name: string
  description: string | null
  parameters: Record<string, unknown>
  dimension: number
  metric_type: string | null
  vector_type?: string | null
  index_type?: string | null
  status: string | null
  count: number | null
  created_at: string | null
  fields_schema?: Record<string, string>
  // 嵌入模型信息（创建时手动指定的推荐值）
  embedding_provider?: string | null
  embedding_model?: string | null
  // 嵌入模型信息（从 metadata 文件读取的实际值）
  embedding_models_used?: {
    primary: {
      provider: string
      model: string
      model_name: string
      dimension: number
      updated_at: string
    }
  } | null
  recommended_query_model?: {
    provider: string
    model: string
    model_name: string
    dimension: number
    reason: string
  } | null
}

export interface CollectionListResponse {
  success: boolean
  message?: string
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
  message?: string
  data: CollectionInfo
}

/**
 * 分页查询集合列表
 * @param excludeGraphDerived 排除图谱流程自动创建的 {graph_id}_graphrag 摘要集合（知识库选择场景）
 */
export async function listCollections(
  provider: string,
  vectorDbName: string,
  page: number = 1,
  pageSize: number = 20,
  includeStats: boolean = false,
  excludeGraphDerived: boolean = false
): Promise<CollectionListResponse> {
  const response = await api.get<CollectionListResponse>(
    `/api/v1/collections/${provider}/${vectorDbName}`,
    {
      params: {
        page,
        page_size: pageSize,
        include_stats: includeStats,
        exclude_graph_derived: excludeGraphDerived,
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
