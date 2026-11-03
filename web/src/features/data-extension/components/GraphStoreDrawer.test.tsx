/**
 * GraphStoreDrawer 单测（R5 凭据绑定收口契约）：
 * - 不再直接收集用户名/密码（无 type="password" 输入、无「用户名」字段）；
 * - 必须经「绑定凭据」选择器托管凭据库（basic 类型凭据）；
 * - neo4j（需鉴权引擎）未绑凭据时保存被拦截；
 * - 选择凭据后保存 payload 只带 credential_id，不携带任何明文密钥。
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { GraphStoreDrawer } from './GraphStoreDrawer'
import type { GraphStoreView } from '@/api/generated/model'

const neo4jType = {
  type: 'neo4j',
  display_name: 'Neo4j',
  runtime_ready: true,
  connection_fields: [
    { name: 'uri', required: true, default: 'bolt://localhost:7687', description: 'Bolt 连接地址' },
    { name: 'user', required: false, sensitive: true, description: '用户名（经凭据库提供）' },
    { name: 'password', required: true, sensitive: true, description: '密码（经凭据库提供）' },
    { name: 'database', required: false, default: 'neo4j', description: '数据库名' },
  ],
}

const editingRow = {
  id: 1,
  name: '本地Neo4j',
  engine_type: 'neo4j',
  uri: 'bolt://localhost:7687',
  database: 'neo4j',
  is_default: true,
  credential_id: 7,
  created_at: null,
  updated_at: null,
} as unknown as GraphStoreView

const createMutateAsync = vi.fn(
  async (_vars: { data: Record<string, unknown> }) => ({ data: { ...editingRow, id: 2, credential_id: null } }),
)
const updateMutateAsync = vi.fn(async () => ({ data: editingRow }))
const testMutateAsync = vi.fn(async () => ({ data: { ok: true, message: 'ok', latency_ms: 5 } }))

vi.mock('@/api/generated/model-management/model-management', () => {
  const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
  return {
    useListGraphStores: vi.fn(() => query({ items: [], total: 0, page: 1, size: 20 })),
    useListGraphStoreTypes: vi.fn(() => query([neo4jType])),
    useListBindableCredentials: vi.fn(() =>
      query([{ id: 7, name: 'Neo4j · 生产凭据', provider: 'neo4j', credential_type: 'basic', api_key_masked: null, status: 'active' }]),
    ),
    useListProviderOptions: vi.fn(() =>
      query([{ value: 'neo4j', label: 'Neo4j', capabilities: ['graph'], requires_auth: true, default_credential_type: 'basic' }]),
    ),
    useCreateGraphStore: vi.fn(() => ({ isPending: false, mutate: vi.fn(), mutateAsync: createMutateAsync })),
    useUpdateGraphStore: vi.fn(() => ({ isPending: false, mutate: vi.fn(), mutateAsync: updateMutateAsync })),
    useTestGraphStoreConnection: vi.fn(() => ({ isPending: false, mutate: vi.fn(), mutateAsync: testMutateAsync })),
  }
})

function renderDrawer(editing: GraphStoreView | null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <GraphStoreDrawer open onClose={vi.fn()} editing={editing} />
    </QueryClientProvider>,
  )
}

async function pickCredential() {
  fireEvent.click(screen.getByRole('button', { name: '绑定凭据' }))
  const option = await screen.findByRole('option', { name: /Neo4j · 生产凭据/ })
  fireEvent.click(option)
}

describe('GraphStoreDrawer · 凭据绑定收口', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('不直接收集账号密码：无密码输入框、无「用户名」字段，改为「绑定凭据」选择器', async () => {
    renderDrawer(null)
    await screen.findByDisplayValue('bolt://localhost:7687')
    expect(screen.queryByRole('password')).not.toBeInTheDocument()
    expect(document.querySelector('input[type="password"]')).toBeNull()
    expect(screen.queryByText('用户名')).not.toBeInTheDocument()
    expect(screen.queryByText('密码')).not.toBeInTheDocument()
    expect(screen.getByText('绑定凭据')).toBeInTheDocument()
  })

  it('需鉴权引擎未绑凭据时保存被拦截（不发起请求）', async () => {
    renderDrawer(null)
    await screen.findByDisplayValue('bolt://localhost:7687')
    fireEvent.change(screen.getByPlaceholderText('如：生产 Neo4j'), { target: { value: '生产 Neo4j' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    /* 名称/地址合法，唯一拦截点即凭据校验：未发起任何创建/更新请求 */
    expect(createMutateAsync).not.toHaveBeenCalled()
    expect(updateMutateAsync).not.toHaveBeenCalled()
  })

  it('选择凭据后保存：payload 只带 credential_id，不携带 user/password', async () => {
    renderDrawer(null)
    await screen.findByDisplayValue('bolt://localhost:7687')
    fireEvent.change(screen.getByPlaceholderText('如：生产 Neo4j'), { target: { value: '生产 Neo4j' } })
    await pickCredential()
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    await waitFor(() => expect(createMutateAsync).toHaveBeenCalledTimes(1))
    const payload = createMutateAsync.mock.calls[0][0].data as Record<string, unknown>
    expect(payload.credential_id).toBe(7)
    expect(payload.user).toBeUndefined()
    expect(payload.password).toBeUndefined()
  })

  it('编辑态回显当前绑定凭据（editing.credential_id → 选中项）', async () => {
    renderDrawer(editingRow)
    await screen.findByDisplayValue('本地Neo4j')
    await waitFor(() =>
      expect(screen.getByRole('button', { name: '绑定凭据' }).textContent).toContain('Neo4j · 生产凭据'),
    )
  })
})
