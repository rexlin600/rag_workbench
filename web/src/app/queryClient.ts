import { QueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { AxiosError } from 'axios'

/** 从 AxiosError 提取统一错误体 {code,message,detail,trace_id}。 */
function extractErrorBody(error: unknown): {
  code?: string
  message?: string
  trace_id?: string
  detail?: unknown
} {
  const axiosErr = error as AxiosError<{
    message?: string
    code?: string
    trace_id?: string
    detail?: unknown
  }>
  const body = axiosErr?.response?.data
  if (body?.message) return body
  return { message: axiosErr?.message || (error as Error)?.message }
}

/**
 * 校验失败（validation_error）时把字段级 detail 摘要进 toast：
 * 只给「请求参数校验失败 + trace_id」无法定位是哪个字段被拒。
 * pydantic detail 形如 [{loc: ["body","answer_config"], msg: "Extra inputs..."}]。
 */
function summarizeValidationDetail(detail: unknown): string | undefined {
  if (!Array.isArray(detail) || detail.length === 0) return undefined
  const parts = detail
    .slice(0, 3)
    .map((item) => {
      const loc = Array.isArray(item?.loc) ? (item.loc as unknown[]) : []
      const field = loc.filter((seg) => seg !== 'body' && seg !== 'path').join('.')
      const msg = typeof item?.msg === 'string' ? item.msg : ''
      return field ? `${field}: ${msg}` : msg
    })
    .filter(Boolean)
  const summary = parts.join('；')
  if (!summary) return undefined
  return detail.length > 3 ? `${summary}（等 ${detail.length} 处）` : summary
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
        const detailSummary =
          body.code === 'validation_error'
            ? summarizeValidationDetail(body.detail)
            : undefined
        toast.error(body.message || '请求失败', {
          description:
            [detailSummary, body.trace_id ? `trace_id: ${body.trace_id}` : undefined]
              .filter(Boolean)
              .join(' · ') || undefined,
        })
      },
    },
  },
})
