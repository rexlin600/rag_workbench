/**
 * 验证工具函数
 */

/**
 * 验证文件类型
 * @param file - 文件对象
 * @param allowedTypes - 允许的文件类型
 * @returns 是否有效
 */
export const validateFileType = (file: File, allowedTypes: string[]): boolean => {
  if (!allowedTypes || allowedTypes.length === 0) return true
  const fileExtension = '.' + file.name.split('.').pop()?.toLowerCase()
  return allowedTypes.some(
    (type) => fileExtension === type.toLowerCase() || file.type === type
  )
}

/**
 * 验证文件大小
 * @param file - 文件对象
 * @param maxSize - 最大文件大小（字节）
 * @returns 是否有效
 */
export const validateFileSize = (file: File, maxSize: number): boolean => {
  return file.size <= maxSize
}
