import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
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
})
