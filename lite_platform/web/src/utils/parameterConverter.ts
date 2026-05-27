/**
 * 参数转换工具
 * 用于将参数定义数组转换为参数字典，以及处理特殊类型转换
 */

import type { ParameterDefinition, ParameterValue } from '@/types/parameter'

/**
 * 从参数定义数组中提取默认值，构建参数字典
 */
export function extractDefaultValues(
  paramsArray: ParameterDefinition[]
): ParameterValue {
  const result: ParameterValue = {}

  paramsArray.forEach((param) => {
    if (!param.name) {
      return
    }

    const paramName = param.name

    // 如果是数组类型且 widget 为 'array'（动态数组），需要特殊处理
    if (param.type === 'array' && param.widget === 'array' && param.children) {
      // 动态数组：如果有默认值，使用默认值；否则初始化为空数组
      if (param.default !== undefined && Array.isArray(param.default)) {
        result[paramName] = param.default
      } else {
        // 如果没有默认值，至少提供一个空对象，以便用户可以添加项
        result[paramName] = [{}]
      }
    } else if (param.children && Array.isArray(param.children)) {
      // 如果是分组参数（group/object），递归处理 children
      const childrenDict = extractDefaultValues(param.children)
      if (Object.keys(childrenDict).length > 0) {
        result[paramName] = childrenDict
      }
    } else {
      // 普通参数，使用 default 值
      if (param.default !== undefined) {
        result[paramName] = param.default
      }
    }
  })

  return result
}

/**
 * 将参数字典转换为后端需要的格式
 * - 处理数组类型字段（从逗号分隔字符串转换为数组）
 * - 移除空值字段
 * - 处理嵌套参数
 */
export function convertParamsToBackendFormat(
  params: ParameterValue,
  paramDefinitions: ParameterDefinition[]
): ParameterValue {
  if (!params || !paramDefinitions) {
    return params || {}
  }

  const result: ParameterValue = { ...params }

  // 递归处理参数定义
  const processParam = (
    paramDef: ParameterDefinition,
    value: any,
    _parentKey?: string
  ): any => {
    const paramName = paramDef.name

    // 如果是数组类型且使用 textarea widget，需要转换
    const isArrayField =
      paramDef.type === 'array' ||
      paramDef.name === 'metadata_columns' ||
      paramDef.name === 'fieldnames'

    if (
      isArrayField &&
      paramDef.widget === 'textarea' &&
      typeof value === 'string'
    ) {
      // 如果值为空字符串、null 或 undefined，返回 null（允许为空）
      if (!value || !value.trim()) {
        return null
      }
      // 将逗号分隔的字符串转换为数组，并去除空白
      const array = value
        .split(',')
        .map((item: string) => item.trim())
        .filter((item: string) => item.length > 0)
      // 如果转换后为空数组，返回 null（允许为空）
      return array.length > 0 ? array : null
    }

    // 如果是分组参数，递归处理 children
    if (
      (paramDef.widget === 'group' || paramDef.type === 'object') &&
      paramDef.children &&
      value &&
      typeof value === 'object' &&
      !Array.isArray(value)
    ) {
      const nestedResult: ParameterValue = {}
      paramDef.children.forEach((childDef) => {
        if (value[childDef.name] !== undefined) {
          const processedValue = processParam(
            childDef,
            value[childDef.name],
            paramName
          )
          // 只添加非 null 和非 undefined 的值（允许为空，不传递）
          if (processedValue !== null && processedValue !== undefined) {
            nestedResult[childDef.name] = processedValue
          }
        }
      })
      // 如果嵌套结果为空对象，返回空对象（保持结构）
      return nestedResult
    }

    // 如果是对象数组类型（如 headers_to_split_on），需要递归处理每个数组项
    if (
      paramDef.type === 'array' &&
      paramDef.widget === 'array' &&
      paramDef.children &&
      Array.isArray(value)
    ) {
      return value.map((item: any) => {
        if (item && typeof item === 'object' && !Array.isArray(item)) {
          const processedItem: ParameterValue = {}
          paramDef.children!.forEach((childDef: ParameterDefinition) => {
            if (item[childDef.name] !== undefined) {
              const processedValue = processParam(
                childDef,
                item[childDef.name],
                paramName
              )
              if (processedValue !== null && processedValue !== undefined) {
                processedItem[childDef.name] = processedValue
              }
            }
          })
          return processedItem
        }
        return item
      })
    }

    return value
  }

  // 处理所有参数
  paramDefinitions.forEach((paramDef) => {
    if (result[paramDef.name] !== undefined) {
      result[paramDef.name] = processParam(paramDef, result[paramDef.name])
    }
  })

  // 移除值为 null 或 undefined 的字段
  const cleanedResult: ParameterValue = {}
  Object.entries(result).forEach(([key, value]) => {
    if (value !== null && value !== undefined) {
      // 如果是对象，检查是否为空对象
      if (typeof value === 'object' && !Array.isArray(value)) {
        if (Object.keys(value).length > 0) {
          cleanedResult[key] = value
        }
      } else {
        cleanedResult[key] = value
      }
    }
  })

  return cleanedResult
}

