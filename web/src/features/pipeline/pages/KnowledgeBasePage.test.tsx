import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component as KnowledgeBasePageComponent } from '@/features/pipeline/pages/KnowledgeBasePage'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const { makeCollection: col } = await import(
    '@/features/pipeline/test-support/fixtures'
  )
  const { pipelineApiMock: mock } = await import('@/features/pipeline/test-support/apiMocks')
  return mock({
    knowledgeBases: [
      {
        id: 1,
        name: '产品知识库',
        status: 'ready',
        document_count: 1,
        chunk_count: 438,
        ingest_runtime_name: '数据加工',
        embedding_model: 'bge-m3',
        vector_store_name: 'Milvus',
        graph_runtime_name: null,
      },
      {
        id: 2,
        name: '研发资料',
        status: 'ready',
        document_count: 0,
        chunk_count: 0,
        ingest_runtime_name: '数据加工',
        embedding_model: 'bge-m3',
        vector_store_name: 'Milvus',
        graph_runtime_name: '图谱构建',
      },
    ],
    collections: {
      items: [col('kb_prod'), col('rag-papers')],
      total: 2,
      page: 1,
      size: 20,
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
          <Route path="/pipeline/kb/:id" element={<div>知识库工作台</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('KnowledgeBasePage · 态 1 逻辑知识库卡片网格', () => {
  it('以统计、筛选、配置摘要和分页渲染逻辑知识库，不混入物理 Collection', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '知识库' })).toBeInTheDocument()
    expect(screen.getByText('产品知识库')).toBeInTheDocument()
    expect(screen.getByText('研发资料')).toBeInTheDocument()
    expect(screen.queryByText('kb_prod')).not.toBeInTheDocument()
    expect(screen.queryByText('rag-papers')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /新建知识库/ })).toBeInTheDocument()
    const card = screen.getByText('产品知识库').closest('article') as HTMLElement
    expect(within(card).getByText('文档 / 可查询').parentElement).toHaveTextContent('1 / 1')
    expect(within(card).getByText('bge-m3 · Milvus')).toBeInTheDocument()
    expect(screen.getByRole('search', { name: '知识库筛选' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: '分页' })).toBeInTheDocument()
  })

  it('新建弹窗只收集业务信息，资源配置留在创建后的设置侧栏', () => {
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: /^新建知识库$/ }))
    const dialog = screen.getByRole('dialog', { name: '新建知识库' })
    expect(within(dialog).getByText('名称 *')).toBeInTheDocument()
    expect(within(dialog).getByLabelText('知识库类型 *')).toHaveValue('rag')
    expect(within(dialog).getByText(/创建后可在工作台/)).toBeInTheDocument()
    expect(within(dialog).queryByRole('navigation', { name: '知识库设置分区' })).not.toBeInTheDocument()
  })

  it('创建后进入工作台，在设置侧栏补充资源配置', async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    const mutate = vi.fn((_variables, callbacks) => {
      callbacks?.onSuccess?.({ data: { id: 3, name: '新产品库' } })
    })
    vi.mocked(pipeline.useCreateKnowledgeBase).mockReturnValue({
      mutate,
      isPending: false,
    } as never)

    renderPage()
    fireEvent.click(screen.getByRole('button', { name: /^新建知识库$/ }))
    const dialog = screen.getByRole('dialog', { name: '新建知识库' })
    fireEvent.change(within(dialog).getByLabelText('名称 *'), { target: { value: '新产品库' } })
    fireEvent.change(within(dialog).getByLabelText('描述'), { target: { value: '仅用于测试' } })
    expect(within(dialog).getByLabelText('名称 *')).toHaveValue('新产品库')
    fireEvent.click(within(dialog).getByRole('button', { name: '创建知识库' }))

    expect(mutate).toHaveBeenCalledWith(
      { data: { name: '新产品库', description: '仅用于测试', kb_type: 'rag' } },
      expect.any(Object),
    )
    expect(await screen.findByText('知识库工作台')).toBeInTheDocument()
  })
})

describe('KnowledgeBasePage · 删除知识库（物理删除需二次确认）', () => {
  afterEach(async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipeline.useDeleteKnowledgeBase).mockReset()
  })

  it('点击删除先弹确认框，确认后才调用 deleteKnowledgeBase', async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    const mutateAsync = vi.fn().mockResolvedValue(undefined)
    vi.mocked(pipeline.useDeleteKnowledgeBase).mockReturnValue({
      mutateAsync,
      isPending: false,
    } as never)

    renderPage()
    const card = screen.getByText('产品知识库').closest('article') as HTMLElement
    fireEvent.click(within(card).getByRole('button', { name: '删除知识库 产品知识库' }))

    const dialog = screen.getByRole('dialog', { name: '删除知识库' })
    expect(within(dialog).getByText(/物理删除/)).toBeInTheDocument()
    expect(mutateAsync).not.toHaveBeenCalled()

    fireEvent.click(within(dialog).getByRole('button', { name: '删除知识库' }))
    expect(mutateAsync).toHaveBeenCalledWith({ kbId: 1 })
  })

  it('确认框取消不触发删除', async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    const mutateAsync = vi.fn().mockResolvedValue(undefined)
    vi.mocked(pipeline.useDeleteKnowledgeBase).mockReturnValue({
      mutateAsync,
      isPending: false,
    } as never)

    renderPage()
    const card = screen.getByText('研发资料').closest('article') as HTMLElement
    fireEvent.click(within(card).getByRole('button', { name: '删除知识库 研发资料' }))
    const dialog = screen.getByRole('dialog', { name: '删除知识库' })
    fireEvent.click(within(dialog).getByRole('button', { name: '取消' }))

    expect(mutateAsync).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog', { name: '删除知识库' })).not.toBeInTheDocument()
  })
})


describe('KnowledgeBasePage · 态 2 旧直链引导（阶段 3 旧链下线）', () => {
  it(':id 旧 ref_key 直链不再渲染文档表，改为引导回知识库列表', () => {
    renderPage('/pipeline/libraries/' + encodeURIComponent('::default::kb_prod'))
    expect(
      screen.getByText('文档管理已迁移至知识库工作台'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /返回知识库列表/ })).toBeInTheDocument()
    // 旧链 UI 不存在
    expect(screen.queryByText('处理任务')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /链路分析/ })).not.toBeInTheDocument()
  })
})

/* 加载失败态：后端故障（如向量库凭据缺失 500）必须可见可重试，不得冒充空列表 */
const errorQuery = (message: string) => {
  const refetch = vi.fn()
  return {
    query: {
      data: undefined,
      isLoading: false,
      isPending: false,
      isError: true,
      error: { response: { data: { message } } },
      refetch,
    },
    refetch,
  }
}

describe('KnowledgeBasePage · 加载失败态', () => {
  afterEach(async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipeline.useListKnowledgeBases).mockReset()
  })

  it('态 1：逻辑知识库查询失败 → 错误提示 + 重试按钮，而非空态', async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    const err = errorQuery('知识库运行时服务暂不可用')
    vi.mocked(pipeline.useListKnowledgeBases).mockReturnValue(err.query as never)
    renderPage()
    expect(screen.getByText('知识库列表加载失败')).toBeInTheDocument()
    expect(screen.getByText(/运行时服务/)).toBeInTheDocument()
    expect(screen.queryByText('暂无逻辑知识库')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /重试/ }))
    expect(err.refetch).toHaveBeenCalledTimes(1)
  })
})
