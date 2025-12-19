/**
 * 分块策略 API 服务
 */
import api from './axios'

export interface ChunkingStrategy {
  id: number
  strategy_code: string
  category: string | null
  display_name: string
  icon: string | null
  description: string | null
  use_cases: string[] | null
  class_path: string | null
  parameters: Array<Record<string, any>> | null
  is_enable: boolean
  created_at: string
  updated_at: string
}

export interface ChunkingStrategyCreate {
  strategy_code: string
  category?: string | null
  display_name: string
  icon?: string | null
  description?: string | null
  use_cases?: string[] | null
  class_path?: string | null
  parameters?: Array<Record<string, any>> | null
  is_enable?: boolean
}

export interface ChunkingStrategyUpdate {
  category?: string | null
  display_name?: string | null
  icon?: string | null
  description?: string | null
  use_cases?: string[] | null
  class_path?: string | null
  parameters?: Array<Record<string, any>> | null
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

export interface ChunkingStrategyListResponse {
  success: boolean
  data: {
    items: ChunkingStrategy[]
    pagination: PaginationResponse
  }
}

export interface ChunkingStrategyResponse {
  success: boolean
  message?: string
  data: ChunkingStrategy
}

/**
 * 分页查询分块策略列表
 */
export async function getChunkStrategies(
  page: number = 1,
  pageSize: number = 20
): Promise<ChunkingStrategyListResponse> {
  const response = await api.get<ChunkingStrategyListResponse>(
    '/api/v1/chunk-strategies',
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
 * 创建分块策略
 */
export async function createChunkStrategy(
  data: ChunkingStrategyCreate
): Promise<ChunkingStrategyResponse> {
  const response = await api.post<ChunkingStrategyResponse>(
    '/api/v1/chunk-strategies',
    data
  )
  return response
}

/**
 * 更新分块策略
 */
export async function updateChunkStrategy(
  strategyCode: string,
  data: ChunkingStrategyUpdate
): Promise<ChunkingStrategyResponse> {
  const response = await api.put<ChunkingStrategyResponse>(
    `/api/v1/chunk-strategies/${strategyCode}`,
    data
  )
  return response
}

/**
 * 启用分块策略
 */
export async function enableChunkStrategy(
  strategyCode: string
): Promise<ChunkingStrategyResponse> {
  const response = await api.patch<ChunkingStrategyResponse>(
    `/api/v1/chunk-strategies/${strategyCode}/enable`
  )
  return response
}

/**
 * 禁用分块策略
 */
export async function disableChunkStrategy(
  strategyCode: string
): Promise<ChunkingStrategyResponse> {
  const response = await api.patch<ChunkingStrategyResponse>(
    `/api/v1/chunk-strategies/${strategyCode}/disable`
  )
  return response
}

export interface ChunkingStrategyListByCodesResponse {
  success: boolean
  data: ChunkingStrategy[]
}

/**
 * 根据策略代码列表查询切块策略列表
 */
export async function getChunkStrategiesByCodes(
  strategyCodes: string[]
): Promise<ChunkingStrategyListByCodesResponse> {
  const response = await api.post<ChunkingStrategyListByCodesResponse>(
    '/api/v1/chunk-strategies/by-codes',
    strategyCodes
  )
  return response
}
