import { useEffect, useState } from 'react'

const POLL_MIN_MS = 1_000
const POLL_MAX_MS = 10_000
const POLL_FACTOR = 1.8

/**
 * 加工任务轮询节奏（域内约定）：
 * - 有活跃任务时 1s 起步指数退避，封顶 10s；
 * - `resetKey` 变化（如新任务 ID、切页）时重置回 1s；
 * - 页面隐藏（visibilitychange）暂停 —— 返回 false 关闭 react-query 的
 *   refetchInterval，重新可见后从当前节奏继续；
 * - 无活跃任务返回 false（不轮询）。
 *
 * 用法：`const interval = useJobPolling(hasActive, activeJobId)`
 * 然后 `useListPipelineJobs(params, { query: { refetchInterval: interval } })`。
 */
export function useJobPolling(active: boolean, resetKey?: string | number | null): number | false {
  const [delay, setDelay] = useState<number>(POLL_MIN_MS)
  const [visible, setVisible] = useState<boolean>(() =>
    typeof document === 'undefined' ? true : !document.hidden,
  )

  // visibilitychange：隐藏时暂停轮询
  useEffect(() => {
    const onVisibility = () => setVisible(!document.hidden)
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])

  // active 从 false→true 或 resetKey 变化 → 重置退避到 1s
  useEffect(() => {
    if (active) setDelay(POLL_MIN_MS)
  }, [active, resetKey])

  // 退避推进：仅在有活跃任务且页面可见时调度
  useEffect(() => {
    if (!active || !visible) return
    const timer = setTimeout(
      () => setDelay((d) => Math.min(Math.round(d * POLL_FACTOR), POLL_MAX_MS)),
      delay,
    )
    return () => clearTimeout(timer)
  }, [active, visible, delay])

  return active && visible ? delay : false
}
