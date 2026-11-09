import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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
    useListKnowledgeBaseDocumentChunks: vi.fn(() => ({
      data: {
        data: { total: 0, items: [] },
      },
      isLoading: false,
      isFetching: false,
    })),
    useGetKnowledgeBaseAttempt: vi.fn(() => ({
      data: undefined,
      isLoading: false,
      isFetching: false,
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
  it('渲染五标签页签，按「概览、文档、图谱构建、图谱探索、索引修订」排序并默认激活文档', async () => {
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

    // 标签页严格按「概览、文档、图谱构建、图谱探索、索引修订」顺序排列
    const tabs = screen.getAllByRole('tab')
    expect(tabs.map((t) => t.textContent)).toEqual(['概览', '文档', '图谱构建', '图谱探索', '索引修订'])
    expect(screen.queryByRole('tab', { name: '文档加工' })).not.toBeInTheDocument()

    // 默认激活文档 Tab：工具栏含上传文档入口；概览需手动切换
    expect(screen.getByRole('tab', { name: '文档' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('button', { name: '上传文档' })).toBeInTheDocument()
    expect(screen.queryByText('当前配置')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '知识库配置' })).toBeInTheDocument()
  })

  it('上传文档以结构化 body 调用接口：file 为 File 实例而非字符串化 undefined', async () => {
    const mutateAsync = vi.fn().mockResolvedValue({ data: { attempt_id: 1 } })
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useUploadKnowledgeBaseDocument).mockReturnValue({
      mutateAsync,
      isPending: false,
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
      expect(screen.getByRole('button', { name: '上传文档' })).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: '上传文档' }))

    const uploadFile = new File(['# hello'], '架构说明.md', { type: 'text/markdown' })
    const fileInput = document.getElementById('kb-file-input') as HTMLInputElement
    fireEvent.change(fileInput, { target: { files: [uploadFile] } })

    fireEvent.click(screen.getByRole('button', { name: '开始上传与加工' }))

    await waitFor(() => {
      expect(mutateAsync).toHaveBeenCalledTimes(1)
    })
    const payload = mutateAsync.mock.calls[0][0] as {
      kbId: number
      data: { file: File; overrides_json?: string }
    }
    // 回归防护：data 必须是结构化 body（file 为 File 实例）。
    // 若把预构建 FormData 当 body 传入，生成端会 append('file', undefined)
    // 序列化为字符串 "undefined"，后端报 Expected UploadFile, received: <class 'str'>
    expect(payload.kbId).toBe(1)
    expect(payload.data).not.toBeInstanceOf(FormData)
    expect(payload.data.file).toBeInstanceOf(File)
    expect(payload.data.file.name).toBe('架构说明.md')
  })

  it('点击详情按钮打开文档详情抽屉（不再跳转已退役的 /pipeline/documents/:id 死路由）', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '微服务架构设计指南.pdf',
            file_extension: '.pdf',
            source_type: 'upload',
            folder_path: '/arch',
            tags: ['架构', '微服务'],
            bytes: 1048576,
            query_state: 'queryable',
            graph_state: 'completed',
            chunk_count: 42,
            version_no: 2,
            active_attempt_id: 201,
            current_version_id: 1,
            created_at: '2026-10-15T10:00:00Z',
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
            {/* 旧文档详情路由已退役：若仍然跳转则会渲染 404 兜底页 */}
            <Route path="*" element={<div>页面不存在</div>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole('button', { name: '详情' })).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: '详情' }))

    // 详情抽屉内容：文件信息 + 加工状态 + 版本来源 + 加工历史
    expect(screen.getByRole('heading', { name: '文档详情' })).toBeInTheDocument()
    expect(screen.getAllByText('微服务架构设计指南.pdf').length).toBeGreaterThan(0)
    expect(screen.getByText('加工状态')).toBeInTheDocument()
    expect(screen.getByText('版本与来源')).toBeInTheDocument()
    expect(screen.getByText('加工历史')).toBeInTheDocument()
    expect(screen.getByText('1.0 MB')).toBeInTheDocument()
    expect(screen.getAllByText('可查询').length).toBeGreaterThan(0)
    // 不发生路由跳转（未渲染 404 兜底）
    expect(screen.queryByText('页面不存在')).not.toBeInTheDocument()

    // 详情 → Trace 抽屉切换
    fireEvent.click(screen.getByRole('button', { name: '查看 Trace' }))
    expect(screen.getByRole('heading', { name: '加工流水与 Trace' })).toBeInTheDocument()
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
              { stage: 'parse', status: 'completed', duration_ms: 1200 },
              { stage: 'chunk', status: 'completed', duration_ms: 450 },
              { stage: 'embed', status: 'completed', duration_ms: 2100 },
              { stage: 'vector_index', status: 'completed', duration_ms: 600 },
              { stage: 'enrich_graph', status: 'completed', duration_ms: 1500 },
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
    expect(screen.getAllByText('解析').length).toBeGreaterThan(0)
    expect(screen.getAllByText('标准化与分块').length).toBeGreaterThan(0)
    expect(screen.getByText('嵌入')).toBeInTheDocument()
    expect(screen.getByText('富化与图谱')).toBeInTheDocument()
  })

  it('知识图谱未开启时，加工流水仅展示富化节点且 Trace 明细不含图谱阶段', async () => {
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
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '微服务架构设计指南.pdf',
            document_state: 'ready',
            graph_state: 'not_requested',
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
              { stage: 'parse', status: 'completed', duration_ms: 1200 },
              { stage: 'chunk', status: 'completed', duration_ms: 450 },
              { stage: 'embed', status: 'completed', duration_ms: 2100 },
              { stage: 'vector_index', status: 'completed', duration_ms: 600 },
              { stage: 'summary', status: 'completed', duration_ms: 800 },
              { stage: 'graph_extract', status: 'completed', duration_ms: 900 },
              { stage: 'graph_index', status: 'completed', duration_ms: 300 },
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
    fireEvent.click(screen.getByRole('button', { name: 'Trace' }))

    expect(screen.getByText('加工流程 (DAG)')).toBeInTheDocument()
    // 富化节点不再携带图谱语义；说明文案不含「图谱」
    expect(screen.getByText('富化')).toBeInTheDocument()
    expect(screen.queryByText('富化与图谱')).not.toBeInTheDocument()
    // Trace 明细过滤图谱阶段：5 个阶段（主链 + 摘要），图谱抽取/写入不出现
    expect(screen.getByText('5 个阶段')).toBeInTheDocument()
    expect(screen.queryByText('图谱实体抽取')).not.toBeInTheDocument()
    expect(screen.queryByText('图数据库写入')).not.toBeInTheDocument()
  })

  it('富化关闭的阶段（skipped）不再渲染：既不显示节点也不误标「排队中」', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: { graph: { enabled: false } },
      },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '关闭富化的文档.txt',
            document_state: 'ready',
            query_state: 'queryable',
            graph_state: 'not_requested',
            chunk_count: 42,
            active_attempt_id: 401,
            current_version_id: 1,
            updated_at: '2026-10-15T12:00:00Z',
          },
        ],
      },
      isLoading: false,
    } as any)
    // 后端口径：上传预建 Trace 与重跑重建 Trace 均把关闭的富化/图谱阶段标记为 skipped
    vi.mocked(pipelineModule.useListKnowledgeBaseAttempts).mockReturnValue({
      data: {
        data: [
          {
            id: 401,
            knowledge_base_id: 1,
            document_version_id: 1,
            status: 'queryable',
            is_active: true,
            created_at: '2026-10-15T12:00:00Z',
            stage_runs: [
              { stage: 'source_stored', status: 'succeeded', progress: 100 },
              { stage: 'parse', status: 'succeeded', progress: 100 },
              { stage: 'chunk', status: 'succeeded', progress: 100 },
              { stage: 'embed', status: 'succeeded', progress: 100 },
              { stage: 'vector_index', status: 'succeeded', progress: 100 },
              { stage: 'queryable', status: 'succeeded', progress: 100 },
              { stage: 'summary', status: 'skipped', error_code: 'disabled' },
              { stage: 'auto_tag', status: 'skipped', error_code: 'disabled' },
              { stage: 'questions', status: 'skipped', error_code: 'disabled' },
              { stage: 'graph_extract', status: 'skipped', error_code: 'disabled' },
              { stage: 'graph_index', status: 'skipped', error_code: 'disabled' },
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
      expect(screen.getByText('关闭富化的文档.txt')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Trace' }))

    expect(screen.getByText('加工流水与 Trace')).toBeInTheDocument()
    // Trace 明细只保留主链 6 阶段；skipped 的富化/图谱阶段整体不出现
    expect(screen.getByText('6 个阶段')).toBeInTheDocument()
    expect(screen.queryByText('摘要生成')).not.toBeInTheDocument()
    expect(screen.queryByText('自动标签')).not.toBeInTheDocument()
    expect(screen.queryByText('问题生成')).not.toBeInTheDocument()
    expect(screen.queryByText('图谱实体抽取')).not.toBeInTheDocument()
    expect(screen.queryByText('图数据库写入')).not.toBeInTheDocument()
    // 不得出现「排队中/等待调度」误导
    expect(screen.queryByText('排队中')).not.toBeInTheDocument()
    expect(screen.queryByText('等待调度')).not.toBeInTheDocument()
    // 富化全部关闭：DAG 不再展示富化节点，说明文案收敛为主链
    expect(screen.queryByText('富化')).not.toBeInTheDocument()
    expect(screen.getByText('主链完成后即可查询。')).toBeInTheDocument()
  })

  it('历史数据修复：状态滞留 queued 但冻结快照富化开关关闭的阶段不渲染（不得显示排队中）', async () => {
    // 旧重跑路径曾把关闭的富化阶段重建为 queued 落库；这些阶段永不执行，
    // 前端以 Attempt 冻结快照为准判定可见性，无论状态为何都不展示
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: { graph: { enabled: false } },
      },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '历史遗留数据.txt',
            document_state: 'ready',
            query_state: 'queryable',
            graph_state: 'not_requested',
            chunk_count: 42,
            active_attempt_id: 501,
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
            id: 501,
            knowledge_base_id: 1,
            document_version_id: 1,
            status: 'queryable',
            is_active: true,
            created_at: '2026-10-15T12:00:00Z',
            // 冻结快照：富化三件套与图谱全部关闭
            effective_config_snapshot: {
              enrichment: { summary: false, auto_tag: false, questions: false, graph: false },
            },
            stage_runs: [
              { stage: 'source_stored', status: 'succeeded', progress: 100 },
              { stage: 'parse', status: 'succeeded', progress: 100 },
              { stage: 'chunk', status: 'succeeded', progress: 100 },
              { stage: 'embed', status: 'succeeded', progress: 100 },
              { stage: 'vector_index', status: 'succeeded', progress: 100 },
              { stage: 'queryable', status: 'succeeded', progress: 100 },
              // 旧数据 bug：关闭的阶段状态滞留 queued
              { stage: 'summary', status: 'queued', progress: 0 },
              { stage: 'auto_tag', status: 'queued', progress: 0 },
              { stage: 'questions', status: 'queued', progress: 0 },
              { stage: 'graph_extract', status: 'queued', progress: 0 },
              { stage: 'graph_index', status: 'queued', progress: 0 },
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
      expect(screen.getByText('历史遗留数据.txt')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Trace' }))

    expect(screen.getByText('加工流水与 Trace')).toBeInTheDocument()
    // 仅主链 6 阶段可见；配置关闭的富化/图谱阶段即使状态是 queued 也不出现
    expect(screen.getByText('6 个阶段')).toBeInTheDocument()
    expect(screen.queryByText('摘要生成')).not.toBeInTheDocument()
    expect(screen.queryByText('自动标签')).not.toBeInTheDocument()
    expect(screen.queryByText('问题生成')).not.toBeInTheDocument()
    expect(screen.queryByText('图谱实体抽取')).not.toBeInTheDocument()
    expect(screen.queryByText('图数据库写入')).not.toBeInTheDocument()
    // 关键回归点：不得再出现「排队中/等待调度」
    expect(screen.queryByText('排队中')).not.toBeInTheDocument()
    expect(screen.queryByText('等待调度')).not.toBeInTheDocument()
    expect(screen.queryByText('富化')).not.toBeInTheDocument()
    expect(screen.getByText('主链完成后即可查询。')).toBeInTheDocument()
  })

  it('阶段失败时展示具体失败原因（attempt 级与阶段级）', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: { graph: { enabled: false } },
      },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '解析失败样例.pdf',
            document_state: 'failed',
            chunk_count: 0,
            active_attempt_id: 301,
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
            id: 301,
            knowledge_base_id: 1,
            document_version_id: 1,
            status: 'failed',
            is_active: true,
            error: { message: '嵌入模型调用超时（provider=Alibaba）：上游 504', at: '2026-10-15T12:01:00Z' },
            created_at: '2026-10-15T12:00:00Z',
            stage_runs: [
              { stage: 'parse', status: 'succeeded', progress: 100 },
              { stage: 'chunk', status: 'succeeded', progress: 100 },
              {
                stage: 'embed',
                status: 'failed',
                progress: 40,
                error_code: 'main_chain_failed',
                message: '嵌入模型调用超时（provider=Alibaba）：上游 504',
              },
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
      expect(screen.getByText('解析失败样例.pdf')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Trace' }))

    expect(screen.getByText('加工流水与 Trace')).toBeInTheDocument()
    // Attempt 级 + 阶段级失败原因均可见（概览提示块 + 明细行提示块）
    expect(screen.getByText('主链执行失败')).toBeInTheDocument()
    expect(screen.getAllByText('嵌入模型调用超时（provider=Alibaba）：上游 504').length).toBeGreaterThanOrEqual(2)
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

    // 图谱页签不可见，仅剩概览 / 文档 / 索引修订
    expect(screen.queryByRole('tab', { name: '图谱构建' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: '图谱探索' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['概览', '文档', '索引修订'])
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

  it('文档/图谱构建/索引页签提供刷新按钮，点击触发知识库域查询失效（概览除外）', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    // 重置前序用例遗留的列表 mock，保证图谱页签无逐行「构建图谱」按钮干扰
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: { data: { active_index_revision_id: 3, graph: { enabled: true } } },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: { data: [] },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseAttempts).mockReturnValue({
      data: { data: [] },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseGraphBuilds).mockReturnValue({
      data: { data: [] },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const invalidateSpy = vi.spyOn(client, 'invalidateQueries')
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

    // 文档页签：刷新 → invalidate 知识库域查询（documents/attempts/config 等前缀匹配）
    fireEvent.click(screen.getByRole('button', { name: '刷新' }))
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['/api/v1/knowledge-bases'] })

    // 图谱构建页签
    fireEvent.click(screen.getByRole('tab', { name: '图谱构建' }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: '构建图谱' })).toBeInTheDocument()
    })
    invalidateSpy.mockClear()
    fireEvent.click(screen.getByRole('button', { name: '刷新' }))
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['/api/v1/knowledge-bases'] })

    // 索引修订页签（迁移入口已随“配置保存后结构性锁定”方案移除）
    fireEvent.click(screen.getByRole('tab', { name: '索引修订' }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: '刷新' })).toBeInTheDocument()
    })
    invalidateSpy.mockClear()
    fireEvent.click(screen.getByRole('button', { name: '刷新' }))
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['/api/v1/knowledge-bases'] })
  })

  it('Trace 抽屉运行中显示自动刷新徽章、渲染轮询实时进度，并按阶段展示冻结快照的规则/参数明细', async () => {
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
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '微服务架构设计指南.pdf',
            file_extension: '.pdf',
            query_state: 'building',
            graph_state: 'running',
            chunk_count: 12,
            active_attempt_id: 201,
            current_version_id: 1,
            updated_at: '2026-11-04T09:00:00Z',
          },
        ],
      },
      isLoading: false,
    } as any)

    const attemptFixture = {
      id: 201,
      document_version_id: 1,
      index_revision_id: 3,
      status: 'running',
      fencing_token: 'fencing-token',
      queued_at: '2026-11-04T09:00:00Z',
      started_at: '2026-11-04T09:00:05Z',
      effective_config_snapshot: {
        parser: { pdf: { parsing_engine_id: 5, fallback_engine_id: 6, parameter_overrides: { dpi: 200 } } },
        chunk: {
          chunk_strategy_code: 'simple',
          chunk_params: { chunk_size: 800, chunk_overlap: 80 },
          overrides: { chunk_size: 512 },
        },
        enrichment: { summary: true, auto_tag: true, questions: false, graph: true },
        models: { summary: { config_id: 9 }, graph_extract: { config_id: 10 } },
      },
      resource_snapshot: {
        storage: { object_key: 'kb1/docs/架构说明.pdf', bytes: 1048576, checksum: 'sha256-abcdef1234567890abcdef' },
        index_revision: { id: 3, revision: 3, config_revision: 7, compatibility_fingerprint: 'fp-abc123def456ghi789jk' },
        collection: {
          physical_name: 'kb_1_r3',
          dimension: 1024,
          distance_metric: 'COSINE',
          provider: 'milvus',
          vector_db_name: 'Milvus · 生产',
        },
        embedding: {
          config_id: 2,
          provider: 'dashscope',
          model_name: 'text-embedding-v4',
          dimension: 1024,
          max_input_length: 8192,
        },
        graph: { graph_store_id: 4, namespace: 'kb_1' },
      },
      stage_runs: [
        { stage: 'source_stored', status: 'succeeded', progress: 100, retry_count: 0 },
        {
          stage: 'parse',
          status: 'succeeded',
          progress: 100,
          retry_count: 0,
          artifacts: [
            {
              artifact_type: 'parse_output',
              storage_uri: '/tmp/loaded/9f2c.jsonl',
              metadata: { loader: 'pymupdf_loader', file_path: '/tmp/loaded/9f2c.jsonl' },
            },
          ],
        },
        {
          stage: 'chunk',
          status: 'succeeded',
          progress: 100,
          retry_count: 0,
          artifacts: [
            {
              artifact_type: 'chunk_output',
              storage_uri: '/tmp/chunks/9f2c.jsonl',
              metadata: { item_count: 42, strategy: 'simple', file_path: '/tmp/chunks/9f2c.jsonl' },
            },
          ],
        },
        { stage: 'embed', status: 'running', progress: 55, retry_count: 0, started_at: '2026-11-04T09:00:10Z' },
        { stage: 'vector_index', status: 'queued', progress: 0, retry_count: 0 },
        { stage: 'queryable', status: 'queued', progress: 0, retry_count: 0 },
        { stage: 'summary', status: 'queued', progress: 0, retry_count: 0 },
        { stage: 'graph_extract', status: 'queued', progress: 0, retry_count: 0 },
        { stage: 'graph_index', status: 'queued', progress: 0, retry_count: 0 },
      ],
    }
    vi.mocked(pipelineModule.useListKnowledgeBaseAttempts).mockReturnValue({
      data: { data: [attemptFixture] },
      isLoading: false,
    } as any)
    // 模拟单点轮询返回的最新执行事实（嵌入阶段 55%）
    vi.mocked(pipelineModule.useGetKnowledgeBaseAttempt).mockReturnValue({
      data: { data: attemptFixture },
      isLoading: false,
      isFetching: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const invalidateSpy = vi.spyOn(client, 'invalidateQueries')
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
      expect(screen.getByText('微服务架构设计指南.pdf')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Trace' }))

    const drawer = screen.getByRole('dialog', { name: '加工流水与 Trace' })

    // 运行中 → 自动刷新活性徽章 + 抽屉手动刷新入口
    expect(within(drawer).getByText('自动刷新 · 2s')).toBeInTheDocument()
    expect(within(drawer).getByRole('button', { name: '刷新' })).toBeInTheDocument()

    // 轮询数据驱动实时进度渲染（嵌入阶段执行中 · 55%）
    expect(within(drawer).getByText('正在执行 · 55%')).toBeInTheDocument()

    // 阶段明细：冻结快照中的分块规则/参数（覆写合并生效）
    expect(within(drawer).getByText('递归文本切块 · simple')).toBeInTheDocument()
    expect(within(drawer).getByText('512（覆写）')).toBeInTheDocument()
    expect(within(drawer).getByText('解析引擎 #5 · 备选 #6 · 参数覆写 1 项')).toBeInTheDocument()

    // 嵌入规则/参数（config options 为空 → 回退 provider · model_name）
    expect(within(drawer).getByText('dashscope · text-embedding-v4')).toBeInTheDocument()
    expect(within(drawer).getByText('8192 tokens')).toBeInTheDocument()

    // 向量规则/参数/写入的向量库
    expect(within(drawer).getByText('Milvus · 生产（milvus）')).toBeInTheDocument()
    expect(within(drawer).getByText('kb_1_r3')).toBeInTheDocument()
    expect(within(drawer).getByText('COSINE（余弦相似度）')).toBeInTheDocument()

    // 索引规则/参数（修订、配置代次、兼容指纹）
    expect(within(drawer).getAllByText('r3').length).toBeGreaterThan(0)
    expect(within(drawer).getByText('fp-abc123def456ghi78…')).toBeInTheDocument()

    // 阶段产物：产物类型 / 数量 / 存储位置（trace[stage].artifacts）
    expect(within(drawer).getByText('解析产物')).toBeInTheDocument()
    expect(within(drawer).getByText('pymupdf_loader')).toBeInTheDocument()
    expect(within(drawer).getByText('分块产物')).toBeInTheDocument()
    expect(within(drawer).getByText('42 条')).toBeInTheDocument()

    // 抽屉手动刷新 → 触发知识库域查询失效
    invalidateSpy.mockClear()
    fireEvent.click(within(drawer).getByRole('button', { name: '刷新' }))
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['/api/v1/knowledge-bases'] })
  })

  it('重跑沿用（resumed）阶段不误标本次耗时：DAG 显示「完成 · 沿用」，继承的时间戳不渲染成耗时', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: { active_index_revision_id: 3, graph: { enabled: true } },
      },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '微服务架构设计指南.pdf',
            file_extension: '.pdf',
            query_state: 'building',
            chunk_count: 42,
            active_attempt_id: 201,
            current_version_id: 1,
            updated_at: '2026-11-04T09:00:00Z',
          },
        ],
      },
      isLoading: false,
    } as any)

    // parse/chunk 为沿用阶段：时间戳继承自旧 Attempt（相隔 2h4m），
    // embed 为本次真实执行（3m20s）——沿用阶段不应把 2h4m 渲染成耗时
    const attemptFixture = {
      id: 201,
      document_version_id: 1,
      index_revision_id: 3,
      status: 'running',
      effective_config_snapshot: {
        chunk: { chunk_strategy_code: 'simple', chunk_params: {}, overrides: {} },
        enrichment: { summary: true, auto_tag: true, questions: false, graph: true },
      },
      resource_snapshot: {},
      chunk_effective: {
        chunk_code: 'simple',
        chunk_name: '递归切块',
        chunk_params: { chunk_size: 1000, chunk_overlap: 200, is_separator_regex: false, merge_chunks: true },
        total: 12322,
      },
      stage_runs: [
        { stage: 'source_stored', status: 'succeeded', progress: 100, retry_count: 0 },
        {
          stage: 'parse',
          status: 'succeeded',
          progress: 100,
          retry_count: 0,
          resumed: true,
          started_at: '2026-11-04T07:00:00Z',
          finished_at: '2026-11-04T09:04:00Z',
        },
        {
          stage: 'chunk',
          status: 'succeeded',
          progress: 100,
          retry_count: 0,
          resumed: true,
          started_at: '2026-11-04T07:00:00Z',
          finished_at: '2026-11-04T09:04:00Z',
        },
        {
          stage: 'embed',
          status: 'succeeded',
          progress: 100,
          retry_count: 0,
          started_at: '2026-11-04T09:00:00Z',
          finished_at: '2026-11-04T09:03:20Z',
        },
        { stage: 'vector_index', status: 'running', progress: 30, retry_count: 0 },
      ],
    }
    vi.mocked(pipelineModule.useListKnowledgeBaseAttempts).mockReturnValue({
      data: { data: [attemptFixture] },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useGetKnowledgeBaseAttempt).mockReturnValue({
      data: { data: attemptFixture },
      isLoading: false,
      isFetching: false,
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
      expect(screen.getByText('微服务架构设计指南.pdf')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Trace' }))

    const drawer = screen.getByRole('dialog', { name: '加工流水与 Trace' })

    // DAG 步进器：沿用阶段标「完成 · 沿用」而非继承耗时
    expect(within(drawer).getAllByText('完成 · 沿用').length).toBeGreaterThan(0)
    // 本次真实执行的 embed 阶段仍显示耗时
    expect(within(drawer).getByText('完成 · 3m20s')).toBeInTheDocument()
    // 继承的 2h4m 不得出现在 DAG 与 Trace 任何位置
    expect(within(drawer).queryByText('2h4m')).not.toBeInTheDocument()
    expect(within(drawer).queryByText('完成 · 2h4m')).not.toBeInTheDocument()

    // Trace 明细：沿用徽章 + 阶段完成文案，无耗时徽章
    expect(within(drawer).getAllByText('沿用上次产物').length).toBeGreaterThan(0)

    // 阶段明细：实际生效的切块参数（chunk_effective 优先，中文标签）
    expect(within(drawer).getByText('块大小')).toBeInTheDocument()
    expect(within(drawer).getByText('1000')).toBeInTheDocument()
    expect(within(drawer).getByText('重叠大小')).toBeInTheDocument()
    expect(within(drawer).getByText('200')).toBeInTheDocument()
    expect(within(drawer).getByText('12,322 条')).toBeInTheDocument()
  })

  it('文档详情「加工产物 → 查看切块」进入分页切块浏览，可返回详情', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: {
        data: [
          {
            id: 101,
            title: '微服务架构设计指南.pdf',
            file_extension: '.pdf',
            query_state: 'queryable',
            chunk_count: 12322,
            active_attempt_id: 201,
            current_version_id: 1,
            updated_at: '2026-11-04T09:00:00Z',
          },
        ],
      },
      isLoading: false,
    } as any)
    vi.mocked(pipelineModule.useListKnowledgeBaseDocumentChunks).mockReturnValue({
      data: {
        data: {
          document_id: 101,
          document_version_id: 1,
          attempt_id: 201,
          chunk_code: 'simple',
          chunk_name: '递归切块',
          chunk_params: { chunk_size: 1000, chunk_overlap: 200, is_separator_regex: false, merge_chunks: true },
          total: 12322,
          page: 1,
          page_size: 20,
          items: [
            { seq: 1, id: 'doc1_1', content: '书名：凡人修仙传\n作者：忘语', word_count: 106, token_count: 118, parent_id: null },
            { seq: 2, id: 'doc1_2', content: '二愣子睁大着双眼，直直望着茅草和烂泥糊成的黑屋顶。', word_count: 960, token_count: 1228, parent_id: null },
          ],
        },
      },
      isLoading: false,
      isFetching: false,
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
      expect(screen.getByText('微服务架构设计指南.pdf')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: '详情' }))

    const drawer = screen.getByRole('dialog', { name: '文档详情' })

    // 加工产物区：切块产物条目 + 查看入口
    expect(within(drawer).getByText('加工产物')).toBeInTheDocument()
    expect(within(drawer).getByText('查看切块')).toBeInTheDocument()

    // 进入切块浏览视图
    fireEvent.click(within(drawer).getByText('查看切块'))
    expect(within(drawer).getAllByText('切块内容').length).toBeGreaterThan(0)
    expect(within(drawer).getByText('切块参数（实际生效）')).toBeInTheDocument()
    expect(within(drawer).getAllByText('块大小').length).toBeGreaterThan(0)
    expect(within(drawer).getAllByText('1000').length).toBeGreaterThan(0)
    expect(within(drawer).getByText('12,322 块')).toBeInTheDocument()
    expect(within(drawer).getByText(/书名：凡人修仙传/)).toBeInTheDocument()
    expect(within(drawer).getByText('#2')).toBeInTheDocument()
    // 分页器信息
    expect(within(drawer).getAllByText(/第 1 \/ 617 页/).length).toBeGreaterThan(0)

    // 返回文档详情
    fireEvent.click(within(drawer).getByRole('button', { name: '返回文档详情' }))
    expect(within(drawer).getByText('加工状态')).toBeInTheDocument()
    expect(within(drawer).queryByText('切块参数（实际生效）')).not.toBeInTheDocument()
  })

  it('加工中文档的索引进度条渲染真实阶段进度而非写死 60%', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: {
        data: {
          active_index_revision_id: 3,
          graph: { enabled: true },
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
            file_extension: '.pdf',
            query_state: 'building',
            active_attempt_id: 201,
            current_version_id: 1,
            updated_at: '2026-11-04T09:00:00Z',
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
            document_version_id: 1,
            index_revision_id: 3,
            status: 'running',
            stage_runs: [
              { stage: 'parse', status: 'succeeded', progress: 100, retry_count: 0 },
              { stage: 'embed', status: 'running', progress: 34, retry_count: 0 },
            ],
          },
        ],
      },
      isLoading: false,
    } as any)

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const { container } = render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByText('微服务架构设计指南.pdf')).toBeInTheDocument()
    })
    const bar = container.querySelector('.timeline.active > i') as HTMLElement | null
    expect(bar).not.toBeNull()
    expect(bar?.style.width).toBe('34%')
  })

  it('未配置的知识库：上传入口禁用、空态引导配置，并自动打开配置侧栏', async () => {
    const pipelineModule = await import('@/api/generated/pipeline/pipeline')
    // 配置行不存在（轻量创建后未保存配置）：isSuccess=true 表示查询已落定
    vi.mocked(pipelineModule.useGetKnowledgeBaseConfig).mockReturnValue({
      data: undefined,
      isLoading: false,
      isSuccess: true,
    } as any)
    // 前序用例可能覆盖文档列表 mock（跨用例残留），显式归零以渲染空态引导
    vi.mocked(pipelineModule.useListKnowledgeBaseDocuments).mockReturnValue({
      data: { data: [] },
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

    // 上传按钮禁用（配置前置门槛；自动打开的配置侧栏会将页面标记
    // aria-hidden，故以 hidden: true 查询）
    await waitFor(() => {
      expect(screen.getByRole('button', { name: '上传文档', hidden: true })).toBeDisabled()
    })

    // 空态引导：不展示「立即上传文档」，改为「前往知识库配置」
    expect(screen.queryByRole('button', { name: '立即上传文档', hidden: true })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: '前往知识库配置', hidden: true })).toBeInTheDocument()

    // 未配置 → 首次进入工作台自动打开「管理知识库配置」侧栏
    await waitFor(() => {
      expect(screen.getByText('管理知识库配置')).toBeInTheDocument()
    })
  })
})
