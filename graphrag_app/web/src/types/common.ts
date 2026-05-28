/**
 * 通用类型定义
 */

export interface PaginationParams {
  page: number
  page_size: number
}

export interface PaginationResponse {
  page: number
  page_size: number
  total: number
  total_pages: number
}

// 通用参数类型
export type ParameterRecord = Record<string, unknown>

// 通用 JSON 对象类型
export type JsonObject = Record<string, unknown>

// 通用数组类型
export type JsonArray = unknown[]

// 通用值类型
export type JsonValue = string | number | boolean | null | JsonObject | JsonArray
