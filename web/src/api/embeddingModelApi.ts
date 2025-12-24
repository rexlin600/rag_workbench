/**
 * 嵌入模型 API 服务
 */
import api from './axios'

export interface EmbeddingModel {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  is_local: boolean
  description: string | null
  dimensions: number[]
  max_input_length: number | null
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export interface EmbeddingModelCreate {
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  is_local?: boolean
  description?: string | null
  dimensions: number[]
  max_input_length?: number | null
  is_enabled?: boolean
}

export interface EmbeddingModelUpdate {
  provider?: string | null
  provider_display_name?: string | null
  model_name?: string | null
  model_display_name?: string | null
  is_local?: boolean | null
  description?: string | null
  dimensions?: number[] | null
  max_input_length?: number | null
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

export interface EmbeddingModelListResponse {
  success: boolean
  data: {
    items: EmbeddingModel[]
    pagination: PaginationResponse
  }
}

export interface EmbeddingModelResponse {
  success: boolean
  message?: string
  data: EmbeddingModel
}

/**
 * 分页查询嵌入模型列表
 */
export async function getEmbeddingModels(
  page: number = 1,
  pageSize: number = 20
): Promise<EmbeddingModelListResponse> {
  const response = await api.get<EmbeddingModelListResponse>(
    '/api/v1/embedding-models',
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
 * 创建嵌入模型
 */
export async function createEmbeddingModel(
  data: EmbeddingModelCreate
): Promise<EmbeddingModelResponse> {
  const response = await api.post<EmbeddingModelResponse>(
    '/api/v1/embedding-models',
    data
  )
  return response
}

/**
 * 更新嵌入模型
 */
export async function updateEmbeddingModel(
  provider: string,
  modelName: string,
  data: EmbeddingModelUpdate
): Promise<EmbeddingModelResponse> {
  const response = await api.put<EmbeddingModelResponse>(
    `/api/v1/embedding-models/${provider}/${modelName}`,
    data
  )
  return response
}

/**
 * 启用嵌入模型
 */
export async function enableEmbeddingModel(
  provider: string,
  modelName: string
): Promise<EmbeddingModelResponse> {
  const response = await api.patch<EmbeddingModelResponse>(
    `/api/v1/embedding-models/${provider}/${modelName}/enable`
  )
  return response
}

/**
 * 禁用嵌入模型
 */
export async function disableEmbeddingModel(
  provider: string,
  modelName: string
): Promise<EmbeddingModelResponse> {
  const response = await api.patch<EmbeddingModelResponse>(
    `/api/v1/embedding-models/${provider}/${modelName}/disable`
  )
  return response
}

