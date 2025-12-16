/**
 * 验证工具函数
 */

/**
 * 验证文件类型
 * @param {File} file - 文件对象
 * @param {string[]} allowedTypes - 允许的文件类型
 * @returns {boolean} 是否有效
 */
export const validateFileType = (file, allowedTypes) => {
  if (!allowedTypes || allowedTypes.length === 0) return true;
  const fileExtension = '.' + file.name.split('.').pop().toLowerCase();
  return allowedTypes.some(type => 
    fileExtension === type.toLowerCase() || 
    file.type === type
  );
};

/**
 * 验证文件大小
 * @param {File} file - 文件对象
 * @param {number} maxSize - 最大文件大小（字节）
 * @returns {boolean} 是否有效
 */
export const validateFileSize = (file, maxSize) => {
  return file.size <= maxSize;
};

