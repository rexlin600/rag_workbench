import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { SideNav } from '@/app/layout/SideNav'

function renderNav(pathname: string) {
  return render(
    <MemoryRouter initialEntries={[pathname]}>
      <SideNav />
    </MemoryRouter>,
  )
}

describe('SideNav 高亮', () => {
  it('位于 /system/task-models 时仅「任务模型」高亮，/system 前缀不误亮', () => {
    renderNav('/system/task-models')
    expect(screen.getByRole('link', { name: /任务模型/ })).toHaveClass('active')
    expect(screen.getByRole('link', { name: /服务拓扑/ })).not.toHaveClass('active')
  })

  it('位于 /system 时「服务拓扑」高亮', () => {
    renderNav('/system')
    expect(screen.getByRole('link', { name: /服务拓扑/ })).toHaveClass('active')
    expect(screen.getByRole('link', { name: /任务模型/ })).not.toHaveClass('active')
  })

  it('会话子路由 /workbench/chat/s/:id 时「知识问答」保持前缀高亮', () => {
    renderNav('/workbench/chat/s/abc')
    expect(screen.getByRole('link', { name: /知识问答/ })).toHaveClass('active')
  })

  it('提供可访问的侧边栏收起控制', () => {
    const onCollapsedChange = vi.fn()
    render(
      <MemoryRouter>
        <SideNav collapsed={false} onCollapsedChange={onCollapsedChange} />
      </MemoryRouter>,
    )

    const button = screen.getByRole('button', { name: '收起侧边栏' })
    expect(button).toHaveAttribute('aria-expanded', 'true')
    fireEvent.click(button)
    expect(onCollapsedChange).toHaveBeenCalledOnce()
  })

  it('折叠状态以品牌图标作为展开入口', () => {
    const onCollapsedChange = vi.fn()
    render(
      <MemoryRouter>
        <SideNav collapsed onCollapsedChange={onCollapsedChange} />
      </MemoryRouter>,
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
})
