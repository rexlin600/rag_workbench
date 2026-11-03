import { Navigate, Outlet } from 'react-router'
import { useWorkerFeatures, type WorkerFeatureKey } from '@/app/layout/useWorkerFeatures'

/**
 * Worker 特性路由守卫：依赖的后台 worker 未运行时，深链重定向回知识问答
 * （与 SideNav / ⌘K 的隐藏口径配套，入口隐藏 + 路由兜底两层）。
 * 首次探测未返回前不渲染任何内容，避免「误跳走再跳回」的深链闪烁。
 */
export function RequireWorkerFeature({ feature }: { feature: WorkerFeatureKey }) {
  const { features, ready } = useWorkerFeatures()
  if (!ready) return null
  if (!features[feature]) return <Navigate to="/workbench/chat" replace />
  return <Outlet />
}