/**
 * 验证参数值是否符合参数定义的要求
 */
export function validateParameterValue(
  paramDef: ParameterDefinition,
  value: any
): { valid: boolean; message?: string } {
  // 必填验证
  if (paramDef.required && (value === null || value === undefined || value === '')) {
    return {
      valid: false,
      message: `${paramDef.label || paramDef.name} 是必填项`,
    }
  }

  // 类型验证
  if (value !== null && value !== undefined && value !== '') {
    switch (paramDef.type) {
      case 'number':
        // 处理字符串数字的情况（HTML input type="number" 返回的是字符串）
        let numValue: number
        if (typeof value === 'string') {
          // 空字符串或只包含空白字符，跳过验证（由必填验证处理）
          if (value.trim() === '') {
            return { valid: true }
          }
          numValue = Number(value)
        } else if (typeof value === 'number') {
          numValue = value
        } else {
          return {
            valid: false,
            message: `${paramDef.label || paramDef.name} 必须是数字`,
          }
        }
        
        // 检查是否为有效有限数字（isNaN 无法捕获 Infinity）
        if (!Number.isFinite(numValue)) {
          return {
            valid: false,
            message: `${paramDef.label || paramDef.name} 必须是数字`,
          }
        }
        
        // 范围验证
        if (paramDef.min !== undefined && numValue < paramDef.min) {
          return {
            valid: false,
            message: `${paramDef.label || paramDef.name} 不能小于 ${paramDef.min}`,
          }
        }
        if (paramDef.max !== undefined && numValue > paramDef.max) {
          return {
            valid: false,
            message: `${paramDef.label || paramDef.name} 不能大于 ${paramDef.max}`,
          }
        }
        break
      case 'boolean':
        if (typeof value !== 'boolean') {
          return {
            valid: false,
            message: `${paramDef.label || paramDef.name} 必须是布尔值`,
          }
        }
        break
      case 'array':
        if (!Array.isArray(value)) {
          return {
            valid: false,
            message: `${paramDef.label || paramDef.name} 必须是数组`,
          }
        }
        break
      case 'object':
        if (typeof value !== 'object' || Array.isArray(value)) {
          return {
            valid: false,
            message: `${paramDef.label || paramDef.name} 必须是对象`,
          }
        }
        break
    }

    // 正则表达式验证
    if (
      paramDef.validation?.pattern &&
      typeof value === 'string'
    ) {
      const regex = new RegExp(paramDef.validation.pattern)
      if (!regex.test(value)) {
        return {
          valid: false,
          message:
            paramDef.validation.message ||
            `${paramDef.label || paramDef.name} 格式不正确`,
        }
      }
    }
  }

  return { valid: true }
}
