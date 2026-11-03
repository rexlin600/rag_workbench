import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component as KnowledgeBaseWorkbenchPage } from './KnowledgeBaseWorkbenchPage'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const actual = await vi.importActual<Record<string, unknown>>('@/api/generated/pipeline/pipeline')
  return {
    ...actual,
    useGetKnowledgeBase: vi.fn(() => ({
      data: {
        data: {
          id: 1,
          name: '产品技术文档库',
          status: 'ready',
          storage_name: '本地文件存储',
          vector_store_name: 'Milvus · 生产',
          embedding_model: 'text-embedding-v4 · 1024 维',
        },
      },
      isLoading: false,
    })),
    useGetKnowledgeBaseConfig: vi.fn(() => ({
      data: {
        data: {
          active_index_revision_id: 3,
          config_revision: 7,
          graph: { enabled: true },
          model_bindings: [
            { role: 'embedding', model_key: 'text-embedding-v4 · 1024 维' },
            { role: 'rerank', model_key: 'bge-reranker-v2' },
            { role: 'summary', model_key: 'qwen-plus' },
          ],
        },
      },
      isLoading: false,
    })),
    useListKnowledgeBaseDocuments: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseAttempts: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseGraphBuilds: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseIndexRevisions: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseConfigOptions: vi.fn(() => ({
      data: {
        data: {},
      },
      isLoading: false,
    })),
    useUploadKnowledgeBaseDocument: vi.fn(() => ({
      mutateAsync: vi.fn(),
      isPending: false,
    })),
    useCancelKnowledgeBaseAttempt: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useRetryKnowledgeBaseAttempt: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useStartKnowledgeBaseGraphBuild: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    usePauseKnowledgeBaseGraphBuild: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useCancelKnowledgeBaseGraphBuild: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useUpdateKnowledgeBaseConfig: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
  }
})

const mockGraphStatus = { data: { backend: 'neo4j', ready: true, collection: '产品技术文档库' } }
const mockGraphSubgraph = { data: { entities: [], relations: [] } }
const mockEmptyList = { data: [] }

vi.mock('@/api/generated/graph/graph', async () => {
  const actual = await vi.importActual<Record<string, unknown>>('@/api/generated/graph/graph')
  return {
    ...actual,
    useGetGraphStatus: vi.fn(() => ({ data: mockGraphStatus, isPending: false, isLoading: false })),
    useGetGraphSubgraph: vi.fn(() => ({ data: mockGraphSubgraph, isFetching: false, isLoading: false })),
    useGetGraphEntity: vi.fn(() => ({ data: undefined, isLoading: false })),
    useListGraphEntities: vi.fn(() => ({ data: mockEmptyList, isLoading: false })),
    useListGraphVocabulary: vi.fn(() => ({ data: mockEmptyList, isLoading: false })),
    useGetGraphVocabularyDefaults: vi.fn(() => ({ data: mockEmptyList, isLoading: false })),
    useUpdateGraphEntity: vi.fn(() => ({ mutate: vi.fn() })),
    useDeleteGraphEntity: vi.fn(() => ({ mutate: vi.fn() })),
    useMergeGraphEntities: vi.fn(() => ({ mutate: vi.fn() })),
    useDeleteGraphRelation: vi.fn(() => ({ mutate: vi.fn() })),
    useCreateGraphVocabularyType: vi.fn(() => ({ mutate: vi.fn() })),
    useDeleteGraphVocabularyType: vi.fn(() => ({ mutate: vi.fn() })),
    useSetGraphVocabularyTypeStatus: vi.fn(() => ({ mutate: vi.fn() })),
    getGetGraphSubgraphQueryKey: vi.fn(() => ['/api/v1/graph/subgraph']),
    getGetGraphEntityQueryKey: vi.fn((id: string) => [`/api/v1/graph/entities/${id}`]),
    getListGraphEntitiesQueryKey: vi.fn(() => ['/api/v1/graph/entities']),
    getListGraphVocabularyQueryKey: vi.fn(() => ['/api/v1/graph/vocabulary']),
  }
})

