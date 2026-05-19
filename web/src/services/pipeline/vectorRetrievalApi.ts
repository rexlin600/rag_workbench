/**
 * 向量检索 API 服务
 */
import api from '../axios'

export interface VectorSearchResultItem {
  id: string
  content: string
  vector: number[]
  metadata: Record<string, any>
  custom_fields: Record<string, any>
  /** 标准化相似度分数 (0-1)，值越大越相似 */
  score: number
  /** 原始分数（向量数据库返回的原始值） */
  raw_score?: number | null
  rank: number
}

export interface VectorSearchResponse {
  results: VectorSearchResultItem[]
  total: number
  query_vector: number[] | null
  /** 相似度度量类型 (L2, IP, COSINE) */
  metric_type?: string | null
  /** 向量数据库名称 */
  vector_db_name?: string | null
}

export interface VectorSearchResult {
  success: boolean
  message?: string
  data: VectorSearchResponse
}

export interface VectorSearchRequest {
  query_text?: string
  query_vector?: number[]
  entity_id?: string
  // 嵌入模型配置（使用 query_text 时必需）
  embedding_provider?: string
  embedding_model?: string
  dimension?: number
  top_k: number
  filter_expression?: string
  metric_type?: string
  search_params?: Record<string, any>
  // Milvus 高级参数
  output_fields?: string[]
  partition_names?: string[]
  consistency_level?: string
  timeout?: number
  offset?: number
  // 应用层阈值过滤参数
  threshold?: number
  threshold_type?: 'similarity' | 'distance'
  // BM25 混合检索
  enable_bm25?: boolean
}

/**
 * 向量相似度检索（支持可选的 Rerank）
 * 统一接口，支持向量检索和 Rerank 重排序
 */
export async function similaritySearch(
  provider: string,
  vectorDbName: string,
  collectionName: string,
  request: VectorSearchRequest
): Promise<VectorSearchResult> {
  const response = await api.post<VectorSearchResult>(
    '/api/v1/similarity-search',
    {
      provider,
      vector_db_name: vectorDbName,
      collection_name: collectionName,
      ...request
    }
  )
  return response
}
