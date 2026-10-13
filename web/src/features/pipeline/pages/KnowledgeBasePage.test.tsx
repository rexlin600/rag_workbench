import { render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component as KnowledgeBasePageComponent } from '@/features/pipeline/pages/KnowledgeBasePage'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const { makeDoc: doc, makeCollection: col } = await import(
    '@/features/pipeline/test-support/fixtures'
  )
  const { pipelineApiMock: mock } = await import('@/features/pipeline/test-support/apiMocks')
  return mock({
    documents: {
      items: [doc({ collection: 'kb_prod', chunk_count: 438, entity_count: 512 })],
      total: 1,
      page: 1,
      size: 100,
    },
    collections: {
      items: [col('kb_prod'), col('rag-papers')],
      total: 2,
      page: 1,
      size: 12,
    },
  })
})
vi.mock('@/api/generated/model-management/model-management', async () =>
  (await import('@/features/pipeline/test-support/apiMocks')).modelMgmtApiMock(),
)

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const renderPage = (path = '/pipeline/libraries') => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/pipeline/libraries" element={<KnowledgeBasePageComponent />} />
          <Route path="/pipeline/libraries/:id" element={<KnowledgeBasePageComponent />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('KnowledgeBasePage · 态 1 库卡片网格', () => {
  it('渲染库卡片（名称 / 文档分块实体统计 / 新建按钮）', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '知识库' })).toBeInTheDocument()
    expect(screen.getByText('kb_prod')).toBeInTheDocument()
    expect(screen.getByText('rag-papers')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /新建知识库/ })).toBeInTheDocument()
    // 卡片统计（kb_prod：1 文档）
    const card = screen.getByText('kb_prod').closest('article') as HTMLElement
    const mini = within(card).getByText('文档').closest('span') as HTMLElement
    expect(mini).toHaveTextContent('1')
    // 分页器
    expect(screen.getByText(/每页 12 · 共 2 个/)).toBeInTheDocument()
  })
})

describe('KnowledgeBasePage · 态 2 库内文档表', () => {
  it('渲染生命周期 tabs + 文档表格（R5 徽章/指标/操作）+ 任务表；:id 为 ref_key（provider::db::collection）', () => {
    renderPage('/pipeline/libraries/' + encodeURIComponent('::default::kb_prod'))
    expect(screen.getByRole('heading', { name: 'kb_prod' })).toBeInTheDocument()
    // 生命周期 tab（全部/…/失败/已完成）
    for (const label of ['全部', '已解析', '已切块', '已嵌入', '已索引', '已构建图谱', '失败', '已完成']) {
      expect(screen.getByRole('button', { name: new RegExp(label) })).toBeInTheDocument()
    }
    // 文档行（到达态徽章 + 指标列 + collection + 操作）
    expect(screen.getAllByText('GraphRAG技术白皮书.pdf').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('438').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('kb_prod').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByRole('link', { name: /链路分析/ })[0]).toHaveAttribute(
      'href',
      '/pipeline/documents/12/trace',
    )
    expect(screen.getAllByRole('link', { name: /详情/ })[0]).toHaveAttribute(
      'href',
      '/pipeline/documents/12#tab=overview',
    )
    // 任务表卡（心跳/进度/重试/取消）
    expect(screen.getByText('处理任务')).toBeInTheDocument()
  })
})
