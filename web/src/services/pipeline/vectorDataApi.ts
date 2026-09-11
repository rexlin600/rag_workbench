/**
 * 向量数据管理 API 服务
 */
import api from '../axios'

// Rerank 相关类型定义
export interface RerankSearchRequest {
  provider: string  // 向量数据库提供商
  vector_db_name: string  // 向量数据库名称
  collection_name: string  // 集合名称
  query_text: string  // 查询文本
  embedding_provider: string  // 嵌入模型提供商
  embedding_model: string  // 嵌入模型名称
  dimension?: number  // 向量维度（可选）
  filter_expression?: string  // 过滤表达式
  metric_type?: string  // 相似度度量类型
  search_params?: Record<string, any>  // 额外的搜索参数
  output_fields?: string[]  // 输出字段列表
  partition_names?: string[]  // 分区名称列表
  consistency_level?: string  // 一致性级别
  timeout?: number  // 超时时间（秒）
  threshold?: number  // 相似度阈值 (0-1)，只返回相似度 >= threshold 的结果
  threshold_type?: string  // 阈值类型：similarity(相似度) 或 distance(距离)
  recall_top_k?: number  // 召回数量（向量检索返回的数量）
  rerank_provider: string  // Rerank 模型供应商
  rerank_model: string  // Rerank 模型名称
  rerank_top_n?: number  // Rerank 后返回的数量
  rerank_threshold?: number  // Rerank 阈值
}

export interface RerankResultItem {
  id: string
  original_rank: number
  original_score: number
  original_raw_score: number
  content: string
  metadata: Record<string, any>
  custom_fields: Record<string, any>
  rerank_score: number
  rerank_rank: number
  score_delta: number
  rank_delta: number
  provider_raw_data?: Record<string, any>
}

export interface RerankSearchResponse {
  success: boolean
  message?: string
  data: {
    results: RerankResultItem[]
    total: number
    query: string
    model_used: string
    execution_time: number
    provider: string
    recall_count?: number
    rerank_count?: number
    /** 原始向量检索的度量类型 */
    metric_type?: string | null
    /** 向量数据库名称 */
    vector_db_name?: string | null
  }
}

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

/**
 * 向量相似度检索（支持可选的 Rerank）
 * 如果提供了 rerank_provider 和 rerank_model，则执行 Rerank 重排序
 */
export async function similaritySearchWithRerank(
  request: RerankSearchRequest
): Promise<RerankSearchResponse> {
  const response = await api.post<RerankSearchResponse>(
    '/api/v1/similarity-search',
    request
  )
  return response
}
