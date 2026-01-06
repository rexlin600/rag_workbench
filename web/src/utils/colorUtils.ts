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
 * @param provider 提供商名称
 * @returns Tailwind CSS 颜色类
 */
export function getProviderColorClass(provider: string): string {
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
