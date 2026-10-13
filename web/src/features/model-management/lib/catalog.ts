/**
 * 模型管理域 · 目录/厂商/类型元数据工具。
 * 数据来源：src/api/generated/model（契约类型），此处只做展示层换算与匹配。
 */
import type { CatalogModel, CatalogModelCost } from '@/api/generated/model'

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
  { value: 'zhipuai', label: '智谱', av: 'av-zhipu' },
  { value: 'zhipu', label: '智谱', av: 'av-zhipu' },
  { value: 'siliconflow', label: 'SiliconFlow', av: 'av-siliconflow' },
  { value: 'volcano', label: '火山方舟', av: 'av-volcano' },
  { value: 'volcengine', label: '火山方舟', av: 'av-volcano' },
  { value: 'moonshot', label: 'Moonshot', av: 'av-moonshot' },
  { value: 'custom', label: '自定义（OpenAI 兼容）', av: 'av-custom' },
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

/* ============ 目录成本提取 ============ */
/* 内置目录 cost dict 的口径为 $/1M tokens（input: 0.15 = $0.15/1M），
 * 兼容历史 per-token 键名（*_per_token 值域 <1 视为 per-token 自动换算）。 */

export interface CatalogCostPair {
  /** per-token 输入单价（null = 未知） */
  input: number | null
  /** per-token 输出单价（null = 未知） */
  output: number | null
}

function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

/**
 * 目录 cost dict → per-token 输入/输出价。
 * 兼容键：input / input_cost / input_price（per-token）与 input_per_1m / input_cost_per_1m（$/1M）。
 */
export function extractCatalogCost(cost: CatalogModelCost | null | undefined): CatalogCostPair {
  if (!cost || typeof cost !== 'object') return { input: null, output: null }
  const c = cost as Record<string, unknown>
  // 口径归一：显式 *_per_token 键直接采用；裸键（input/output 等）按值域启发——
  // v < 0.001 视为 per-token（如 0.0000025），否则视为 $/1M（如 0.15/0.66）；统一归一为 per-token
  const normalize = (keys: string[]): number | null => {
    for (const k of keys) {
      const v = num(c[k])
      if (v === null) continue
      const perTokenKey = /per_token$/.test(k)
      const isPerToken = perTokenKey || v < 0.001
      return isPerToken ? v : v / 1_000_000
    }
    return null
  }
  const input = normalize(['input_cost_per_token', 'input_price_per_token', 'input', 'input_cost', 'input_price', 'input_per_1m', 'input_cost_per_1m', 'input_price_per_1m'])
  const output = normalize(['output_cost_per_token', 'output_price_per_token', 'output', 'output_cost', 'output_price', 'output_per_1m', 'output_cost_per_1m', 'output_price_per_1m'])
  return { input, output }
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

/* ============ 能力中文胶囊（supports_* → 视觉/深度思考/JSON 输出/工具调用） ============ */

export interface CapabilityFlag {
  key: 'vision' | 'reasoning' | 'json' | 'function'
  label: string
  cls: 'blue' | 'violet' | 'green' | 'orange'
}

export const LLM_CAPABILITIES: CapabilityFlag[] = [
  { key: 'vision', label: '视觉', cls: 'blue' },
  { key: 'reasoning', label: '深度思考', cls: 'violet' },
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
