/**
 * Rerank 模型供应商的参数示例与文档链接。
 * 参数格式为数组（参数元数据定义），与 LLM 参数格式不同。
 */

export interface RerankFieldHint {
  key: string
  type: string
  description: string
}

export interface RerankProviderExample {
  display_name: string
  model_example: string
  base_url_default: string
  auth_type_default: string
  is_local_default: boolean
  docs_url: string
  parameters_example: Array<Record<string, unknown>>
  known_fields: RerankFieldHint[]
}

export const RERANK_PROVIDER_EXAMPLES: Record<string, RerankProviderExample> = {
  jina: {
    display_name: 'Jina AI',
    model_example: 'jina-reranker-v2-base-multilingual',
    base_url_default: 'https://api.jina.ai/v1',
    auth_type_default: 'bearer',
    is_local_default: false,
    docs_url: 'https://jina.ai/reranker/',
    parameters_example: [
      { key: 'top_n', type: 'int', default: 3, description: '返回排名最高的 N 个文档' },
      { key: 'return_documents', type: 'bool', default: true, description: '是否在结果中返回原始文档内容' },
    ],
    known_fields: [
      { key: 'top_n', type: 'int', description: '返回排名最高的 N 个文档（默认 3）' },
      { key: 'return_documents', type: 'bool', description: '是否在结果中返回原始文档内容' },
    ],
  },

  cohere: {
    display_name: 'Cohere',
    model_example: 'rerank-english-v3.0',
    base_url_default: 'https://api.cohere.com/v1',
    auth_type_default: 'bearer',
    is_local_default: false,
    docs_url: 'https://docs.cohere.com/reference/rerank',
    parameters_example: [
      { key: 'top_n', type: 'int', default: 3, description: '返回排名最高的 N 个文档' },
      { key: 'max_chunks_per_doc', type: 'int', default: null, description: '每篇文档最大分块数（null 则不限）' },
      { key: 'return_documents', type: 'bool', default: false, description: '是否在结果中返回原始文档内容' },
    ],
    known_fields: [
      { key: 'top_n', type: 'int', description: '返回排名最高的 N 个文档' },
      { key: 'max_chunks_per_doc', type: 'int | null', description: '每篇文档最大分块数，null 则不限' },
      { key: 'return_documents', type: 'bool', description: '是否在结果中返回原始文档' },
    ],
  },

  alibaba: {
    display_name: 'Alibaba DashScope',
    model_example: 'gte-rerank',
    base_url_default: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    auth_type_default: 'bearer',
    is_local_default: false,
    docs_url: 'https://help.aliyun.com/zh/model-studio/gte-reranker',
    parameters_example: [
      { key: 'top_n', type: 'int', default: 3, description: '返回排名最高的 N 个文档' },
      { key: 'return_documents', type: 'bool', default: false, description: '是否在结果中返回原始文档内容' },
    ],
    known_fields: [
      { key: 'top_n', type: 'int', description: '返回排名最高的 N 个文档' },
      { key: 'return_documents', type: 'bool', description: '是否返回原始文档内容' },
    ],
  },

  zhipuai: {
    display_name: 'ZhipuAI',
    model_example: 'reranker',
    base_url_default: 'https://open.bigmodel.cn/api/paas/v4',
    auth_type_default: 'bearer',
    is_local_default: false,
    docs_url: 'https://open.bigmodel.cn/dev/api',
    parameters_example: [
      { key: 'top_n', type: 'int', default: 3, description: '返回排名最高的 N 个文档' },
      { key: 'return_documents', type: 'bool', default: false, description: '是否在结果中返回原始文档内容' },
    ],
    known_fields: [
      { key: 'top_n', type: 'int', description: '返回排名最高的 N 个文档' },
      { key: 'return_documents', type: 'bool', description: '是否返回原始文档内容' },
    ],
  },

  local: {
    display_name: '本地模型 (HuggingFace)',
    model_example: 'BAAI/bge-reranker-v2-m3',
    base_url_default: 'http://localhost:8000/v1',
    auth_type_default: 'none',
    is_local_default: true,
    docs_url: 'https://huggingface.co/BAAI/bge-reranker-v2-m3',
    parameters_example: [
      { key: 'device', type: 'string', default: 'cpu', description: '推理设备，如 cpu / cuda / mps' },
      { key: 'batch_size', type: 'int', default: 32, description: '推理批大小' },
      { key: 'max_length', type: 'int', default: 512, description: '最大输入序列长度（tokens）' },
      { key: 'normalize', type: 'bool', default: true, description: '是否归一化输出分数' },
    ],
    known_fields: [
      { key: 'device', type: 'string', description: '推理设备：cpu / cuda / mps / cuda:0 等' },
      { key: 'batch_size', type: 'int', description: '批量推理大小，影响显存占用和速度' },
      { key: 'max_length', type: 'int', description: '最大序列长度（tokens），超出将被截断' },
      { key: 'normalize', type: 'bool', description: '是否将输出分数归一化到 0-1 区间' },
    ],
  },
}

export const RERANK_PROVIDER_KEYS: string[] = Object.keys(RERANK_PROVIDER_EXAMPLES)

export function getRerankProviderExample(provider: string): RerankProviderExample {
  const key = Object.keys(RERANK_PROVIDER_EXAMPLES).find(
    (k) => k.toLowerCase() === provider.toLowerCase()
  )
  return (key ? RERANK_PROVIDER_EXAMPLES[key] : null) ?? {
    display_name: provider || 'Custom',
    model_example: '',
    base_url_default: '',
    auth_type_default: 'bearer',
    is_local_default: false,
    docs_url: '',
    parameters_example: [],
    known_fields: [],
  }
}
