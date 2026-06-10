/**
 * 主流 LLM 厂商的"一键填入"参数示例。
 *
 * 设计原则：
 * - 不做强校验，仅作为 JsonEditor 顶部"填入示例"按钮的模板
 * - 用户完全自由编辑；新增厂商只需在此文件加一项即可（也支持 Custom 兜底）
 * - 示例基于 2026-05 官方文档调研
 */

export interface ProviderFieldHint {
  /** 字段名 */
  key: string
  /** 数据类型，仅作 UI 提示 */
  type: string
  /** 中文说明 */
  description: string
}

export interface ProviderExample {
  /** 显示名称 */
  display_name: string
  /** 默认 base_url（OpenAI 兼容端点） */
  base_url_default: string
  /** 默认 API Key 环境变量名 */
  api_key_env_default: string
  /** 是否默认勾选"支持思考过程" */
  supports_reasoning_default: boolean
  /** 一键填入：标准参数示例 JSON */
  default_parameters_example: Record<string, unknown>
  /** 一键填入：厂商私有参数示例 JSON（通用/非思考模式） */
  provider_extra_example: Record<string, unknown>
  /** 选中思考模型时自动填入的 provider_extra（supports_reasoning=true 时使用） */
  thinking_provider_extra_example: Record<string, unknown>
  /** 官方文档链接 */
  docs_url: string
  /** known_fields hint：JsonEditor 旁的"该厂商常见字段"提示列表 */
  known_fields: ProviderFieldHint[]
  /** 思考模式参数提示，supports_reasoning=true 时展示 */
  thinking_hint?: string
}

