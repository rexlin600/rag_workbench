import { QueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { AxiosError } from 'axios'

/** 从 AxiosError 提取统一错误体 {code,message,detail,trace_id}。 */
function extractErrorBody(error: unknown): { code?: string; message?: string; trace_id?: string } {
  const axiosErr = error as AxiosError<{ message?: string; code?: string; trace_id?: string }>
  const body = axiosErr?.response?.data
  if (body?.message) return body
  return { message: axiosErr?.message || (error as Error)?.message }
}

/**
 * 全局 Query 客户端（方案 A §5）：
 * - staleTime 30s · retry 2（4xx 不重试）
 * - 全局 onError → toast 展示统一错误体（可复制 trace_id）
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (failureCount, error) => {
        const status = (error as AxiosError)?.response?.status
        if (status !== undefined && status >= 400 && status < 500) return false
        return failureCount < 2
      },
      refetchOnWindowFocus: false,
    },
    mutations: {
      onError: (error) => {
        const body = extractErrorBody(error)
        toast.error(body.message || '请求失败', {
          description: body.trace_id ? `trace_id: ${body.trace_id}` : undefined,
        })
      },
    },
  },
})
