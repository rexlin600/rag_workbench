import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within, fireEvent } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component } from './GraphExplorePage'

/* ---- generated hooks 全量 mock（AxiosResponse 形状：{ data: payload }） ---- */
vi.mock('@/api/generated/graph/graph', () => ({
  useGetGraphStatus: vi.fn(),
  useGetGraphSubgraph: vi.fn(),
  useGetGraphEntity: vi.fn(),
  useListGraphEntities: vi.fn(),
  useListGraphVocabulary: vi.fn(),
  useGetGraphVocabularyDefaults: vi.fn(),
  useUpdateGraphEntity: vi.fn(),
  useDeleteGraphEntity: vi.fn(),
  useMergeGraphEntities: vi.fn(),
  useDeleteGraphRelation: vi.fn(),
  useCreateGraphVocabularyType: vi.fn(),
  useDeleteGraphVocabularyType: vi.fn(),
  useSetGraphVocabularyTypeStatus: vi.fn(),
  getGetGraphSubgraphQueryKey: vi.fn(() => ['/api/v1/graph/subgraph']),
  getGetGraphEntityQueryKey: vi.fn((id: string) => [`/api/v1/graph/entities/${id}`]),
  getListGraphEntitiesQueryKey: vi.fn(() => ['/api/v1/graph/entities']),
  getListGraphVocabularyQueryKey: vi.fn(() => ['/api/v1/graph/vocabulary']),
}))

/* ---- G6 画布 mock（canvas 环境不可用） ---- */
vi.mock('@/features/graph/components/G6Graph', () => ({
  G6Graph: (props: { nodes: { id: string }[] }) => (
    <div data-testid="g6-canvas" data-node-count={props.nodes.length} />
  ),
}))

import {
  useGetGraphStatus,
  useGetGraphSubgraph,
  useGetGraphEntity,
  useListGraphEntities,
  useListGraphVocabulary,
  useGetGraphVocabularyDefaults,
  useUpdateGraphEntity,
  useDeleteGraphEntity,
  useMergeGraphEntities,
  useDeleteGraphRelation,
  useCreateGraphVocabularyType,
  useDeleteGraphVocabularyType,
  useSetGraphVocabularyTypeStatus,
} from '@/api/generated/graph/graph'

const entities = [
  {
    id: 'ent_graphrag',
    name: 'GraphRAG',
    type: '技术',
    aliases: ['Graph RAG'],
    description: '微软提出的图谱增强检索框架。',
    sources: [{ doc_id: 'doc-12', chunk_id: 'chk-102', quote: null }],
  },
  {
    id: 'ent_lightrag',
    name: 'LightRAG',
    type: '技术',
    aliases: [],
    description: '轻量图谱增强检索。',
    sources: [],
  },
  {
    id: 'ent_milvus',
    name: 'Milvus',
    type: '产品',
    aliases: ['Zilliz'],
    description: '向量数据库。',
    sources: [],
  },
]

const relations = [
  {
    id: 'rel-1',
    type: '对比',
    from_entity_id: 'ent_graphrag',
    to_entity_id: 'ent_lightrag',
    from_name: 'GraphRAG',
    to_name: 'LightRAG',
    confidence: 0.9,
  },
  {
    id: 'rel-2',
    type: '存储于',
    from_entity_id: 'ent_graphrag',
    to_entity_id: 'ent_milvus',
    from_name: 'GraphRAG',
    to_name: 'Milvus',
    confidence: 0.8,
  },
]

const vocabulary = [
  { id: 1, kind: 'entity', label: '技术', origin: 'manual', enabled: true, status: 'promoted', display_config: { color: '#0ea5e9', shape: 'rect' } },
  { id: 2, kind: 'entity', label: '产品', origin: 'manual', enabled: true, status: 'promoted', display_config: { color: '#22c55e', shape: 'circle' } },
  { id: 3, kind: 'relation', label: '对比', origin: 'observed', enabled: true, status: 'observed' },
]

