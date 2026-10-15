/** 从 react-query / axios 捕获的请求错误中提取可读信息：
 * 优先后端 ApiError.message（{code, message, detail, trace_id}），
 * 兜底 Axios 错误消息，最后落到调用方给的默认文案。 */
export function apiErrorMessage(error: unknown, fallback = '请求失败，请稍后重试'): string {
  if (error && typeof error === 'object') {
    const data = (error as { response?: { data?: { message?: unknown } } }).response?.data
    if (data && typeof data.message === 'string' && data.message) return data.message
    const msg = (error as { message?: unknown }).message
    if (typeof msg === 'string' && msg) return msg
  }
  return fallback
}
