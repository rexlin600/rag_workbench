/**
 * VectorDrawer 单测：三步向导合并为单页后的契约——
 * 一页渲染连接参数 + 索引参数两组 schema 字段（boolean→开关、enum→下拉、
 * number→数字框）、敏感字段不回显不出表单、保存时按 schema 归一参数值。
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { VectorDrawer } from './VectorDrawer'
import type { VectorStoreView } from '@/api/generated/model'

const milvusType = {
  type: 'milvus',
  display_name: 'Milvus',
  description: 'Milvus / Zilliz Cloud（已适配检索引擎）',
  runtime_ready: true,
  connection_fields: [
    { name: 'host', label: '主机', required: true, default: 'localhost', description: 'Host' },
    { name: 'port', label: '端口', type: 'number', required: false, default: 19530, description: 'Port' },
    { name: 'db_name', label: '数据库名', required: false, default: 'default' },
    { name: 'username', label: '用户名', required: false, sensitive: true },
    { name: 'password', label: '密码', required: false, sensitive: true },
    { name: 'secure', label: 'TLS 加密', type: 'boolean', required: false, default: false },
  ],
  index_fields: [
    { name: 'dimension', label: '向量维度', type: 'number', required: true, default: 768, enum: [384, 768, 1024] },
    { name: 'metric_type', label: '距离度量', required: true, default: 'COSINE', enum: ['COSINE', 'L2', 'IP'] },
    { name: 'index_type', label: '索引类型', required: false, default: 'AUTOINDEX', enum: ['AUTOINDEX', 'HNSW', 'IVF_FLAT', 'FLAT'] },
  ],
}

const editingRow = {
  provider: 'milvus',
  provider_display_name: 'Milvus',
  vector_db_name: 'milvus_main',
  vector_db_display_name: 'Milvus 主库',
  description: null,
  is_local: false,
  parameters: [
    { name: 'host', value: '10.0.0.8' },
    { name: 'port', value: 19530 },
    { name: 'db_name', value: 'default' },
    { name: 'secure', value: true },
    { name: 'dimension', value: 768 },
    { name: 'metric_type', value: 'COSINE' },
    { name: 'index_type', value: 'HNSW' },
  ],
  enable: true,
  hybrid_support: 'none',
  id: 1,
  credential_id: null,
  created_at: null,
  updated_at: null,
} as unknown as VectorStoreView

const updateMutateAsync = vi.fn(
  async (_vars: { provider: string; db: string; data: Record<string, unknown> }) => ({ data: editingRow }),
)
const createMutateAsync = vi.fn(async (_data: Record<string, unknown>) => ({ data: editingRow }))

/* useStableQuery 的 localCache 透传 mock：隔离用例间的目录缓存 */
vi.mock('@/lib/localCache', () => ({
  cacheGet: vi.fn(() => undefined),
  cacheSet: vi.fn(),
}))

vi.mock('@/api/generated/model-management/model-management', () => {
  const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
  return {
    useListVectorStores: vi.fn(() => query({ items: [], total: 0, page: 1, size: 20 })),
    useListBindableCredentials: vi.fn(() => query([])),
    useListProviderOptions: vi.fn(() => query([])),
    listVectorStoreTypes: vi.fn(async () => ({ data: [milvusType] })),
    getListVectorStoreTypesQueryKey: vi.fn(() => ['/api/v1/vector/stores/types']),
    useUpdateVectorStore: vi.fn(() => ({ isPending: false, mutate: vi.fn(), mutateAsync: updateMutateAsync })),
    useCreateVectorStore: vi.fn(() => ({ isPending: false, mutate: vi.fn(), mutateAsync: createMutateAsync })),
    useTestVectorStoreConnection: vi.fn(() => ({
      isPending: false,
      mutate: vi.fn(),
      mutateAsync: vi.fn(async () => ({ data: { ok: true, message: 'ok', latency_ms: 5 } })),
    })),
  }
})

function renderDrawer(editing: VectorStoreView | null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <VectorDrawer open onClose={vi.fn()} editing={editing} />
    </QueryClientProvider>,
  )
}

describe('VectorDrawer · 单页全参数表单', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('编辑态一页渲染连接 + 高级设置（已有索引参数自动展开），无向导步骤', async () => {
    renderDrawer(editingRow)
    // 类型目录异步加载：等高级设置区出现（schema 就绪的标志）再断言
    const toggle = await screen.findByRole('button', { name: /高级设置/ })
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('编辑向量库配置')).toBeInTheDocument()
    expect(screen.getByText('连接参数')).toBeInTheDocument()
    // 单页化：不再有「下一步 / 上一步」向导按钮与步骤条
    expect(screen.queryByRole('button', { name: /下一步/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /上一步/ })).not.toBeInTheDocument()
    // boolean → 开关（TLS 加密，标签中文化）；number → 数字框回显；enum → 下拉选中值（HNSW/COSINE）
    expect(screen.getByRole('switch', { name: 'TLS 加密' })).toBeChecked()
    expect(screen.getByText('主机')).toBeInTheDocument()
    expect(screen.getByText('向量维度')).toBeInTheDocument()
    expect(screen.getByDisplayValue('19530')).toBeInTheDocument()
    expect(screen.getByDisplayValue('10.0.0.8')).toBeInTheDocument()
    expect(screen.getByText('HNSW')).toBeInTheDocument()
    expect(screen.getByText('COSINE')).toBeInTheDocument()
  })

  it('敏感字段不出现在表单：不渲染输入框，引导经凭据库绑定', async () => {
    renderDrawer(editingRow)
    expect(await screen.findByText(/为敏感参数/)).toBeInTheDocument()
    expect(screen.getByText('绑定凭据')).toBeInTheDocument()
  })

  it('保存：参数按 schema 归一（数值/布尔）后随请求落 parameters', async () => {
    renderDrawer(editingRow)
    await screen.findByRole('button', { name: /高级设置/ })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    await waitFor(() => expect(updateMutateAsync).toHaveBeenCalledTimes(1))
    const payload = updateMutateAsync.mock.calls[0][0].data
    const params = Object.fromEntries(
      (payload.parameters as Array<{ name: string; value: unknown }>).map((p) => [p.name, p.value]),
    )
    expect(params.host).toBe('10.0.0.8')
    expect(params.port).toBe(19530)
    expect(params.secure).toBe(true)
    expect(params.dimension).toBe(768)
    expect(params.index_type).toBe('HNSW')
    // 敏感字段不回传
    expect(params.password).toBeUndefined()
    expect(params.username).toBeUndefined()
  })

  it('高级设置收起后保存：索引参数不随请求提交（走引擎默认）', async () => {
    renderDrawer(editingRow)
    const toggle = await screen.findByRole('button', { name: /高级设置/ })
    fireEvent.click(toggle) // 收起
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    await waitFor(() => expect(updateMutateAsync).toHaveBeenCalledTimes(1))
    const payload = updateMutateAsync.mock.calls[0][0].data
    const names = (payload.parameters as Array<{ name: string }>).map((p) => p.name)
    expect(names).toContain('host')
    expect(names).not.toContain('dimension')
    expect(names).not.toContain('index_type')
  })

  it('新建态未选类型：不渲染参数区，直接创建被拦截', () => {
    renderDrawer(null)
    expect(screen.getByText('新建向量库配置')).toBeInTheDocument()
    expect(screen.queryByText('连接参数')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /高级设置/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '创建' }))
    expect(createMutateAsync).not.toHaveBeenCalled()
  })
})