function mockHooks(overrides?: { ready?: boolean }) {
  vi.mocked(useGetGraphStatus).mockReturnValue({
    data: { data: { collection: '产品技术文档库', ready: overrides?.ready ?? true, document_count: 24, entity_count: 8214, relation_count: 21306 } },
    isPending: false,
    isError: false,
  } as never)
  vi.mocked(useGetGraphSubgraph).mockReturnValue({
    data: { data: { entities, relations } },
    isFetching: false,
  } as never)
  vi.mocked(useGetGraphEntity).mockReturnValue({ data: undefined } as never)
  vi.mocked(useListGraphEntities).mockReturnValue({ data: undefined, isFetching: false } as never)
  vi.mocked(useListGraphVocabulary).mockReturnValue({ data: { data: vocabulary } } as never)
  vi.mocked(useGetGraphVocabularyDefaults).mockReturnValue({ data: { data: [] } } as never)
  const mut = { isPending: false, mutate: vi.fn(), mutateAsync: vi.fn().mockResolvedValue({}) }
  vi.mocked(useUpdateGraphEntity).mockReturnValue(mut as never)
  vi.mocked(useDeleteGraphEntity).mockReturnValue(mut as never)
  vi.mocked(useMergeGraphEntities).mockReturnValue(mut as never)
  vi.mocked(useDeleteGraphRelation).mockReturnValue(mut as never)
  vi.mocked(useCreateGraphVocabularyType).mockReturnValue(mut as never)
  vi.mocked(useDeleteGraphVocabularyType).mockReturnValue(mut as never)
  vi.mocked(useSetGraphVocabularyTypeStatus).mockReturnValue(mut as never)
}

function renderPage(entry = '/graph/explore') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route path="/graph/explore" element={<Component />} />
          <Route path="/graph/schema/:libraryId" element={<Component />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('GraphExplorePage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockHooks()
    try {
      window.localStorage?.clear()
    } catch {
      /* 环境无 localStorage */
    }
  })

  it('就绪态渲染三栏：筛选 / 画布 HUD / 详情，自动选中度数最大实体', async () => {
    renderPage()

    // 左栏：类型筛选 + 图例 + 度数范围
    expect(await screen.findByText('实体类型')).toBeVisible()
    expect(screen.getByLabelText('搜索实体 / 关系，按 Enter 定位')).toBeInTheDocument()
    expect(screen.getByLabelText('最小度数')).toHaveValue(1)
    expect(screen.getByText('图例')).toBeVisible()

    // 中栏：HUD 采样统计 + G6 画布（3 节点）
    expect(screen.getByText(/节点 8,214 · 边 21,306 · 渲染 3（采样 ≤200）/)).toBeVisible()
    expect(screen.getByTestId('g6-canvas')).toHaveAttribute('data-node-count', '3')

    // 右栏：自动选中度数最大实体 GraphRAG（度 2 > 其他）
    expect(await screen.findByText('GraphRAG')).toBeVisible()
    expect(screen.getAllByText('对比').length).toBeGreaterThan(0)
    expect(screen.getByText('以此为起点提问')).toBeVisible()
    expect(screen.getByText('展开邻居')).toBeVisible()
  })

  it('关联关系行展示方向与类型，可切换选中实体', async () => {
    renderPage()
    const detail = await screen.findByText('GraphRAG')
    expect(detail).toBeVisible()

    // 两条关联关系（→ LightRAG 对比 / → Milvus 存储于）
    expect(screen.getByText('LightRAG')).toBeVisible()
    expect(screen.getByText('Milvus')).toBeVisible()

    fireEvent.click(screen.getByText('LightRAG'))
    // 切换后右栏标题仍含 LightRAG（详情标题）
    await waitFor(() => expect(screen.getAllByText('LightRAG').length).toBeGreaterThan(0))
  })

  it('Schema 管理抽屉：点击打开，展示实体/关系类型词表', async () => {
    renderPage()
    await screen.findByText('GraphRAG')

    fireEvent.click(screen.getByRole('button', { name: /Schema 管理/ }))
    const drawer = await screen.findByRole('dialog', { name: /图谱 Schema/ })
    expect(within(drawer).getByText('实体类型')).toBeVisible()
    expect(within(drawer).getByText('关系类型')).toBeVisible()
    // 词表行：技术 / 产品 / 对比（observed 徽章）
    expect(within(drawer).getAllByText('技术').length).toBeGreaterThan(0)
    expect(within(drawer).getByText('observed')).toBeVisible()
    expect(within(drawer).getByRole('button', { name: '应用变更' })).toBeVisible()
  })

  it('/graph/schema/:libraryId 路由默认打开 Schema 抽屉', async () => {
    renderPage('/graph/schema/lib-demo')
    expect(await screen.findByRole('dialog', { name: /图谱 Schema/ })).toBeVisible()
  })

  it('图谱未就绪时展示空态并引导前往知识库', async () => {
    mockHooks({ ready: false })
    renderPage()
    expect(await screen.findByText('产品技术文档库 尚未构建图谱')).toBeVisible()
    expect(screen.getByRole('link', { name: '前往知识库' })).toHaveAttribute('href', '/pipeline/libraries')
  })
})
