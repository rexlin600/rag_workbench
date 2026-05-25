/**
 * 颜色工具函数
 * 为标签、徽章等元素提供一致的颜色样式
 */

/**
 * 根据字符串的哈希值获取颜色类
 * @param str 输入字符串
 * @returns Tailwind CSS 颜色类
 */
export function getColorClass(str: string): string {
  const colors = [
    'bg-blue-100 text-blue-800',
    'bg-green-100 text-green-800',
    'bg-purple-100 text-purple-800',
    'bg-pink-100 text-pink-800',
    'bg-indigo-100 text-indigo-800',
    'bg-yellow-100 text-yellow-800',
    'bg-red-100 text-red-800',
    'bg-teal-100 text-teal-800',
    'bg-orange-100 text-orange-800',
    'bg-cyan-100 text-cyan-800',
  ]

  // 计算字符串的哈希值
  let hash = 0
  for (let i = 0; i < str.length; i++) {
    hash = str.charCodeAt(i) + ((hash << 5) - hash)
  }

  // 使用哈希值选择颜色（确保结果是正数）
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

/**
 * 根据提供商名称获取颜色类
 * 使用供应商官方品牌色
 * @param provider 提供商名称
 * @returns Tailwind CSS 颜色类
 */
export function getProviderColorClass(provider: string): string {
  if (!provider) return 'bg-gray-100 text-gray-800'

  const providerLower = provider.toLowerCase()

  // 阿里云 - 橙色 (#FF6A00)
  if (providerLower.includes('alibaba') ||
      providerLower.includes('aliyun') ||
      providerLower.includes('dashscope') ||
      providerLower.includes('alibaba_cloud')) {
    return 'bg-orange-100 text-orange-800 border-orange-200'
  }

  // 智谱 AI - 蓝色 (#3B82F6)
  if (providerLower.includes('zhipuai') ||
      providerLower.includes('zhipu') ||
      providerLower.includes('zhipu_ai') ||
      providerLower.includes('bigmodel') ||
      providerLower.includes('z.ai')) {
    return 'bg-blue-100 text-blue-800 border-blue-200'
  }

  // 字节跳动 - 靛青色 (#6366F1)
  if (providerLower.includes('bytedance') ||
      providerLower.includes('byte_dance') ||
      providerLower.includes('volcengine') ||
      providerLower.includes('doubao')) {
    return 'bg-indigo-100 text-indigo-800 border-indigo-200'
  }

  // 深度思考 - 深蓝色 (#1E3A8A)
  if (providerLower.includes('deepseek') ||
      providerLower.includes('deep_seek')) {
    return 'bg-blue-200 text-blue-900 border-blue-300'
  }

  // HuggingFace - 姜黄色 (#FCD34D)
  if (providerLower.includes('huggingface') ||
      providerLower.includes('hugging_face') ||
      providerLower.includes('hf')) {
    return 'bg-amber-100 text-amber-800 border-amber-200'
  }

  // OpenAI - 绿色 (#10A37F)
  if (providerLower.includes('openai') ||
      providerLower.includes('open_ai')) {
    return 'bg-emerald-100 text-emerald-800 border-emerald-200'
  }

  // 百度 - 红色 (#2932E1)
  if (providerLower.includes('baidu') ||
      providerLower.includes('ernie') ||
      providerLower.includes('wenxin')) {
    return 'bg-red-100 text-red-800 border-red-200'
  }

  // 腾讯 - 蓝色 (#0052D9)
  if (providerLower.includes('tencent') ||
      providerLower.includes('hunyuan')) {
    return 'bg-blue-100 text-blue-800 border-blue-200'
  }

  // 向量数据库供应商
  // Milvus - 紫色
  if (providerLower.includes('milvus')) {
    return 'bg-purple-100 text-purple-800 border-purple-200'
  }

  // Zilliz - 蓝紫色
  if (providerLower.includes('zilliz')) {
    return 'bg-violet-100 text-violet-800 border-violet-200'
  }

  // Pinecone - 松绿色
  if (providerLower.includes('pinecone')) {
    return 'bg-teal-100 text-teal-800 border-teal-200'
  }

  // Weaviate - 粉橙色
  if (providerLower.includes('weaviate')) {
    return 'bg-rose-100 text-rose-800 border-rose-200'
  }

  // Qdrant - 红色
  if (providerLower.includes('qdrant')) {
    return 'bg-red-100 text-red-800 border-red-200'
  }

  // Chroma - 青色
  if (providerLower.includes('chroma')) {
    return 'bg-cyan-100 text-cyan-800 border-cyan-200'
  }

  // DashVector - 深蓝色
  if (providerLower.includes('dashvector') ||
      providerLower.includes('dash_vector')) {
    return 'bg-blue-200 text-blue-900 border-blue-300'
  }

  // pgvector - 象牙色
  if (providerLower.includes('pgvector') ||
      providerLower.includes('pg_vector') ||
      providerLower.includes('postgresql')) {
    return 'bg-stone-100 text-stone-800 border-stone-200'
  }

  // Elasticsearch - 黄色
  if (providerLower.includes('elasticsearch') ||
      providerLower.includes('elastic')) {
    return 'bg-yellow-100 text-yellow-800 border-yellow-200'
  }

  // 默认颜色 - 使用哈希值
  return getColorClass(provider)
}

/**
 * 根据名称获取颜色类
 * @param name 名称
 * @returns Tailwind CSS 颜色类
 */
export function getNameColorClass(name: string): string {
  return getColorClass(name)
}

/**
 * 根据模型名称获取颜色类
 * @param modelName 模型名称
 * @returns Tailwind CSS 颜色类
 */
export function getModelNameColorClass(modelName: string): string {
  return getColorClass(modelName)
}
