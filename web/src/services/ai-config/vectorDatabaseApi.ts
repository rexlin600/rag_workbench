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

/** 类型目录字段 schema（对齐 WeKnora VectorStoreFieldInfo） */
export interface VectorStoreFieldInfo {
  name: string
  type: 'string' | 'number' | 'boolean'
  required?: boolean
  sensitive?: boolean
  default?: string | number | boolean
  description?: string
  immutable?: boolean
  min?: number
  max?: number
  enum?: string[]
}

/** 向量数据库类型（GET /vector-databases/types） */
export interface VectorStoreTypeInfo {
  type: string
  display_name: string
  description?: string
  /** 内置默认库（随服务自动注册，不可删除） */
  builtin?: boolean
  /** 连接信息继承本服务配置，无需填写 */
  use_default_connection?: boolean
  /** 检索引擎三件套是否已适配；false 时仅支持注册与连接测试 */
  runtime_ready?: boolean
  connection_fields: VectorStoreFieldInfo[]
  index_fields?: VectorStoreFieldInfo[]
}

/** 查询支持的向量数据库类型目录 */
export async function getVectorStoreTypes(): Promise<VectorStoreTypeInfo[]> {
  const res = await api.get<{ success: boolean; data: VectorStoreTypeInfo[] }>('/api/v1/vector-databases/types')
  return res?.data ?? []
}

/** 测试向量数据库连接（真实探针，按类型分发） */
export async function testVectorStoreConnection(
  type: string,
  parameters: Record<string, unknown>
): Promise<{ ok: boolean; message: string }> {
  const res = await api.post<{ success: boolean; data: { ok: boolean; message: string } }>(
    '/api/v1/vector-databases/test-connection',
    { type, parameters }
  )
  return res?.data ?? { ok: false, message: '无响应' }
}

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

/**
 * 删除向量数据库（内置 PostgreSQL 默认库会被后端拒绝）
 */
export async function deleteVectorDatabase(
  provider: string,
  vectorDbName: string
): Promise<{ success: boolean; message?: string }> {
  return api.delete(`/api/v1/vector-databases/${provider}/${vectorDbName}`)
}
