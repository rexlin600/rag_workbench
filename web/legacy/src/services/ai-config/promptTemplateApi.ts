/**
 * 提示词模板 API 服务
 */
import type { PaginationResponse } from '@/types/common'
import api from '../axios'

// Re-export PaginationResponse for convenience
export type { PaginationResponse }

// 模板类型枚举
export const TEMPLATE_TYPES = {
  1: 'RAG查询',
  2: '规划检索',
  3: 'HyDE',
  4: '重排序',
  5: '内容摘要',
  6: '查询扩展',
  7: '查询分解',
  8: '编程问答',
  9: '文本翻译',
  10: '答案精炼',
  11: '格式转换',
  12: '意图识别',
  13: '文档分级',
  14: '提示词优化',
  15: '上下文压缩',
  16: '直接生成',
  17: '用户画像提炼',
  18: '长期记忆抽取',
} as const

// 语言类型枚举
export const LANGUAGES = {
  1: '中文',
  2: '英文',
  3: '多语言',
} as const

export interface PromptTemplate {
  id: number
  template_code: string
  template_name: string
  template_type: number
  language: number
  version: string
  system_prompt: string | null
  user_prompt_template: string
  variables: Record<string, unknown>
  example_input: Record<string, unknown> | null
  example_output: string | null
  description: string | null
  is_enabled: boolean
  created_at: string
  updated_at: string
  // 扩展字段
  template_type_name?: string
  language_name?: string
}

export interface PromptTemplateCreate {
  template_code: string
  template_name: string
  template_type: number
  language?: number
  version?: string
  system_prompt?: string | null
  user_prompt_template: string
  variables?: Record<string, unknown>
  example_input?: Record<string, unknown> | null
  example_output?: string | null
  description?: string | null
  is_enabled?: boolean
}

export interface PromptTemplateUpdate {
  template_name?: string
  template_type?: number
  language?: number
  version?: string
  system_prompt?: string | null
  user_prompt_template?: string
  variables?: Record<string, unknown>
  example_input?: Record<string, unknown> | null
  example_output?: string | null
  description?: string | null
}

export interface PromptTemplateQuery {
  template_code?: string
  template_name?: string
  template_type?: number
  language?: number
  is_enabled?: boolean
  sort_by?: string  // 排序字段
  sort_order?: 'asc' | 'desc'  // 排序方向
}

export interface PromptTemplateListResponse {
  success: boolean
  message?: string
  data: {
    items: PromptTemplate[]
    pagination: PaginationResponse
  }
}

export interface PromptTemplateResponse {
  success: boolean
  message?: string
  data: PromptTemplate
}

export interface BatchOperationResponse {
  success: boolean
  message?: string
  data: {
    success_count?: number
    failed_count?: number
    failed_ids?: number[]
    updated_count?: number
    message?: string
  }
}

/**
 * 分页查询提示词模板列表
 */
export async function getPromptTemplates(
  page: number = 1,
  pageSize: number = 20,
  query?: PromptTemplateQuery
): Promise<PromptTemplateListResponse> {
  const params: Record<string, unknown> = {
    page,
    page_size: pageSize,
  }

  if (query) {
    if (query.template_code) params.template_code = query.template_code
    if (query.template_name) params.template_name = query.template_name
    if (query.template_type !== undefined) params.template_type = query.template_type
    if (query.language !== undefined) params.language = query.language
    if (query.is_enabled !== undefined) params.is_enabled = query.is_enabled
    if (query.sort_by) params.sort_by = query.sort_by
    if (query.sort_order) params.sort_order = query.sort_order
  }

  const response = await api.get<PromptTemplateListResponse>(
    '/api/v1/prompt-templates',
    { params }
  )
  return response
}

/**
 * 获取提示词模板详情
 */
export async function getPromptTemplate(
  id: number
): Promise<PromptTemplateResponse> {
  const response = await api.get<PromptTemplateResponse>(
    `/api/v1/prompt-templates/${id}`
  )
  return response
}

/**
 * 创建提示词模板
 */
export async function createPromptTemplate(
  data: PromptTemplateCreate
): Promise<PromptTemplateResponse> {
  const response = await api.post<PromptTemplateResponse>(
    '/api/v1/prompt-templates',
    data
  )
  return response
}

/**
 * 更新提示词模板
 */
export async function updatePromptTemplate(
  id: number,
  data: PromptTemplateUpdate
): Promise<PromptTemplateResponse> {
  const response = await api.put<PromptTemplateResponse>(
    `/api/v1/prompt-templates/${id}`,
    data
  )
  return response
}

/**
 * 删除提示词模板
 */
export async function deletePromptTemplate(
  id: number
): Promise<{ success: boolean; message?: string }> {
  const response = await api.delete<{ success: boolean; message?: string }>(
    `/api/v1/prompt-templates/${id}`
  )
  return response
}

/**
 * 启用/禁用提示词模板
 */
export async function togglePromptTemplate(
  id: number,
  is_enabled: boolean
): Promise<PromptTemplateResponse> {
  const response = await api.patch<PromptTemplateResponse>(
    `/api/v1/prompt-templates/${id}/toggle`,
    { is_enabled }
  )
  return response
}

/**
 * 批量删除提示词模板
 */
export async function batchDeletePromptTemplates(
  ids: number[]
): Promise<BatchOperationResponse> {
  const response = await api.post<BatchOperationResponse>(
    '/api/v1/prompt-templates/batch/delete',
    { ids }
  )
  return response
}

/**
 * 批量启用/禁用提示词模板
 */
export async function batchTogglePromptTemplates(
  ids: number[],
  is_enabled: boolean
): Promise<BatchOperationResponse> {
  const response = await api.post<BatchOperationResponse>(
    '/api/v1/prompt-templates/batch/toggle',
    { ids, is_enabled }
  )
  return response
}

/**
 * 一键优化提示词（调用 QA 默认应答 LLM）
 */
export interface PromptOptimizeRequest {
  scope: 'system' | 'user'
  content: string
  template_type?: number
  language?: number
  description?: string | null
  counterpart?: string | null
}

export interface PromptOptimizeResult {
  scope: 'system' | 'user'
  original: string
  optimized: string
  provider: string
  model: string
  input_tokens?: number | null
  output_tokens?: number | null
}

export async function optimizePromptTemplate(
  data: PromptOptimizeRequest
): Promise<{ success: boolean; message?: string; data: PromptOptimizeResult }> {
  const response = await api.post<{ success: boolean; message?: string; data: PromptOptimizeResult }>(
    '/api/v1/prompt-templates/optimize',
    data
  )
  return response
}
