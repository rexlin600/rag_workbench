import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { CircleHelp, Database, Moon, Network, RefreshCw, Sun } from 'lucide-react'
import { useGetSystemMiddleware, useGetSystemServices } from '@/api/generated/system/system'
import { useTheme } from '@/app/layout/ThemeProvider'
import { EventLog } from '@/features/system/components/EventLog'
import { ServiceCard } from '@/features/system/components/ServiceCard'
import { TopologyDiagram } from '@/features/system/components/TopologyDiagram'
import '@/features/system/styles.css'

const POLL_MS = 10_000

/** 服务拓扑（/system）：中间件监控 · 服务拓扑 · 近期事件。 */
export function Component() {
  const { theme, toggle } = useTheme()
  const queryClient = useQueryClient()

  const mwQuery = useGetSystemMiddleware({ query: { refetchInterval: POLL_MS } })
  const svcQuery = useGetSystemServices({ query: { refetchInterval: POLL_MS } })

  const middlewares = mwQuery.data?.data ?? []
  const services = svcQuery.data?.data ?? []
  const refreshing = mwQuery.isFetching || svcQuery.isFetching

  const onRefresh = async () => {
    try {
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/system'] })
      toast.success('已刷新', {
        description: `中间件 / 拓扑 / 事件时间线已更新（${new Date().toLocaleTimeString('zh-CN', { hour12: false })}）`,
      })
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  return (
    <div className="app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>系统配置</span>
              <span>/</span>
              <span>服务拓扑</span>
            </div>
            <h1>服务拓扑</h1>
          </div>
          <div className="actions">
            <button className="btn" onClick={onRefresh}>
              <RefreshCw className={`ic${refreshing ? ' ic-spin' : ''}`} aria-hidden />
              刷新
            </button>
            <button
              className="btn ghost icon"
              title="健康检查说明"
              onClick={() =>
                toast.info('健康检查口径', {
                  description: '/healthz 每 10s 采样；CPU / 内存为心跳携带的容器运行时指标。',
                })
              }
            >
              <CircleHelp className="ic" aria-hidden />
            </button>
            <button className="btn ghost icon" title="切换 Light / Dark（⌘⇧L）" onClick={toggle}>
              {theme === 'dark' ? <Sun className="ic" aria-hidden /> : <Moon className="ic" aria-hidden />}
            </button>
          </div>
        </div>
      </header>

      <div className="content">
        {/* ① 中间件监控 */}
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-h">
            <Database className="ic muted" aria-hidden />
            <h3>中间件监控</h3>
            <span className="badge neutral">
              {middlewares.length} 实例 · {POLL_MS / 1000}s 采样
            </span>
            <span className="spacer" />
            <span className="muted" style={{ fontSize: 11.5 }}>
              异常将联动服务拓扑与近期事件告警
            </span>
          </div>
          <div className="card-b">
            {mwQuery.isLoading ? (
              <div className="grid g4" style={{ gap: 12 }}>
                {Array.from({ length: 4 }, (_, i) => (
                  <div className="skeleton" key={i} style={{ height: 108 }} />
                ))}
              </div>
            ) : middlewares.length === 0 ? (
              <div className="empty">
                <div className="e-ic">
                  <Database className="ic" aria-hidden />
                </div>
                <div className="e-t">暂无中间件探测数据</div>
                <p>中间件健康复用 /readyz 探测依赖，稍后将自动重试。</p>
              </div>
            ) : (
              <div className="grid g4" style={{ gap: 12 }}>
                {middlewares.map((item) => (
                  <ServiceCard key={item.component} item={item} />
                ))}
              </div>
            )}
          </div>
        </div>

        {/* ② 服务拓扑 */}
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-h">
            <Network className="ic muted" aria-hidden />
            <h3>服务拓扑</h3>
            <span className="badge neutral">
              实时 · {POLL_MS / 1000}s 采样
            </span>
            <span className="spacer" />
            <span className="muted row" style={{ gap: 5, fontSize: 11.5 }}>
              <CircleHelp className="ic ic-sm" aria-hidden />
              悬停服务查看详情（健康 / 端点 / 版本 / 资源）
            </span>
          </div>
          <div className="card-b" style={{ position: 'relative' }}>
            <TopologyDiagram services={services} middlewares={middlewares} />
          </div>
        </div>

        {/* ③ 近期事件 */}
        <EventLog />
      </div>
    </div>
  )
}
