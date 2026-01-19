/**
 * Rerank 模型 API 服务
 */
import api from './axios'
import type { PaginationResponse } from '@/types/common'

export interface RerankModel {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  description: string | null
  is_local: boolean
  base_url: string | null
  auth_type: string
  max_query_length: number | null
  max_doc_length: number | null
  batch_size: number | null
  default_top_n: number | null
  score_range: { min: number; max: number } | null
  parameters: any
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export interface RerankModelCreate {
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  description?: string | null
  is_local?: boolean
  base_url?: string | null
  auth_type?: string
  max_query_length?: number | null
  max_doc_length?: number | null
  batch_size?: number | null
  default_top_n?: number | null
  score_range?: { min: number; max: number } | null
  parameters: any
  is_enabled?: boolean
}

export interface RerankModelUpdate {
  provider_display_name?: string | null
  model_display_name?: string | null
  description?: string | null
  is_local?: boolean | null
  base_url?: string | null
  auth_type?: string | null
  max_query_length?: number | null
  max_doc_length?: number | null
  batch_size?: number | null
  default_top_n?: number | null
  score_range?: { min: number; max: number } | null
  parameters?: any | null
  is_enabled?: boolean | null
}

export interface RerankModelListResponse {
  success: boolean
  data: {
    items: RerankModel[]
    pagination: PaginationResponse
  }
}

export interface RerankModelResponse {
  success: boolean
  message?: string
  data: RerankModel
}

/**
 * 分页查询 Rerank 模型列表
 */
export async function getRerankModels(
  page: number = 1,
  pageSize: number = 20,
  provider?: string
): Promise<RerankModelListResponse> {
  const response = await api.get<RerankModelListResponse>(
    '/api/v1/rerank-models',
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
 * 查询本地 Rerank 模型列表
 */
export async function getLocalRerankModels(
  page: number = 1,
  pageSize: number = 100
): Promise<RerankModelListResponse> {
  const response = await api.get<RerankModelListResponse>(
    '/api/v1/rerank-models/local',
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
 * 创建 Rerank 模型
 */
export async function createRerankModel(
  data: RerankModelCreate
): Promise<RerankModelResponse> {
  const response = await api.post<RerankModelResponse>(
    '/api/v1/rerank-models',
    data
  )
  return response
}

/**
 * 更新 Rerank 模型
 */
export async function updateRerankModel(
  provider: string,
  modelName: string,
  data: RerankModelUpdate
): Promise<RerankModelResponse> {
  const response = await api.put<RerankModelResponse>(
    `/api/v1/rerank-models/${provider}/${modelName}`,
    data
  )
  return response
}

/**
 * 启用 Rerank 模型
 */
export async function enableRerankModel(
  provider: string,
  modelName: string
): Promise<RerankModelResponse> {
  const response = await api.patch<RerankModelResponse>(
    `/api/v1/rerank-models/${provider}/${modelName}/enable`
  )
  return response
}

/**
 * 禁用 Rerank 模型
 */
export async function disableRerankModel(
  provider: string,
  modelName: string
): Promise<RerankModelResponse> {
  const response = await api.patch<RerankModelResponse>(
    `/api/v1/rerank-models/${provider}/${modelName}/disable`
  )
  return response
}
