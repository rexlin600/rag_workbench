/**
 * 模型管理域 · 目录/厂商/类型元数据工具。
 * 数据来源：src/api/generated/model（契约类型），此处只做展示层换算与匹配。
 */
import type { CatalogModel } from '@/api/generated/model'

/* ============ 厂商 brand 元数据（ProviderIcon 三级回退的最后一级） ============ */

export interface ProviderBrand {
  /** 契约 provider 标识（openai / dashscope / …） */
  value: string
  /** 展示名 */
  label: string
  /** avatar 类名（model-mgmt.css 内 --bd-* 厂商标识色） */
  av: string
}

export const PROVIDER_BRANDS: ProviderBrand[] = [
  { value: 'openai', label: 'OpenAI', av: 'av-openai' },
  { value: 'anthropic', label: 'Anthropic', av: 'av-anthropic' },
  { value: 'deepseek', label: 'DeepSeek', av: 'av-deepseek' },
  { value: 'qwen', label: 'Qwen（阿里百炼）', av: 'av-qwen' },
  { value: 'dashscope', label: 'Qwen（阿里百炼）', av: 'av-qwen' },
  // 引擎运行时标识（存量配置行的真实值），与后端引擎凭据别名组同口径
  { value: 'alibaba', label: 'Alibaba（阿里云百炼）', av: 'av-qwen' },
  { value: 'zhipuai', label: '智谱', av: 'av-zhipu' },
  { value: 'zhipu', label: '智谱', av: 'av-zhipu' },
  { value: 'z.ai', label: 'Z.ai（智谱）', av: 'av-zhipu' },
  { value: 'postgresql', label: 'PostgreSQL · pgvector', av: 'av-custom' },
  { value: 'siliconflow', label: 'SiliconFlow', av: 'av-siliconflow' },
  { value: 'volcano', label: '火山方舟', av: 'av-volcano' },
  { value: 'volcengine', label: '火山方舟', av: 'av-volcano' },
  { value: 'moonshot', label: 'Moonshot', av: 'av-moonshot' },
  { value: 'custom', label: '自定义（OpenAI兼容）', av: 'av-custom' },
]

const BRAND_BY_VALUE = new Map(PROVIDER_BRANDS.map((b) => [b.value, b]))

export function providerBrand(provider: string | null | undefined): ProviderBrand {
  const key = (provider ?? '').trim().toLowerCase()
  return (
    BRAND_BY_VALUE.get(key) ?? {
      value: key || 'custom',
      label: provider || '自定义',
      av: 'av-custom',
    }
  )
}

/** 厂商展示名兜底：契约 display_name > 品牌表 > 原值。 */
export function providerLabel(provider: string | null | undefined, displayName?: string | null): string {
  if (displayName && displayName.trim()) return displayName
  return providerBrand(provider).label
}

/**
 * 厂商标识 SVG 地址（GET /models/providers/{id}/icon）。
 * 后端负责旧标识别名归一（dashscope→aliyun 等）与 generic.svg 兜底，
 * 因此任何 provider 值都有图可显；未知厂商返回通用图标。
 */
export function providerIconUrl(provider: string | null | undefined): string {
  const key = (provider ?? '').trim().toLowerCase() || 'generic'
  return `/api/v1/models/providers/${encodeURIComponent(key)}/icon`
}

/* ============ 目录匹配（配置行 ↔ 目录快照） ============ */

/** 按 provider + model_name 在目录条目中找快照（model_key=provider/id，多口径匹配）。 */
export function matchCatalogModel(
  items: CatalogModel[] | undefined,
  provider: string | null | undefined,
  modelName: string | null | undefined,
): CatalogModel | undefined {
  if (!items || !modelName) return undefined
  const p = (provider ?? '').trim().toLowerCase()
  const m = modelName.trim().toLowerCase()
  if (!m) return undefined
  return (
    items.find((it) => it.model_key?.toLowerCase() === `${p}/${m}`) ??
    items.find(
      (it) =>
        (!p || (it.provider ?? '').toLowerCase() === p) &&
        (it.id?.toLowerCase() === m || it.name?.toLowerCase() === m),
    )
  )
}

/* ============ 能力中文胶囊（supports_* → 深度思考/视觉/JSON 输出/工具调用） ============ */

export interface CapabilityFlag {
  key: 'vision' | 'reasoning' | 'json' | 'function'
  label: string
  cls: 'blue' | 'violet' | 'green' | 'orange'
}

