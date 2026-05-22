/**
 * 向量数据库供应商的参数示例与文档链接。
 * 参数格式为数组（连接参数定义），描述数据库连接所需的字段。
 */

export interface VectorDbFieldHint {
  key: string
  type: string
  description: string
  required?: boolean
}

export interface VectorDbProviderExample {
  display_name: string
  db_name_example: string
  is_local_default: boolean
  docs_url: string
  parameters_example: Array<Record<string, unknown>>
  known_fields: VectorDbFieldHint[]
}

export const VECTOR_DB_PROVIDER_EXAMPLES: Record<string, VectorDbProviderExample> = {
  milvus: {
    display_name: 'Milvus',
    db_name_example: 'milvus',
    is_local_default: true,
    docs_url: 'https://milvus.io/docs/manage_connection.md',
    parameters_example: [
      { key: 'host', type: 'string', default: 'localhost', description: 'Milvus 服务主机地址', required: true },
      { key: 'port', type: 'int', default: 19530, description: 'Milvus 服务端口', required: true },
      { key: 'secure', type: 'bool', default: false, description: '是否启用 TLS/SSL 连接' },
      { key: 'token', type: 'string', default: '', description: '认证 token（Zilliz Cloud 需要）' },
      { key: 'db_name', type: 'string', default: 'default', description: '数据库名称（Milvus 2.x 多租户）' },
      { key: 'timeout', type: 'int', default: 30, description: '连接超时时间（秒）' },
    ],
    known_fields: [
      { key: 'host', type: 'string', description: '服务主机地址', required: true },
      { key: 'port', type: 'int', description: '服务端口（默认 19530）', required: true },
      { key: 'secure', type: 'bool', description: '是否启用 TLS/SSL' },
      { key: 'token', type: 'string', description: '认证 token，Zilliz Cloud 等托管服务需要' },
      { key: 'db_name', type: 'string', description: '数据库名，默认为 default' },
      { key: 'timeout', type: 'int', description: '连接超时时间（秒）' },
    ],
  },

  chroma: {
    display_name: 'Chroma',
    db_name_example: 'chroma',
    is_local_default: true,
    docs_url: 'https://docs.trychroma.com/docs/run-chroma/python-http-client',
    parameters_example: [
      { key: 'host', type: 'string', default: 'localhost', description: 'Chroma 服务主机地址', required: true },
      { key: 'port', type: 'int', default: 8000, description: 'Chroma HTTP 服务端口', required: true },
      { key: 'ssl', type: 'bool', default: false, description: '是否使用 HTTPS 连接' },
      { key: 'headers', type: 'object', default: {}, description: '自定义 HTTP 请求头（如 Authorization）' },
      { key: 'tenant', type: 'string', default: 'default_tenant', description: 'Chroma 租户名称' },
      { key: 'database', type: 'string', default: 'default_database', description: 'Chroma 数据库名称' },
    ],
    known_fields: [
      { key: 'host', type: 'string', description: '服务主机地址', required: true },
      { key: 'port', type: 'int', description: 'HTTP 服务端口（默认 8000）', required: true },
      { key: 'ssl', type: 'bool', description: '是否使用 HTTPS' },
      { key: 'headers', type: 'object', description: '自定义请求头，如 Authorization' },
      { key: 'tenant', type: 'string', description: 'Chroma 租户，默认 default_tenant' },
      { key: 'database', type: 'string', description: 'Chroma 数据库，默认 default_database' },
    ],
  },

  dashvector: {
    display_name: 'DashVector (阿里云)',
    db_name_example: 'dashvector',
    is_local_default: false,
    docs_url: 'https://help.aliyun.com/zh/dashvector/developer-reference/api-reference',
    parameters_example: [
      { key: 'api_key', type: 'string', default: '', description: 'DashVector API Key（建议通过环境变量注入）', required: true },
      { key: 'endpoint', type: 'string', default: '', description: 'DashVector Cluster Endpoint', required: true },
      { key: 'timeout', type: 'int', default: 30, description: '请求超时时间（秒）' },
    ],
    known_fields: [
      { key: 'api_key', type: 'string', description: 'DashVector API Key', required: true },
      { key: 'endpoint', type: 'string', description: 'Cluster Endpoint，格式类似 vrs-xxx.dashvector.cn-hangzhou.aliyuncs.com', required: true },
      { key: 'timeout', type: 'int', description: '请求超时（秒），默认 30' },
    ],
  },

  qdrant: {
    display_name: 'Qdrant',
    db_name_example: 'qdrant',
    is_local_default: true,
    docs_url: 'https://qdrant.tech/documentation/interfaces/#python-client',
    parameters_example: [
      { key: 'host', type: 'string', default: 'localhost', description: 'Qdrant 服务主机地址', required: true },
      { key: 'port', type: 'int', default: 6333, description: 'Qdrant REST API 端口', required: true },
      { key: 'grpc_port', type: 'int', default: 6334, description: 'Qdrant gRPC 端口' },
      { key: 'api_key', type: 'string', default: null, description: 'API Key（Qdrant Cloud 需要）' },
      { key: 'https', type: 'bool', default: false, description: '是否使用 HTTPS' },
      { key: 'timeout', type: 'int', default: 30, description: '请求超时时间（秒）' },
    ],
    known_fields: [
      { key: 'host', type: 'string', description: '服务主机地址', required: true },
      { key: 'port', type: 'int', description: 'REST API 端口（默认 6333）', required: true },
      { key: 'grpc_port', type: 'int', description: 'gRPC 端口（默认 6334）' },
      { key: 'api_key', type: 'string | null', description: 'API Key，Qdrant Cloud 认证使用' },
      { key: 'https', type: 'bool', description: '是否使用 HTTPS 连接' },
    ],
  },
}

export const VECTOR_DB_PROVIDER_KEYS: string[] = Object.keys(VECTOR_DB_PROVIDER_EXAMPLES)

export function getVectorDbProviderExample(provider: string): VectorDbProviderExample {
  const key = Object.keys(VECTOR_DB_PROVIDER_EXAMPLES).find(
    (k) => k.toLowerCase() === provider.toLowerCase()
  )
  return (key ? VECTOR_DB_PROVIDER_EXAMPLES[key] : null) ?? {
    display_name: provider || 'Custom',
    db_name_example: '',
    is_local_default: true,
    docs_url: '',
    parameters_example: [],
    known_fields: [],
  }
}
