/** 运行中行轮询：有活跃（排队/运行中）任务时按 1s→10s 指数退避刷新，全部静止时停轮询。
 *  返回值直接作为 useQuery 的 refetchInterval 使用。 */
import { useCallback, useRef } from 'react'

export const POLL_MIN_MS = 1000
export const POLL_MAX_MS = 10_000

/** 返回 refetchInterval 回调：hasActive(query) 判定当前数据里是否存在运行中的任务。 */
export function useBackoffPolling(hasActive: (data: unknown) => boolean) {
  const intervalRef = useRef(POLL_MIN_MS)
  return useCallback(
    (query: unknown): number | false => {
      const data = (query as { state?: { data?: unknown } })?.state?.data
      if (!hasActive(data)) {
        intervalRef.current = POLL_MIN_MS // 重置：下次出现活跃任务从 1s 起步
        return false
      }
      const cur = intervalRef.current
      intervalRef.current = Math.min(POLL_MAX_MS, Math.max(POLL_MIN_MS, Math.round(cur * 1.6)))
      return cur
    },
    [hasActive],
  )
}