export const PROVIDER_EXAMPLES: Record<string, ProviderExample> = {
  OpenAI: {
    display_name: 'OpenAI',
    base_url_default: 'https://api.openai.com/v1',
    api_key_env_default: 'OPENAI_API_KEY',
    supports_reasoning_default: false,
    default_parameters_example: {
      temperature: 0.7,
      top_p: 1.0,
      max_tokens: 4096,
      presence_penalty: 0,
      frequency_penalty: 0,
    },
    provider_extra_example: {},
    thinking_provider_extra_example: {},  // o-series 的 reasoning_effort 在 default_parameters 中，非 extra_body
    docs_url: 'https://platform.openai.com/docs/api-reference/chat/create',
    thinking_hint: 'o 系列模型在 default_parameters 中设置 reasoning_effort（"minimal" / "low" / "medium" / "high"）',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: '采样温度（GPT 系列；o-系列不支持）' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样（o-系列不支持）' },
      { key: 'max_tokens', type: 'int', description: '最大生成 tokens（GPT-4/3.5 系列）' },
      { key: 'max_completion_tokens', type: 'int', description: 'o-系列 / gpt-4o / gpt-5 系列推荐' },
      { key: 'presence_penalty', type: 'number -2~2', description: '主题新颖度（o-系列不支持）' },
      { key: 'frequency_penalty', type: 'number -2~2', description: '重复惩罚（o-系列不支持）' },
      { key: 'seed', type: 'int', description: '确定性采样种子' },
      { key: 'reasoning_effort', type: 'enum: minimal/low/medium/high', description: 'o 系列推理强度（o1/o3/o4-mini 等）' },
      { key: 'response_format', type: 'object', description: '结构化输出格式约束' },
      { key: 'store', type: 'bool', description: '是否在 OpenAI 平台存储本次请求（默认 false）' },
      { key: 'n', type: 'int', description: '生成回复数量（通常为 1）' },
    ],
  },

  DeepSeek: {
    display_name: 'DeepSeek',
    base_url_default: 'https://api.deepseek.com',
    api_key_env_default: 'DEEPSEEK_API_KEY',
    supports_reasoning_default: true,
    default_parameters_example: {
      temperature: 1.0,
      top_p: 1.0,
      max_tokens: 8192,
    },
    provider_extra_example: {},
    thinking_provider_extra_example: { thinking: { type: 'enabled', budget_tokens: 8000 } },
    docs_url: 'https://api-docs.deepseek.com/zh-cn/api/create-chat-completion',
    thinking_hint: 'V4 起（deepseek-v4-flash / deepseek-v4-pro）统一在 provider_extra 中设置 thinking: { type: "enabled", budget_tokens: N }；旧版 deepseek-reasoner 别名将于 2026-07-24 弃用',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: 'thinking 阶段不生效；推荐 0.0（代码/数学）或 1.0（通用对话）' },
      { key: 'top_p', type: 'number 0-1', description: 'thinking 阶段不生效；与 temperature 二选一调整' },
      { key: 'max_tokens', type: 'int 1-393216', description: '最大生成 tokens（含 thinking tokens），V4 最大支持 384K' },
      { key: 'presence_penalty', type: 'number -2~2', description: '主题新颖度惩罚' },
      { key: 'frequency_penalty', type: 'number -2~2', description: '重复惩罚' },
      { key: 'stop', type: 'string | array', description: '停止序列（最多 16 个）' },
      { key: 'thinking', type: 'object {type: "enabled"|"disabled", budget_tokens?: int}', description: 'V4 思考模式开关，budget_tokens 控制思考预算（置于 provider_extra）' },
    ],
  },

  Alibaba: {
    display_name: 'Alibaba Qwen / DashScope',
    base_url_default: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    api_key_env_default: 'DASHSCOPE_API_KEY',
    supports_reasoning_default: true,
    default_parameters_example: {
      temperature: 0.7,
      top_p: 0.8,
      max_tokens: 2000,
    },
    provider_extra_example: {
      incremental_output: true,
    },
    thinking_provider_extra_example: { enable_thinking: true, thinking_budget: 8192, incremental_output: true },
    docs_url: 'https://help.aliyun.com/zh/model-studio/qwen-api-reference/',
    thinking_hint: '在 provider_extra 中设置 enable_thinking: true，thinking_budget: 8192（仅 Qwen-Plus/Qwen-Max/QwQ 等 thinking 版本）',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: '采样温度（thinking 模式下 thinking 阶段不受影响）' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样（与 temperature 二选一）' },
      { key: 'max_tokens', type: 'int', description: '最大生成 tokens（含思考 tokens）' },
      { key: 'seed', type: 'int', description: '随机种子（相同 seed+参数可复现结果）' },
      { key: 'enable_thinking', type: 'bool', description: '启用思考模式（仅 thinking 系列模型，置于 provider_extra）' },
      { key: 'thinking_budget', type: 'int 1024-81920', description: '思考阶段 token 预算上限（置于 provider_extra）' },
      { key: 'incremental_output', type: 'bool', description: '流式增量返回（置于 provider_extra，默认 false）' },
      { key: 'enable_search', type: 'bool', description: '启用联网搜索（置于 provider_extra）' },
      { key: 'response_format', type: 'object {type: "json_object"}', description: '结构化 JSON 输出' },
    ],
  },

  Bytedance: {
    display_name: 'ByteDance Doubao (Volcengine)',
    base_url_default: 'https://ark.cn-beijing.volces.com/api/v3',
    api_key_env_default: 'BYTEDANCE_API_KEY',
    supports_reasoning_default: true,
    default_parameters_example: {
      temperature: 1.0,
      top_p: 0.7,
      max_tokens: 4096,
    },
    provider_extra_example: {},
    thinking_provider_extra_example: { thinking: { type: 'enabled' } },
    docs_url: 'https://www.volcengine.com/docs/82379/1494384',
    thinking_hint: '在 provider_extra 中设置 thinking: { type: "auto" }，可选值 enabled / disabled / auto（仅支持 thinking 的豆包模型）',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: '采样温度（thinking 开启时 thinking 阶段不受影响）' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样' },
      { key: 'max_tokens', type: 'int', description: '最大生成 tokens' },
      { key: 'presence_penalty', type: 'number -2~2', description: '主题新颖度惩罚' },
      { key: 'frequency_penalty', type: 'number -2~2', description: '重复惩罚' },
      { key: 'stop', type: 'string | array', description: '停止序列' },
      { key: 'thinking', type: 'object {type: "enabled"|"disabled"|"auto"}', description: 'thinking 模式开关（置于 provider_extra）' },
      { key: 'context_length_exceeded_behavior', type: 'enum: truncate/error', description: '超出上下文长度时的处理策略（置于 provider_extra）' },
    ],
  },

  ZhipuAI: {
    display_name: 'ZhipuAI GLM (BigModel / Z.AI)',
    base_url_default: 'https://open.bigmodel.cn/api/paas/v4',
    api_key_env_default: 'ZHIPUAI_API_KEY',
    supports_reasoning_default: true,
    default_parameters_example: {
      temperature: 1.0,
      top_p: 0.95,
      max_tokens: 4096,
    },
    provider_extra_example: {},
    thinking_provider_extra_example: { thinking: { type: 'enabled' } },
    docs_url: 'https://docs.bigmodel.cn/cn/guide/develop/openai/introduction',
    thinking_hint: '在 provider_extra 中设置 thinking: { type: "enabled" }，可选值 enabled / disabled（GLM-4.7 / GLM-5 / GLM-5.1 均支持思考模式）',
    known_fields: [
      { key: 'temperature', type: 'number 0-1', description: '采样温度（ZhipuAI 范围 0-1，不同于 OpenAI）' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样' },
      { key: 'max_tokens', type: 'int 1-131072', description: '最大生成 tokens，GLM-4.7/5/5.1 最大支持 128K' },
      { key: 'stop', type: 'string | array', description: '停止序列（最多 4 个）' },
      { key: 'thinking', type: 'object {type: "enabled"|"disabled"}', description: 'thinking 模式开关（置于 provider_extra，GLM-4.7 / GLM-5 / GLM-5.1）' },
      { key: 'request_id', type: 'string', description: '自定义请求 ID，用于幂等或追踪' },
      { key: 'user_id', type: 'string', description: '终端用户唯一 ID，用于风控' },
    ],
  },

  Custom: {
    display_name: '自定义 (OpenAI 兼容)',
    base_url_default: '',
    api_key_env_default: '',
    supports_reasoning_default: false,
    default_parameters_example: {},
    provider_extra_example: {},
    thinking_provider_extra_example: {},
    docs_url: '',
    known_fields: [],
  },
}

/** 可选的 provider 列表（用于下拉框） */
export const PROVIDER_KEYS: string[] = Object.keys(PROVIDER_EXAMPLES)

/** 获取示例；找不到返回 Custom 兜底 */
export function getProviderExample(provider: string): ProviderExample {
  return PROVIDER_EXAMPLES[provider] || PROVIDER_EXAMPLES.Custom
}
