import { render, screen, within } from '@testing-library/react'
import { fireEvent } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component as StatusPage } from '@/features/system/pages/StatusPage'

const mwData = [
  {
    component: 'postgresql' as const,
    status: 'up' as const,
    metrics: { latency_ms: 3.2, version: '16.2', connections: 24, pool_percent: 24 },
  },
  {
    component: 'redis' as const,
    status: 'degraded' as const,
    metrics: { latency_ms: 1.1, version: '7.2', hit_rate: 87, memory_percent: 62 },
  },
  {
    component: 'milvus' as const,
    status: 'up' as const,
    metrics: { latency_ms: 8.4, version: '2.4.6', collections: 6, vectors: 24392 },
  },
  {
    component: 'neo4j' as const,
    status: 'down' as const,
    metrics: { latency_ms: 0, version: '5.13', entities: 8214 },
  },
]

const svcData = [
  { name: 'core', endpoint: '127.0.0.1:8080', version: 'v2.1.0', health: 'running' as const, cpu_percent: 32, memory_percent: 41, uptime_seconds: 26280 },
  { name: 'model-gateway', endpoint: '127.0.0.1:50051', version: 'v1.4.0', health: 'running' as const, cpu_percent: 18, memory_percent: 24, uptime_seconds: 264000 },
  { name: 'ingest', endpoint: '127.0.0.1:8081', version: 'v1.0.0', health: 'stale' as const, cpu_percent: 8, memory_percent: 31, uptime_seconds: 264000 },
  { name: 'doc-parsing', endpoint: '127.0.0.1:50052', version: 'v1.2.1', health: 'running' as const, cpu_percent: 8, memory_percent: 31, uptime_seconds: 264000 },
  { name: 'eval-runner', endpoint: '127.0.0.1:8082', version: 'v1.3.0', health: 'stopped' as const, cpu_percent: null, memory_percent: null, uptime_seconds: null },
]

const evData = {
  items: [
    { id: 1, level: 'info' as const, source: 'model-gateway', message: 'catalog 同步完成 · 1,847 模型', created_at: '2026-10-13T14:02:11+08:00' },
    { id: 2, level: 'error' as const, source: 'doc-parsing', message: '文档解析失败 ×1：扫描件 OCR 超时', created_at: '2026-10-13T13:22:00+08:00' },
  ],
  total: 2,
  page: 1,
  size: 20,
}

vi.mock('@/api/generated/system/system', () => ({
  useGetSystemMiddleware: vi.fn(() => ({ data: { data: mwData }, isLoading: false, isFetching: false })),
  useGetSystemServices: vi.fn(() => ({ data: { data: svcData }, isLoading: false, isFetching: false })),
  useListSystemEvents: vi.fn(() => ({ data: { data: evData }, isLoading: false, isFetching: false })),
}))

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <StatusPage />
    </QueryClientProvider>,
  )
}

describe('StatusPage', () => {
  beforeEach(() => vi.clearAllMocks())

  it('渲染三区块：中间件监控 / 服务拓扑 / 近期事件', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '服务拓扑', level: 1 })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '中间件监控' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '近期事件' })).toBeInTheDocument()
  })

  it('中间件卡展示组件名 / 版本 / 延迟与健康徽章（ok/warn/err 配色）', () => {
    renderPage()
    expect(screen.getByText('PostgreSQL 16.2')).toBeInTheDocument()
    expect(screen.getByText('Milvus 2.4.6')).toBeInTheDocument()
    expect(screen.getByText('Neo4j 5.13')).toBeInTheDocument()
    expect(screen.getAllByText('探测延迟').length).toBeGreaterThanOrEqual(1)
    const redisCard = screen.getByText('Redis 7.2').closest('.mw') as HTMLElement
    expect(within(redisCard).getByText('降级')).toBeInTheDocument()
    const neo4jCard = screen.getByText('Neo4j 5.13').closest('.mw') as HTMLElement
    expect(within(neo4jCard).getByText('不可用')).toBeInTheDocument()
    const pgCard = screen.getByText('PostgreSQL 16.2').closest('.mw') as HTMLElement
    expect(within(pgCard).getByText('正常')).toBeInTheDocument()
    expect(within(pgCard).getByText('3.2ms')).toBeInTheDocument()
  })

  it('拓扑 SVG 含 core / ingest worker / 中间件总线节点', () => {
    renderPage()
    const svg = screen.getByRole('img', { name: /服务拓扑/ })
    expect(svg.textContent).toContain('core 主服务')
    expect(svg.textContent).toContain('model-gateway')
    expect(svg.textContent).toContain('eval-runner')
    expect(svg.textContent).toContain('ingest')
    expect(svg.textContent).toContain('中间件总线')
    expect(svg.textContent).toContain('React SPA')
  })

  it('事件流渲染事件行并可按级别过滤（切换 level 参数）', async () => {
    renderPage()
    expect(screen.getByText(/catalog 同步完成/)).toBeInTheDocument()
    expect(screen.getByText('model-gateway', { selector: '.tl-svc' })).toBeInTheDocument()
    expect(screen.getByText(/文档解析失败/)).toHaveClass('err-c')

    // 打开级别下拉并选择「错误」（R2-D：shadcn DropdownMenu；jsdom 无 PointerEvent，用 Enter 键打开）
    fireEvent.keyDown(screen.getByRole('button', { name: /全部级别/ }), { key: 'Enter' })
    fireEvent.click(screen.getByRole('menuitemradio', { name: '错误' }))
    const { useListSystemEvents } = await import('@/api/generated/system/system')
    expect(vi.mocked(useListSystemEvents)).toHaveBeenLastCalledWith(
      expect.objectContaining({ level: 'error', page: 1 }),
      expect.anything(),
    )
  })
})
