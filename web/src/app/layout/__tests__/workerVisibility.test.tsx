/** worker 存活驱动的导航/路由可见性：SideNav 分组过滤 + RequireWorkerFeature 深链守卫。 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { describe, expect, it } from 'vitest'
import { RequireWorkerFeature } from '@/app/layout/RequireWorkerFeature'
import { SideNav } from '@/app/layout/SideNav'
import { DEFAULT_WORKER_FEATURES, type WorkerFeatures } from '@/app/layout/useWorkerFeatures'

function makeClient(features: Partial<WorkerFeatures> = {}, preseed = true) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  if (preseed) {
    queryClient.setQueryData(['worker-features'], { ...DEFAULT_WORKER_FEATURES, ...features })
  }
  return queryClient
}

function LocationProbe() {
  return <div data-testid="loc">{useLocation().pathname}</div>
}

describe('SideNav 按 worker 存活过滤分组', () => {
  it('评测 worker 运行中：评测分析分组正常渲染', () => {
    render(
      <QueryClientProvider client={makeClient()}>
        <MemoryRouter initialEntries={['/workbench/chat']}>
          <SideNav />
        </MemoryRouter>
      </QueryClientProvider>,
    )
    expect(screen.getByText('评测分析')).toBeInTheDocument()
    expect(screen.getByText('评测任务')).toBeInTheDocument()
    expect(screen.getByText('知识库')).toBeInTheDocument()
  })

  it('评测 worker 未运行：整组隐藏，其余分组不受影响', () => {
    render(
      <QueryClientProvider client={makeClient({ eval_worker: false })}>
        <MemoryRouter initialEntries={['/workbench/chat']}>
          <SideNav />
        </MemoryRouter>
      </QueryClientProvider>,
    )
    expect(screen.queryByText('评测分析')).not.toBeInTheDocument()
    expect(screen.queryByText('评测任务')).not.toBeInTheDocument()
    expect(screen.getByText('知识库')).toBeInTheDocument()
    expect(screen.getByText('配置中心')).toBeInTheDocument()
  })
})

describe('RequireWorkerFeature 深链守卫', () => {
  function renderGate(features: Partial<WorkerFeatures> = {}, preseed = true) {
    render(
      <QueryClientProvider client={makeClient(features, preseed)}>
        <MemoryRouter initialEntries={['/eval/runs']}>
          {/* LocationProbe 置于 Routes 外：守卫渲染 null 时 * 兜底路由不会命中 */}
          <LocationProbe />
          <Routes>
            <Route element={<RequireWorkerFeature feature="eval_worker" />}>
              <Route path="/eval/runs" element={<div data-testid="eval-page">评测</div>} />
            </Route>
            <Route path="/workbench/chat" element={<div data-testid="chat">问答</div>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  it('worker 未运行：深链重定向回知识问答', () => {
    renderGate({ eval_worker: false })
    expect(screen.getByTestId('chat')).toBeInTheDocument()
    expect(screen.queryByTestId('eval-page')).not.toBeInTheDocument()
  })

  it('worker 运行中：子路由正常渲染', () => {
    renderGate()
    expect(screen.getByTestId('eval-page')).toBeInTheDocument()
  })

  it('探测未返回（ready=false）：先不渲染任何内容，避免深链误跳', () => {
    renderGate({}, false)
    expect(screen.queryByTestId('eval-page')).not.toBeInTheDocument()
    expect(screen.queryByTestId('chat')).not.toBeInTheDocument()
    expect(screen.getByTestId('loc').textContent).toBe('/eval/runs')
  })
})
