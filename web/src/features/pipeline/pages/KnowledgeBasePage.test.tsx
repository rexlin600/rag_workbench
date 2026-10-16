import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component as KnowledgeBasePageComponent } from '@/features/pipeline/pages/KnowledgeBasePage'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const { makeDoc: doc, makeCollection: col } = await import(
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
    vi.mocked(pipeline.useListPipelineDocuments).mockReset()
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

  it('态 2：文档列表查询失败 → 错误提示 + 重试按钮，而非「暂无文档」空态', async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    const err = errorQuery('向量数据库服务不可用: connection refused')
    vi.mocked(pipeline.useListPipelineDocuments).mockReturnValue(err.query as never)
    renderPage('/pipeline/libraries/' + encodeURIComponent('::default::kb_prod'))
    expect(screen.getByText('文档列表加载失败')).toBeInTheDocument()
    expect(screen.getByText(/connection refused/)).toBeInTheDocument()
    expect(screen.queryByText('暂无文档')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /重试/ }))
    expect(err.refetch).toHaveBeenCalledTimes(1)
  })
})
