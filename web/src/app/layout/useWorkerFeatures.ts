import { useQuery } from '@tanstack/react-query'
import axios from 'axios'

/** worker 存活探测结果：键与后端 GET /api/features 响应一一对应。 */
export type WorkerFeatureKey = 'eval_worker' | 'ingest_worker'

export interface WorkerFeatures {
  eval_worker: boolean
  ingest_worker: boolean
}

/** 探测未返回时的默认值：视为可用，避免首屏菜单闪烁与深链误跳。 */
export const DEFAULT_WORKER_FEATURES: WorkerFeatures = {
  eval_worker: true,
  ingest_worker: true,
}

async function fetchWorkerFeatures(): Promise<WorkerFeatures> {
  const { data } = await axios.get<WorkerFeatures>('/api/features')
  return data
}

/**
 * worker 存活探测：SideNav / ⌘K / 路由守卫共用同一个 Query 缓存
 * （30s 轮询 + 窗口聚焦重取——worker 启停后菜单自动出现/消失）。
 * `ready` 为 false 表示首次探测尚未返回，路由守卫据此避免深链误跳。
 */
export function useWorkerFeatures() {
  const query = useQuery({
    queryKey: ['worker-features'],
    queryFn: fetchWorkerFeatures,
    staleTime: 15_000,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  })
  return { features: query.data ?? DEFAULT_WORKER_FEATURES, ready: query.isSuccess }
}
