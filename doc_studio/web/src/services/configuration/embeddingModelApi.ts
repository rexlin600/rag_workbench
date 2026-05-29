/**
 * 嵌入模型 API 服务
 */
import api from '../axios'
import type { PaginationResponse } from '@/types/common'

// Re-export PaginationResponse for convenience
export type { PaginationResponse }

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

export interface EmbeddingModelListResponse {
  success: boolean
  message?: string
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
  pageSize: number = 20,
  provider?: string
): Promise<EmbeddingModelListResponse> {
  const response = await api.get<EmbeddingModelListResponse>(
    '/api/v1/embedding-models',
    {
      params: {
        page,
        page_size: pageSize,
        ...(provider && { provider }),
      },
    }
  )
  return response
}

/**
 * 查询本地嵌入模型列表（用于语义切块策略）
 */
export async function getLocalEmbeddingModels(
  page: number = 1,
  pageSize: number = 100
): Promise<EmbeddingModelListResponse> {
  const response = await api.get<EmbeddingModelListResponse>(
    '/api/v1/embedding-models/local',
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
    `/api/v1/embedding-models/${provider}/${encodeURIComponent(modelName)}`,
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
    `/api/v1/embedding-models/${provider}/${encodeURIComponent(modelName)}/enable`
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
    `/api/v1/embedding-models/${provider}/${encodeURIComponent(modelName)}/disable`
  )
  return response
}

