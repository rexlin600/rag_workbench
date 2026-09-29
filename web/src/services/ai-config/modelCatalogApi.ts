/**
 * 模型目录 API：厂商定义 + 内置模型清单。
 *
 * 数据由后端 /api/v1/models/providers 提供（抽取自 WeKnora 内置目录），
 * 前端不维护厂商静态表 —— 新增/更新厂商与模型只需更新后端数据文件。
 */

import api from '../axios'

export type ModelType = 'chat' | 'embedding' | 'rerank'

export interface CatalogModelCost {
  input?: number
  output?: number
  cache_read?: number
}

export interface CatalogModel {
  id: string
  name: string
  type: ModelType | string
  /** 通配匹配模式（如 qwen3*），仅用于识别未枚举的同族模型 */
  match?: string
  aliases?: string[]
  /** 通配家族条目：不进下拉，仅用于输入模型名时推断能力 */
  pattern_only?: boolean
  reasoning: boolean
  /** 输入模态：text / image / audio，image 即视觉模型 */
  input: string[]
  context_window?: number | null
  max_output_tokens?: number | null
  /** 嵌入维度 */
  dimension?: number | null
  cost?: CatalogModelCost | null
  /** 该模型参数的官方文档出处 */
  source?: string
}

export interface CatalogExtraField {
  key: string
  label: string
  type: string
  required?: boolean
  default?: string
  placeholder?: string
}

export interface CatalogProvider {
  value: string
  label: string
  labels: Record<string, string>
  description: string
  /** 服务商官方平台地址 */
  website?: string
  icon_url?: string
  /** 按模型类型的默认 Base URL（前端按当前表单类型取值） */
  default_urls: Record<string, string>
  model_types: string[]
  requires_auth: boolean
  auth: string
  api_key_env_default?: string
  extra_fields?: CatalogExtraField[]
  order: number
  models?: CatalogModel[]
}

export async function getModelProviders(modelType?: ModelType): Promise<CatalogProvider[]> {
  // axios 响应拦截器已解包一层：res 即 { success, data }
  const res = await api.get<{ success: boolean; data?: CatalogProvider[] }>('/api/v1/models/providers', {
    params: modelType ? { model_type: modelType } : {},
  })
  return res?.data ?? []
}