/** 固定展示顺序：深度思考 → 视觉 → JSON 输出 → 工具调用（列表/抽屉/快照均按此排布）。 */
export const LLM_CAPABILITIES: CapabilityFlag[] = [
  { key: 'reasoning', label: '深度思考', cls: 'violet' },
  { key: 'vision', label: '视觉', cls: 'blue' },
  { key: 'json', label: 'JSON 输出', cls: 'green' },
  { key: 'function', label: '工具调用', cls: 'orange' },
]

export function capabilityValue(model: CatalogModel | undefined, key: CapabilityFlag['key']): boolean {
  if (!model) return false
  switch (key) {
    case 'vision':
      return !!model.supports_vision
    case 'reasoning':
      return !!model.supports_reasoning || !!model.reasoning
    case 'json':
      return false // 同步目录不再提供 json_output 能力位
    case 'function':
      return false // 同步目录不再提供 function_calling 能力位
  }
}

/* ============ 厂商能力胶囊（注册表 capabilities → 大模型/嵌入/重排/向量库/搜索） ============ */

export interface ProviderCapabilityFlag {
  key: string
  label: string
  cls: 'blue' | 'violet' | 'green' | 'orange' | 'cyan' | 'rose' | 'gray'
}

/**
 * 厂商场景的唯一展示注册表：凭据筛选、能力胶囊、场景图标都从这里取值。
 * 未知能力仍可由调用方作为扩展项展示，避免前后端灰度发布时丢失信息。
 */
export const PROVIDER_CAPABILITIES: ProviderCapabilityFlag[] = [
  { key: 'llm', label: '大模型', cls: 'blue' },
  { key: 'embedding', label: '嵌入', cls: 'cyan' },
  { key: 'rerank', label: '重排', cls: 'rose' },
  { key: 'vision', label: '视觉模型', cls: 'blue' },
  { key: 'asr', label: '语音识别', cls: 'green' },
  { key: 'vector', label: '向量库', cls: 'violet' },
  { key: 'graph', label: '图数据库', cls: 'cyan' },
  { key: 'storage', label: '文件存储', cls: 'orange' },
  { key: 'parsing', label: '文档解析', cls: 'green' },
  { key: 'websearch', label: '搜索', cls: 'orange' },
]

export const PROVIDER_CAPABILITY_BY_KEY = new Map(
  PROVIDER_CAPABILITIES.map((capability) => [capability.key, capability]),
)

/* ============ 动态默认参数预设（目录契约无 supported_openai_params 字段，按原型口径预设） ============ */

export type ParamFieldType = 'number' | 'text' | 'select'

export interface ParamFieldSpec {
  name: string
  label: string
  type: ParamFieldType
  /** number：step/min/max；select：选项 */
  step?: number
  min?: number
  max?: number
  options?: string[]
  /** select 选项的中文标签 */
  optionLabels?: Record<string, string>
}

/** 大模型默认参数（对齐 supported_openai_params 常见集） */
export const LLM_PARAM_FIELDS: ParamFieldSpec[] = [
  { name: 'temperature', label: 'temperature', type: 'number', step: 0.1, min: 0, max: 2 },
  { name: 'top_p', label: 'top_p', type: 'number', step: 0.05, min: 0, max: 1 },
  {
    name: 'reasoning_effort',
    label: 'reasoning_effort',
    type: 'select',
    options: ['low', 'medium', 'high'],
  },
]

/** 嵌入模型默认参数（快照口径：dimensions / encoding_format / batch_size） */
export const EMBEDDING_PARAM_FIELDS: ParamFieldSpec[] = [
  { name: 'batch_size', label: 'batch_size', type: 'number', step: 8, min: 1 },
  { name: 'dimensions', label: 'dimensions', type: 'number', step: 128, min: 256 },
  {
    name: 'encoding_format',
    label: 'encoding_format',
    type: 'select',
    options: ['float', 'base64'],
  },
]

/** 重排模型默认参数（快照口径：top_n / return_documents） */
export const RERANK_PARAM_FIELDS: ParamFieldSpec[] = [
  { name: 'top_n', label: 'top_n', type: 'number', min: 1, max: 200 },
  {
    name: 'return_documents',
    label: 'return_documents',
    type: 'select',
    options: ['false', 'true'],
    optionLabels: { 'false': '否（仅返回次序）', true: '是（返回原文）' },
  },
]

/* ============ token 数值展示（128K / 8K） ============ */

export function formatTokenCount(tokens: number | null | undefined): string {
  if (tokens === null || tokens === undefined) return '—'
  if (tokens >= 1_048_576 && tokens % 1_048_576 === 0) return `${tokens / 1_048_576}M`
  if (tokens >= 1024 && tokens % 1024 === 0) return `${tokens / 1024}K`
  return tokens.toLocaleString('zh-CN')
}
