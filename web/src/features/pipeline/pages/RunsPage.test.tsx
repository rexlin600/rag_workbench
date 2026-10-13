import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component as RunsPageComponent } from '@/features/pipeline/pages/RunsPage'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const { makeDoc: doc, makeJob: job } = await import('@/features/pipeline/test-support/fixtures')
  const { pipelineApiMock: mock } = await import('@/features/pipeline/test-support/apiMocks')
  return mock({
    documents: {
      items: [
        doc({
          status: 'embedded',
          collection: 'kb_prod',
          chunk_count: 438,
          vector_count: 302,
        }),
      ],
      total: 1,
      page: 1,
      size: 100,
    },
    jobs: {
      items: [
        job({ id: 'job-run-embed', job_type: 'embed', status: 'running', progress: { value: 86 } }),
        job({ id: 'job-run-load', job_type: 'load', status: 'done', progress: null }),
        job({ id: 'job-run-chunk', job_type: 'chunk', status: 'done', progress: null }),
        job({ id: 'job-run-store', job_type: 'store', status: 'queued', progress: null }),
      ],
      total: 4,
      page: 1,
      size: 50,
    },
    records: {
      items: [
        {
          id: 'rec-embed-1',
          stage: 'embed',
          file_name: 'GraphRAG技术白皮书.pdf',
          status: 'running',
          content_count: 3,
          created_at: '2026-10-10T06:00:00Z',
          updated_at: '2026-10-10T06:10:00Z',
        },
      ],
      total: 1,
      page: 1,
      size: 5,
    },
    recordContent: {
      items: [
        { ts: '14:09:35', tag: '嵌入', message: 'bge-m3 加载 · dim 1024 · batch 64' },
        { ts: '14:12:42', level: 'warn', tag: '嵌入', message: 'WARN 退避重试 attempt 1/3 · 等待 2s' },
        { ts: '14:12:45', level: 'error', tag: '嵌入', message: 'ERROR 推理端点 30s 无响应' },
      ],
      total: 3,
    },
  })
})
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const renderPage = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/pipeline/documents/12/trace']}>
        <Routes>
          <Route path="/pipeline/documents/:id/trace" element={<RunsPageComponent />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('RunsPage · 文档链路详情', () => {
  it('文档条卡 + 运行选择器渲染', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '文档链路' })).toBeInTheDocument()
    expect(screen.getAllByText('GraphRAG技术白皮书.pdf').length).toBeGreaterThanOrEqual(1)
    // 运行选择器（select 含 4 个 job）
    const select = screen.getByLabelText('选择要查看的运行实例') as HTMLSelectElement
    expect(select.options.length).toBe(4)
    expect(select.options[0]?.textContent).toMatch(/嵌入/)
  })

  it('StageFlow 渲染六阶段胶囊 + 日志流（WARN/ERROR 着色行）', () => {
    renderPage()
    // 六阶段
    for (const name of ['解析加载', '切块', '嵌入', '向量索引', '图谱抽取', '图谱入库']) {
      expect(screen.getByRole('button', { name: new RegExp(name) })).toBeInTheDocument()
    }
    // 默认锚定 job = jobs[0]（embed）→ 日志流标题为「嵌入」
    expect(screen.getByText('bge-m3 加载 · dim 1024 · batch 64')).toBeInTheDocument()
    const warnLine = screen.getByText(/WARN 退避重试 attempt 1\/3 · 等待 2s/).closest('.ll')
    expect(warnLine).toHaveClass('warn')
    const errLine = screen.getByText(/ERROR 推理端点 30s 无响应/).closest('.ll')
    expect(errLine).toHaveClass('err')
    // 3 行日志
    expect(screen.getByText('3 行')).toBeInTheDocument()
  })

  it('TraceTimeline 运行汇总 + 处理任务卡（取消/重试操作）', () => {
    renderPage()
    expect(screen.getByText('运行汇总')).toBeInTheDocument()
    expect(screen.getAllByText('失败').length).toBeGreaterThanOrEqual(1)
    // 处理任务表：运行中任务有「取消」，无失败任务则无「重试」
    expect(screen.getByText('处理任务')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /取消/ }).length).toBeGreaterThanOrEqual(1)
  })
})
