/**
 * 格式化工具函数
 */

/**
 * 格式化文件大小
 * @param bytes - 字节数
 * @returns 格式化后的文件大小
 */
export const formatFileSize = (bytes: number): string => {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 B'
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(k)), sizes.length - 1)
  return Math.round((bytes / Math.pow(k, i)) * 100) / 100 + ' ' + sizes[i]
}

/**
 * 格式化日期时间
 * @param dateString - ISO 日期字符串
 * @returns 格式化后的日期时间
 */
export const formatDateTime = (dateString: string | null | undefined): string => {
  if (!dateString) return '-'
  const date = new Date(dateString)
  if (!Number.isFinite(date.getTime())) return '-'
  return date.toLocaleString('zh-CN')
}

/**
 * JSON 语法高亮
 * @param json - JSON 对象或字符串
 * @returns 带有 HTML 标签的高亮 JSON 字符串
 */
export const syntaxHighlightJson = (json: any): string => {
  if (!json) return ''
  if (typeof json !== 'string') {
    json = JSON.stringify(json, null, 2)
  }
  
  // 转义 HTML 字符
  json = json.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  
  // 匹配 JSON 各种部分
  return json.replace(
    /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g,
    (match: string) => {
      let cls = 'text-orange-600' // number
      if (/^"/.test(match)) {
        if (/:$/.test(match)) {
          cls = 'text-blue-600' // key
        } else {
          cls = 'text-green-600' // string
        }
      } else if (/true|false/.test(match)) {
        cls = 'text-purple-600' // boolean
      } else if (/null/.test(match)) {
        cls = 'text-gray-400' // null
      }
      return `<span class="${cls}">${match}</span>`
    }
  )
}
