import type { PaginationResponse } from '@/types/common'

export interface ListPayload<T> {
  items: T[]
  pagination?: PaginationResponse
}

export interface ListResponse<T> {
  success: boolean
  message?: string
  data: ListPayload<T>
}

type RawListPayload<T> = T[] | ListPayload<T> | null | undefined

export interface RawListResponse<T> {
  success: boolean
  message?: string
  data: RawListPayload<T>
}

export function normalizeListResponse<T>(res: any): ListResponse<T> {
  // 1. 如果 res 本身就是数组
  if (Array.isArray(res)) {
    return {
      success: true,
      data: { items: res }
    }
  }

  // 2. 如果 res 是标准格式 { success, data: [...] }
  if (res && res.success !== undefined && Array.isArray(res.data)) {
    return {
      success: !!res.success,
      message: res.message,
      data: { items: res.data }
    }
  }

  // 3. 如果 res 是分页格式 { success, data: { items: [...] } }
  if (res && res.success !== undefined && res.data && Array.isArray(res.data.items)) {
    return {
      success: !!res.success,
      message: res.message,
      data: { 
        items: res.data.items,
        pagination: res.data.pagination
      }
    }
  }

  // 4. 兜底处理
  return {
    success: res?.success ?? false,
    message: res?.message,
    data: { 
      items: res?.data?.items ?? (Array.isArray(res?.data) ? res.data : []),
      pagination: res?.data?.pagination
    }
  }
}
