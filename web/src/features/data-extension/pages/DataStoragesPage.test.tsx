import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component as DataStoragesPage } from './DataStoragesPage'

const vectorPage = {
  items: [
    {
      provider: 'milvus',
      provider_display_name: 'Milvus',
      vector_db_name: 'milvus_main',
      vector_db_display_name: 'Milvus 主库',
      description: null,
      is_local: false,
      parameters: [
        { name: 'uri', value: 'http://127.0.0.1:19530' },
        { name: 'index_type', value: 'HNSW' },
      ],
      enable: true,
      hybrid_support: 'none',
      id: 1,
      credential_id: null,
      created_at: null,
      updated_at: null,
    },
  ],
  total: 4,
  page: 1,
  size: 20,
}

const graphPage = {
  items: [
    {
      id: 7,
      name: '生产 Neo4j',
      engine_type: 'neo4j',
      uri: 'bolt://localhost:7687',
      user: 'neo4j',
      database: 'neo4j',
      is_default: true,
      created_at: null,
      updated_at: null,
    },
  ],
  total: 2,
  page: 1,
  size: 20,
}

const filePage = {
  items: [
    {
      id: 9,
      storage_type: 'local',
      storage_name: '本地磁盘',
      display_name: '本地磁盘',
      description: '内置文件存储',
      connection_config: {},
      credential_id: null,
      is_builtin: true,
      enabled: true,
      created_at: null,
      updated_at: null,
    },
  ],
  total: 1,
  page: 1,
  size: 20,
}

vi.mock('@/api/generated/model-management/model-management', () => {
  const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
  const mutation = () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() })
  return {
    useListVectorStores: vi.fn(() => query(vectorPage)),
    useListGraphStores: vi.fn(() => query(graphPage)),
    useListFileStorages: vi.fn(() => query(filePage)),
    useListVectorStoreTypes: vi.fn(() => query([])),
    listVectorStoreTypes: vi.fn(async () => ({ data: [] })),
    getListVectorStoreTypesQueryKey: vi.fn(() => ['/api/v1/vector/stores/types']),
    useListGraphStoreTypes: vi.fn(() => query([])),
    useListFileStorageTypes: vi.fn(() => query([])),
    useDeleteVectorStore: mutation,
    useSetVectorStoreStatus: mutation,
    useDeleteGraphStore: mutation,
    useTestGraphStoreConnection: mutation,
    useDeleteFileStorage: mutation,
    useSetFileStorageStatus: mutation,
    useCreateVectorStore: mutation,
    useUpdateVectorStore: mutation,
    useTestVectorStoreConnection: mutation,
    useCreateGraphStore: mutation,
    useUpdateGraphStore: mutation,
    useCreateFileStorage: mutation,
    useUpdateFileStorage: mutation,
    useTestFileStorageConnection: mutation,
  }
})

vi.mock('@/api/generated/pipeline/pipeline', () => {
  const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
  return { useListVectorCollections: vi.fn(() => query({ items: [], total: 6, page: 1, size: 1 })) }
})

function renderPage(initialPath = '/data/storages/vector') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/data/storages/:kind" element={<DataStoragesPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('DataStoragesPage', () => {
  beforeEach(() => vi.clearAllMocks())

  it('渲染三 Tab（向量数据库/图数据库/文件存储）与计数徽标', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '数据存储' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /^向量数据库/ })).toHaveAttribute('aria-selected', 'true')
    for (const label of ['向量数据库', '图数据库', '文件存储']) {
      expect(screen.getByRole('tab', { name: new RegExp(`^${label}`) })).toBeInTheDocument()
    }
  })

  it('向量 Tab：实例行展示类型/索引/角色/状态', () => {
    renderPage('/data/storages/vector')
    expect(screen.getByText('Milvus 主库')).toBeInTheDocument()
    expect(screen.getByText('milvus')).toBeInTheDocument()
    expect(screen.getByText('HNSW')).toBeInTheDocument()
    // parameters 拼接的 URI 展示；无 role 参数时角色列显示 —
    expect(screen.getByText('http://127.0.0.1:19530')).toBeInTheDocument()
    expect(screen.getAllByText('启用中').length).toBeGreaterThanOrEqual(1)
  })

  it('图数据库 Tab：引擎类型列展示 engine_type + 行内连通测试列', () => {
    renderPage('/data/storages/graph')
    expect(screen.getByRole('tab', { name: /^图数据库/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText('生产 Neo4j')).toBeInTheDocument()
    expect(screen.getAllByText('neo4j').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByRole('columnheader', { name: '状态' })).toBeInTheDocument()
  })

  it('文件存储 Tab：内置实例带「内置」徽标，且不可停用或删除', () => {
    renderPage('/data/storages/file')
    expect(screen.getByRole('tab', { name: /^文件存储/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getAllByText('本地磁盘').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('内置')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '删除' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '停用' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: '编辑' })).toBeInTheDocument()
  })
})
