import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component as DocumentDetailPageComponent } from '@/features/pipeline/pages/DocumentDetailPage'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const { makeDoc: doc } = await import('@/features/pipeline/test-support/fixtures')
  const { pipelineApiMock: mock } = await import('@/features/pipeline/test-support/apiMocks')
  return mock({
    documents: {
      items: [
        doc({
          status: 'chunked',
          chunk_count: 438,
          vector_count: 0,
          entity_count: 0,
          collection: null,
        }),
      ],
      total: 1,
      page: 1,
      size: 100,
    },
    records: {
      items: [
        {
          id: 'rec-chunk-1',
          stage: 'chunk',
          file_name: 'GraphRAG技术白皮书.pdf',
          status: 'done',
          content_count: 1,
          created_at: '2026-10-10T06:07:00Z',
          updated_at: '2026-10-10T06:09:00Z',
        },
      ],
      total: 1,
      page: 1,
      size: 3,
    },
    recordContent: {
      items: [{ text: '朴素 RAG 依赖向量近邻召回，难以覆盖跨文档的全局依赖。' }],
      total: 1,
    },
  })
})
vi.mock('@/api/generated/graph/graph', async () =>
  (await import('@/features/pipeline/test-support/apiMocks')).graphApiMock(),
)
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const renderPage = (path = '/pipeline/documents/12') => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/pipeline/documents/:id" element={<DocumentDetailPageComponent />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('DocumentDetailPage · 到达态驱动的内容 Tabs', () => {
  it('头卡渲染文档名 / 状态徽章 / 元数据（未到阶段显示 —）', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: 'GraphRAG技术白皮书.pdf' })).toBeInTheDocument()
    expect(screen.getAllByText('已切块').length).toBeGreaterThanOrEqual(1)
    // 重跑按钮（primary-outline，自切块起）
    expect(screen.getByRole('button', { name: /重跑 · 自切块起/ })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /链路分析/ })[0]).toHaveAttribute(
      'href',
      '/pipeline/documents/12/trace',
    )
  })

  it('chunked 到达态：分块列表 tab 可用且默认激活，向量信息 / 向量集合 / 图谱 disabled', () => {
    renderPage()
    const chunksTab = screen.getByRole('button', { name: /分块列表/ })
    expect(chunksTab).toBeEnabled()
    // 默认 tab = chunks（DEFAULT_TAB.chunked）→ 分块记录卡可见
    expect(screen.getAllByText(/朴素 RAG 依赖向量近邻召回/).length).toBeGreaterThanOrEqual(1)
    // 未到达阶段 → disabled + title 提示
    const graphTab = screen.getByRole('button', { name: /图谱/ })
    expect(graphTab).toBeDisabled()
    expect(graphTab).toHaveAttribute('title', '尚未到达该阶段')
    // 失败信息 tab 隐藏（非 failed → tab-hidden display:none，DOM 保留）
    const failedTab = screen.getByRole('button', { name: /失败信息/ })
    expect(failedTab.className).toContain('tab-hidden')
  })

  it('概览 tab：六步骤时间线（解析清洗/加载入库到达，其余未执行）', () => {
    renderPage()
    expect(screen.getByText('解析清洗')).toBeInTheDocument()
    expect(screen.getByText('加载入库')).toBeInTheDocument()
    expect(screen.getByText('切块')).toBeInTheDocument()
    expect(screen.getAllByText('未执行').length).toBeGreaterThanOrEqual(3) // chunk/embed/store/graph 未执行
    expect(screen.getAllByText('到达').length).toBeGreaterThanOrEqual(2) // load 两分步到达
  })
})