vi.mock('@/features/graph/components/G6Graph', () => ({
  G6Graph: () => <div data-testid="g6-canvas" />,
}))

describe('KnowledgeBaseWorkbenchPage', () => {
  it('渲染五标签页签，按「概览、文档、图谱构建、图谱探索、索引与迁移」排序并默认激活文档', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    // 顶部标题（面包屑已由全局顶栏接管）
    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1, name: '产品技术文档库' })).toBeInTheDocument()
      expect(screen.queryByRole('link', { name: /返回知识库列表/ })).not.toBeInTheDocument()
    })

    // 确认已清理静态占位注释文案
    expect(screen.queryByText('资源健康：正常')).not.toBeInTheDocument()

    // 标签页严格按「概览、文档、图谱构建、图谱探索、索引与迁移」顺序排列
    const tabs = screen.getAllByRole('tab')
    expect(tabs.map((t) => t.textContent)).toEqual(['概览', '文档', '图谱构建', '图谱探索', '索引与迁移'])
    expect(screen.queryByRole('tab', { name: '文档加工' })).not.toBeInTheDocument()

    // 默认激活文档 Tab：工具栏含上传文档入口；概览需手动切换
    expect(screen.getByRole('tab', { name: '文档' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('button', { name: '上传文档' })).toBeInTheDocument()
    expect(screen.queryByText('当前配置')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '知识库配置' })).toBeInTheDocument()
  })

  it('点击文档 Trace 按钮能够唤起加工流水抽屉', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '微服务架构设计指南.pdf',
            source_uri: 's3://docs/microservices.pdf',
            document_state: 'ready',
            graph_state: 'completed',
            chunk_count: 42,
            active_attempt_id: 201,
            current_version_id: 1,
            updated_at: '2026-10-15T12:00:00Z',
          },
        ],
      },
      isLoading: false,
    } as any)

    vi.mocked(pipelineModule.useListKnowledgeBaseAttempts).mockReturnValue({
      data: {
        data: [
          {
            id: 201,
            knowledge_base_id: 1,
            document_version_id: 1,
            status: 'completed',
            is_active: true,
            created_at: '2026-10-15T12:00:00Z',
            stage_runs: [
              { stage_name: 'parse', status: 'completed', duration_ms: 1200 },
              { stage_name: 'chunk', status: 'completed', duration_ms: 450 },
              { stage_name: 'embed', status: 'completed', duration_ms: 2100 },
              { stage_name: 'vector_index', status: 'completed', duration_ms: 600 },
              { stage_name: 'enrich_graph', status: 'completed', duration_ms: 1500 },
            ],
          },
        ],
      },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '文档' })).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('tab', { name: '文档' }))

    await waitFor(() => {
      expect(screen.getByText('微服务架构设计指南.pdf')).toBeInTheDocument()
    })

    const traceBtn = screen.getByRole('button', { name: 'Trace' })
    expect(traceBtn).toBeInTheDocument()
    fireEvent.click(traceBtn)

    // 唤起抽屉
    expect(screen.getByText('加工流水与 Trace')).toBeInTheDocument()
    expect(screen.getByText('加工流程 (DAG)')).toBeInTheDocument()
    expect(screen.getByText('文件落盘')).toBeInTheDocument()
    expect(screen.getByText('解析')).toBeInTheDocument()
    expect(screen.getByText('标准化与分块')).toBeInTheDocument()
    expect(screen.getByText('嵌入')).toBeInTheDocument()
    expect(screen.getByText('富化与图谱')).toBeInTheDocument()
  })

  it('切换到图谱构建页签，基于文档列表呈现图谱状态与构建能力', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: {
          active_index_revision_id: 3,
          config_revision: 7,
          graph: { enabled: true },
          model_bindings: [
            { role: 'embedding', model_key: 'text-embedding-v4 · 1024 维' },
            { role: 'rerank', model_key: 'bge-reranker-v2' },
            { role: 'summary', model_key: 'qwen-plus' },
          ],
        },
      },
      isLoading: false,
    } as any)

    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '微服务架构设计指南.pdf',
            source_uri: 's3://docs/microservices.pdf',
            document_state: 'ready',
            graph_state: 'completed',
            chunk_count: 42,
            active_attempt_id: 201,
            current_version_id: 1,
            updated_at: '2026-10-15T12:00:00Z',
          },
        ],
      },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '图谱构建' })).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('tab', { name: '图谱构建' }))

    // 标题说明区块与卡片头文案均已移除，图谱操作按钮并入检索条件行右侧
    expect(screen.queryByRole('heading', { level: 2, name: '图谱构建' })).not.toBeInTheDocument()
    expect(screen.queryByText('文档图谱列表')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: '构建图谱' })).toBeInTheDocument()
    expect(screen.getByPlaceholderText('按文档名称搜索')).toBeInTheDocument()

    // 确认列表中文档与图谱状态
    expect(screen.getByText('微服务架构设计指南.pdf')).toBeInTheDocument()

    // 确认已不再包含后端表名或割裂文案
    expect(screen.queryByText(/ai_graph_stores/)).not.toBeInTheDocument()
  })

  it('切换到概览页签，渲染当前配置四象限', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '概览' })).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('tab', { name: '概览' }))

    expect(screen.getByText('当前配置')).toBeInTheDocument()
    expect(screen.queryByText('运行概览')).not.toBeInTheDocument()
    // 顶部操作区具备统一样式的知识库配置按钮
    expect(screen.getByRole('button', { name: '知识库配置' })).toBeInTheDocument()
    // 确认已移除冗余的内部“管理知识库配置”按钮
    expect(screen.queryByRole('button', { name: '管理知识库配置' })).not.toBeInTheDocument()

    // 确认四象限丰富标签与区分渲染
    expect(screen.getByText('AI 模型驱动')).toBeInTheDocument()
    expect(screen.getByText('数据底座')).toBeInTheDocument()
    expect(screen.getByText('拓扑图谱')).toBeInTheDocument()
    expect(screen.getByText('文本处理')).toBeInTheDocument()
  })

  it('图谱构建页签支持分页展示文档列表', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: {
          active_index_revision_id: 3,
          config_revision: 7,
          graph: { enabled: true },
          model_bindings: [
            { role: 'embedding', model_key: 'text-embedding-v4' },
          ],
        },
      },
      isLoading: false,
    } as any)

    const mockDocs = Array.from({ length: 15 }, (_, i) => ({
      id: 100 + i,
      title: `技术架构文档-${i + 1}.pdf`,
      source_uri: `s3://docs/doc-${i + 1}.pdf`,
      document_state: 'ready',
      graph_state: i % 2 === 0 ? 'completed' : 'not_requested',
      chunk_count: 20 + i,
      active_attempt_id: 200 + i,
      current_version_id: 1,
      updated_at: '2026-10-15T12:00:00Z',
    }))

    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: mockDocs,
      },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '图谱构建' })).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('tab', { name: '图谱构建' }))

    // 确认第 1 页渲染
    expect(screen.getByText('技术架构文档-1.pdf')).toBeInTheDocument()
    expect(screen.getByText('技术架构文档-10.pdf')).toBeInTheDocument()
    expect(screen.queryByText('技术架构文档-11.pdf')).not.toBeInTheDocument()

    // 确认分页器信息
    expect(screen.getByText('第 1 / 2 页 · 共 15 篇文档')).toBeInTheDocument()

    // 点击翻页到第 2 页
    const page2Btn = screen.getByRole('link', { name: '2' })
    fireEvent.click(page2Btn)

    expect(screen.getByText('技术架构文档-11.pdf')).toBeInTheDocument()
    expect(screen.getByText('技术架构文档-15.pdf')).toBeInTheDocument()
    expect(screen.queryByText('技术架构文档-1.pdf')).not.toBeInTheDocument()
  })

  it('概览按 config_id 解析模型绑定展示名，重排/摘要/图谱抽取配置生效可见', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: {
          active_index_revision_id: 3,
          config_revision: 7,
          model_bindings: [
            { role: 'embedding', config_id: 11, dimension: 1024 },
            { role: 'reranker', config_id: 22 },
            { role: 'summary', config_id: 33 },
            { role: 'graph_extract', config_id: 44 },
          ],
          index: {
            vector_database_id: 55,
            distance_metric: 'COSINE',
            hybrid_enabled: true,
            parent_child_enabled: true,
          },
          graph: { enabled: true, graph_store_id: 66, namespace: 'kb_1' },
        },
      },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseConfigOptions).mockReturnValue({
      data: {
        data: {
          embedding_models: [{ id: 11, model_display_name: 'text-embedding-v4' }],
          rerank_models: [{ id: 22, model_display_name: 'qwen3-rerank' }],
          llm_models: [
            { id: 33, model_display_name: 'DeepSeek-V4-Flash' },
            { id: 44, model_display_name: 'graph-extractor' },
          ],
          vector_databases: [{ id: 55, vector_db_name: 'dv', vector_db_display_name: '阿里云 DashVector 生产' }],
          graph_stores: [{ id: 66, name: '本地Neo4j' }],
        },
      },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    // 默认进入文档 Tab，切到概览查看当前配置
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '概览' })).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('tab', { name: '概览' }))

    await waitFor(() => {
      // 模型绑定：嵌入（含显式维度）/重排/摘要全部按配置展示，不再「未启用/未绑定」
      expect(screen.getByText('text-embedding-v4 · 1024 维')).toBeInTheDocument()
      expect(screen.getByText('qwen3-rerank')).toBeInTheDocument()
      expect(screen.getByText('DeepSeek-V4-Flash')).toBeInTheDocument()
    })

    // 存储与索引：实例名取管理页填写的展示名；维度与混合/父子检索生效可见
    expect(screen.getByText('阿里云 DashVector 生产')).toBeInTheDocument()
    expect(screen.getByText('1024 维')).toBeInTheDocument()
    expect(screen.getByText('混合检索 (Hybrid)')).toBeInTheDocument()
    expect(screen.getByText('父子分块')).toBeInTheDocument()

    // 图数据库绑定：实例名与图谱抽取 LLM 按配置展示
    expect(screen.getByText('本地Neo4j')).toBeInTheDocument()
    expect(screen.getByText('graph-extractor')).toBeInTheDocument()
  })

  it('图谱未开启时，图谱构建/图谱探索页签隐藏，仅展示概览、文档与索引页签', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: {
          active_index_revision_id: 3,
          graph: { enabled: false },
        },
      },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '概览' })).toBeInTheDocument()
    })

    // 图谱页签不可见，仅剩概览 / 文档 / 索引与迁移
    expect(screen.queryByRole('tab', { name: '图谱构建' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: '图谱探索' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['概览', '文档', '索引与迁移'])
  })

  it('切换到图谱探索页签，正确渲染嵌入式图谱探索视图并限定当前知识库', async () => {
    // 恢复默认配置（前序用例可能覆盖为图谱关闭），确保图谱页签可见
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: {
          active_index_revision_id: 3,
          config_revision: 7,
          graph: { enabled: true },
        },
      },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '图谱探索' })).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('tab', { name: '图谱探索' }))

    // 确认嵌入式图谱探索区域渲染
    expect(screen.getByTestId('g6-canvas')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: '图谱探索' })).toBeInTheDocument()
    expect(screen.getByText(/基于当前知识库「产品技术文档库」/)).toBeInTheDocument()
    expect(screen.getByText('图谱已就绪')).toBeInTheDocument()
  })
})
