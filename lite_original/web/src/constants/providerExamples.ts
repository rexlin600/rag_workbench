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
  /** 一键填入：厂商私有参数示例 JSON */
  provider_extra_example: Record<string, unknown>
  /** 官方文档链接 */
  docs_url: string
  /** known_fields hint：JsonEditor 旁的"该厂商常见字段"提示列表 */
  known_fields: ProviderFieldHint[]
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
    docs_url: 'https://platform.openai.com/docs/api-reference/chat/create',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: '采样温度（GPT 系列；o-系列不支持）' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样（o-系列不支持）' },
      { key: 'max_tokens', type: 'int', description: '最大生成 tokens（GPT 系列）' },
      { key: 'max_completion_tokens', type: 'int', description: 'o-系列 / gpt-5 系列专用' },
      { key: 'presence_penalty', type: 'number -2~2', description: '主题新颖度（o-系列不支持）' },
      { key: 'frequency_penalty', type: 'number -2~2', description: '重复惩罚（o-系列不支持）' },
      { key: 'seed', type: 'int', description: '确定性采样种子' },
      { key: 'reasoning_effort', type: 'enum: minimal/low/medium/high', description: 'o-系列推理强度' },
      { key: 'response_format', type: 'object', description: '结构化输出格式约束' },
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
    docs_url: 'https://api-docs.deepseek.com/zh-cn/api/create-chat-completion',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: 'reasoner 模型 thinking 阶段不生效' },
      { key: 'top_p', type: 'number 0-1', description: 'reasoner 模型 thinking 阶段不生效' },
      { key: 'max_tokens', type: 'int 1-8192', description: '最大生成 tokens' },
      { key: 'presence_penalty', type: 'number -2~2', description: '' },
      { key: 'frequency_penalty', type: 'number -2~2', description: '' },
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
      enable_thinking: true,
      thinking_budget: 8192,
      incremental_output: true,
    },
    docs_url: 'https://help.aliyun.com/zh/model-studio/qwen-api-reference/',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: '采样温度' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样' },
      { key: 'max_tokens', type: 'int', description: '最大生成 tokens' },
      { key: 'seed', type: 'int', description: '随机种子' },
      { key: 'enable_thinking', type: 'bool', description: '启用思考模式（仅 thinking 模型）' },
      { key: 'thinking_budget', type: 'int 1024-81920', description: '思考阶段 token 上限' },
      { key: 'incremental_output', type: 'bool', description: '流式增量返回' },
      { key: 'enable_search', type: 'bool', description: '启用联网搜索' },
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
    provider_extra_example: {
      thinking: { type: 'auto' },
    },
    docs_url: 'https://www.volcengine.com/docs/82379/1494384',
    known_fields: [
      { key: 'temperature', type: 'number 0-2', description: '采样温度' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样' },
      { key: 'max_tokens', type: 'int', description: '最大生成 tokens' },
      { key: 'presence_penalty', type: 'number -2~2', description: '' },
      { key: 'frequency_penalty', type: 'number -2~2', description: '' },
      { key: 'thinking', type: 'object {type: enabled|disabled|auto}', description: 'thinking 模式开关' },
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
      max_tokens: 1024,
    },
    provider_extra_example: {
      thinking: { type: 'enabled' },
    },
    docs_url: 'https://docs.bigmodel.cn/cn/guide/develop/openai/introduction',
    known_fields: [
      { key: 'temperature', type: 'number 0-1', description: '采样温度' },
      { key: 'top_p', type: 'number 0-1', description: 'nucleus 采样' },
      { key: 'max_tokens', type: 'int', description: '最大生成 tokens' },
      { key: 'thinking', type: 'object {type: enabled|disabled}', description: 'thinking 模式开关' },
      { key: 'request_id', type: 'string', description: '自定义请求 ID' },
    ],
  },

  Custom: {
    display_name: '自定义 (OpenAI 兼容)',
    base_url_default: '',
    api_key_env_default: '',
    supports_reasoning_default: false,
    default_parameters_example: {},
    provider_extra_example: {},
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
