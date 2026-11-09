import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { SideNav } from '@/app/layout/SideNav'
import { DEFAULT_WORKER_FEATURES } from '@/app/layout/useWorkerFeatures'

function renderNav(pathname: string) {
  // 预填 worker 存活探测缓存（全部可用），聚焦高亮逻辑本身
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  queryClient.setQueryData(['worker-features'], { ...DEFAULT_WORKER_FEATURES })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[pathname]}>
        <SideNav />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('SideNav 高亮', () => {
  it('位于 /system/task-models 时仅「任务模型」高亮，同组「问答预设」不误亮', () => {
    renderNav('/system/task-models')
    expect(screen.getByRole('link', { name: /任务模型/ })).toHaveClass('active')
    expect(screen.getByRole('link', { name: /问答预设/ })).not.toHaveClass('active')
  })

  it('位于 /system/qa-presets 时「问答预设」高亮', () => {
    renderNav('/system/qa-presets')
    expect(screen.getByRole('link', { name: /问答预设/ })).toHaveClass('active')
    expect(screen.getByRole('link', { name: /任务模型/ })).not.toHaveClass('active')
  })

  it('会话子路由 /workbench/chat/s/:id 时「知识问答」保持前缀高亮', () => {
    renderNav('/workbench/chat/s/abc')
    expect(screen.getByRole('link', { name: /知识问答/ })).toHaveClass('active')
  })

  it('提供可访问的侧边栏收起控制', () => {
    const onCollapsedChange = vi.fn()
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <SideNav collapsed={false} onCollapsedChange={onCollapsedChange} />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    const button = screen.getByRole('button', { name: '收起侧边栏' })
    expect(button).toHaveAttribute('aria-expanded', 'true')
    fireEvent.click(button)
    expect(onCollapsedChange).toHaveBeenCalledOnce()
  })

  it('折叠状态以品牌图标作为展开入口', () => {
    const onCollapsedChange = vi.fn()
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <SideNav collapsed onCollapsedChange={onCollapsedChange} />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    const button = screen.getByRole('button', { name: '展开侧边栏' })
    fireEvent.click(button)
    expect(onCollapsedChange).toHaveBeenCalledOnce()
  })

  it('知识库入口位于「问答」分组下，不再存在「知识加工」目录', () => {
    renderNav('/pipeline/libraries')
    expect(screen.queryByText('知识加工')).not.toBeInTheDocument()
    const kbLink = screen.getByRole('link', { name: /知识库/ })
    expect(kbLink).toBeInTheDocument()
    expect(kbLink).toHaveClass('active')
    expect(screen.getByRole('link', { name: /知识问答/ })).toBeInTheDocument()
  })

  it('凭据库为配置中心独立入口，位于「模型管理」上方（R5 拆分）', () => {
    renderNav('/credentials')
    const credLink = screen.getByRole('link', { name: /凭据库/ })
    expect(credLink).toBeInTheDocument()
    expect(credLink).toHaveClass('active')
    const modelLink = screen.getByRole('link', { name: /模型管理/ })
    expect(modelLink).not.toHaveClass('active')
    // 配置中心组内顺序：凭据库 → 提示词管理 → 模型管理（模型管理在凭据库之后渲染）
    expect(credLink.compareDocumentPosition(modelLink) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('提示词管理为配置中心独立入口，位于「模型管理」上方（R6 拆分）', () => {
    renderNav('/prompts')
    const promptsLink = screen.getByRole('link', { name: /提示词管理/ })
    expect(promptsLink).toBeInTheDocument()
    expect(promptsLink).toHaveClass('active')
    const modelLink = screen.getByRole('link', { name: /模型管理/ })
    expect(modelLink).not.toHaveClass('active')
    // 组内顺序：提示词管理在模型管理之前渲染
    expect(promptsLink.compareDocumentPosition(modelLink) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
