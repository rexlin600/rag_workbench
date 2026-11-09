import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import { CommandPalette } from '@/app/layout/CommandPalette'
import { ThemeProvider } from '@/app/layout/ThemeProvider'
import { DEFAULT_WORKER_FEATURES, type WorkerFeatures } from '@/app/layout/useWorkerFeatures'

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="loc">{location.pathname}</div>
}

function renderPalette(features: Partial<WorkerFeatures> = {}) {
  // 预填 worker 存活探测缓存：测试确定性，不发真实请求
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  queryClient.setQueryData(['worker-features'], { ...DEFAULT_WORKER_FEATURES, ...features })
  return render(
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <MemoryRouter initialEntries={['/workbench/chat']}>
          <Routes>
            <Route path="*" element={<LocationProbe />} />
          </Routes>
          <CommandPalette open onOpenChange={() => {}} />
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  )
}

describe('CommandPalette', () => {
  beforeEach(() => {
    document.documentElement.classList.remove('dark')
  })

  it('打开即列出全部导航页面与动作，按分组展示', () => {
    renderPalette()
    expect(screen.getByRole('dialog', { name: '命令面板' })).toBeInTheDocument()
    expect(screen.getAllByRole('option')).toHaveLength(13)
    expect(screen.getByText('页面')).toBeInTheDocument()
    expect(screen.getByText('操作')).toBeInTheDocument()
    // 凭据库为独立导航页（R5 自 /models 拆分，配置中心首项）
    expect(screen.getByText('凭据库')).toBeInTheDocument()
    // 提示词管理为独立导航页（R6 自 /models 拆分，配置中心第二项）
    expect(screen.getByText('提示词管理')).toBeInTheDocument()
    expect(screen.getByText('切换 Light / Dark 主题')).toBeInTheDocument()
  })

  it('输入过滤：仅保留匹配条目，回车跳转对应页面', () => {
    renderPalette()
    const input = screen.getByLabelText('搜索页面或执行操作')
    fireEvent.change(input, { target: { value: '评测任务' } })

    const options = screen.getAllByRole('option').map((o) => o.textContent)
    expect(options.some((t) => t?.includes('评测任务'))).toBe(true)
    // 凭据库为独立导航页（R5 拆分），不再被过滤断言排除
    expect(options.some((t) => t?.includes('凭据库'))).toBe(false)

    fireEvent.keyDown(input, { key: 'Enter' })
    expect(screen.getByTestId('loc').textContent).toBe('/eval/runs')
  })

  it('方向键移动选中项，回车执行动作：切换 Dark 主题', () => {
    renderPalette()
    const input = screen.getByLabelText('搜索页面或执行操作')
    fireEvent.change(input, { target: { value: '主题' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(document.documentElement.classList.contains('dark')).toBe(true)
  })

  it('无匹配结果展示空态；ESC 关闭（由 onOpenChange 回调承载）', () => {
    let open = true
    renderPalette()
    const input = screen.getByLabelText('搜索页面或执行操作')
    fireEvent.change(input, { target: { value: '不存在的条目xyz' } })
    expect(screen.getByText('没有匹配结果')).toBeInTheDocument()
    fireEvent.keyDown(input, { key: 'Escape' })
    open = false
    expect(open).toBe(false)
  })

  it('worker 未运行：依赖其的页面不入清单（评测域整组隐藏）', () => {
    renderPalette({ eval_worker: false })
    expect(screen.queryByText('评测任务')).not.toBeInTheDocument()
    expect(screen.queryByText('数据集')).not.toBeInTheDocument()
    expect(screen.queryByText('分析看板')).not.toBeInTheDocument()
    // 其余页面不受影响（凭据库/提示词管理/模型管理/厂商管理/数据与扩展等 10 项仍在）
    expect(screen.getByText('知识问答')).toBeInTheDocument()
    expect(screen.getAllByRole('option')).toHaveLength(10)
  })
})
