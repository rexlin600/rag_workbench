import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component as CredentialsPage } from './CredentialsPage'

const rows = [
  {
    id: 1,
    name: 'OpenAI · 生产密钥',
    provider: 'openai',
    credential_type: 'api_key' as const,
    api_key_masked: 'sk-***81b4',
    access_key_masked: null,
    secret_key_masked: null,
    status: 'active' as const,
    rotated_at: null,
    created_at: '2026-09-12T10:08:00Z',
  },
  {
    id: 2,
    name: '火山方舟 AK/SK',
    provider: 'volcano',
    credential_type: 'ak_sk' as const,
    api_key_masked: null,
    access_key_masked: 'AKLT-***3F2',
    secret_key_masked: 'SK***9B',
    status: 'archived' as const,
    rotated_at: '2026-10-06T19:55:00Z',
    created_at: '2026-10-06T19:55:00Z',
  },
  {
    id: 3,
    name: 'DashVector · 未填接入点',
    provider: 'dashvector',
    credential_type: 'api_key' as const,
    api_key_masked: 'sk-***0003',
    access_key_masked: null,
    secret_key_masked: null,
    endpoint: null,
    status: 'active' as const,
    rotated_at: null,
    created_at: '2026-10-08T09:00:00Z',
  },
  {
    id: 4,
    name: 'DashVector · 生产',
    provider: 'dashvector',
    credential_type: 'api_key' as const,
    api_key_masked: 'sk-***0004',
    access_key_masked: null,
    secret_key_masked: null,
    endpoint: 'vrs-abc.api-server.dashvector.cn-hangzhou.aliyuncs.com',
    status: 'active' as const,
    rotated_at: null,
    created_at: '2026-10-08T09:30:00Z',
  },
  {
    id: 5,
    name: 'Tavily · 联网搜索',
    provider: 'tavily',
    credential_type: 'api_key' as const,
    api_key_masked: 'tvly-***005',
    access_key_masked: null,
    secret_key_masked: null,
    status: 'active' as const,
    rotated_at: null,
    created_at: '2026-10-09T11:00:00Z',
  },
  {
    id: 6,
    name: '内网图数据库',
    provider: 'neo4j-集群',
    credential_type: 'basic' as const,
    api_key_masked: null,
    access_key_masked: null,
    secret_key_masked: null,
    username_masked: 'neo***',
    endpoint: 'bolt://localhost:7687',
    status: 'active' as const,
    rotated_at: null,
    created_at: '2026-10-10T15:20:00Z',
  },
]

const revealCredential = vi.fn(async (id: number) => ({
  data: { credential_id: id, credential_type: 'api_key', api_key: 'sk-revealed-plain', access_key: null, secret_key: null },
}))

vi.mock('@/api/generated/model-management/model-management', () => {
const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
const mutation = () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() })
return ({
  useListCredentials: vi.fn(() => query({ items: rows, total: 8, page: 1, size: 20 })),
  useListModelProviders: vi.fn(() => query([
    { value: 'openai', label: 'OpenAI', icon_url: '/api/v1/models/providers/openai/icon' },
    { value: 'aliyun', label: '阿里云 DashScope', icon_url: '/api/v1/models/providers/aliyun/icon' },
  ])),
  useListProviderOptions: vi.fn(() => query([
    { value: 'openai', label: 'OpenAI', capabilities: ['llm'], requires_auth: true, default_credential_type: 'api_key', icon_url: '/api/v1/models/providers/openai/icon', credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
    { value: 'aliyun', label: '阿里云 DashScope', capabilities: ['llm', 'embedding'], requires_auth: true, default_credential_type: 'ak_sk', icon_url: '/api/v1/models/providers/aliyun/icon', credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
    { value: 'milvus', label: 'Milvus', capabilities: ['vector'], requires_auth: false, default_credential_type: 'basic', icon_url: '/api/v1/models/providers/milvus/icon', credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
    { value: 'dashvector', label: 'DashVector 向量检索', capabilities: ['vector'], requires_auth: true, default_credential_type: 'api_key', icon_url: '/api/v1/models/providers/dashvector/icon', credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
    { value: 'tavily', label: 'Tavily 搜索', capabilities: ['websearch'], requires_auth: true, default_credential_type: 'api_key', icon_url: '/api/v1/models/providers/tavily/icon', credential_test_supported: false, credential_test_requires_endpoint: false, credential_test_note: '联网搜索厂商无免费探测接口（真实验证会消耗搜索配额），暂不支持自动测试' },
    // 凑足真实注册表规模（>10 触发弹层内自动搜索）；能力沿用既有集合，不影响场景断言
    { value: 'deepseek', label: 'DeepSeek 深度求索', capabilities: ['llm'], requires_auth: true, default_credential_type: 'api_key', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
    { value: 'anthropic', label: 'Anthropic', capabilities: ['llm'], requires_auth: true, default_credential_type: 'api_key', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
    { value: 'gemini', label: 'Google Gemini', capabilities: ['llm', 'embedding'], requires_auth: true, default_credential_type: 'api_key', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
    { value: 'bing', label: '必应网页搜索', capabilities: ['websearch'], requires_auth: true, default_credential_type: 'api_key', icon_url: null, credential_test_supported: false, credential_test_requires_endpoint: false, credential_test_note: '联网搜索厂商暂不支持自动测试' },
    { value: 'elasticsearch', label: 'Elasticsearch（自托管）', capabilities: ['vector'], requires_auth: true, default_credential_type: 'basic', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
    { value: 'qdrant', label: 'Qdrant（自托管）', capabilities: ['vector'], requires_auth: true, default_credential_type: 'basic', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
  ])),
  useListVectorStoreTypes: vi.fn(() => query([
    { type: 'DashVector', display_name: 'DashVector', connection_fields: [], index_fields: [] },
  ])),
  revealCredential: (id: number) => revealCredential(id),
  useCreateCredential: mutation,
  useUpdateCredential: mutation,
  useDeleteCredential: mutation,
  useTestCredentialConnection: mutation,
  useRotateCredential: mutation,
})
})

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <CredentialsPage />
    </QueryClientProvider>,
  )
}

describe('CredentialsPage', () => {
  beforeEach(() => vi.clearAllMocks())

  it('渲染 MASTER_KEY 警示与场景筛选，不展示冗余统计卡', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '凭据库' })).toBeInTheDocument()
    expect(screen.getByText(/MASTER_KEY 是唯一解密密钥/)).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /^大模型/ })).toBeInTheDocument()
    expect(screen.queryByText('凭据总数')).not.toBeInTheDocument()
    expect(screen.queryByText(/加密存储 AES-GCM/)).not.toBeInTheDocument()
  })

  it('列表展示掩码密钥（写后即焚）与 AK·SK 徽章', () => {
    renderPage()
    expect(screen.getByText('OpenAI · 生产密钥')).toBeInTheDocument()
    expect(screen.getByText('sk-***81b4')).toBeInTheDocument()
    expect(screen.getByText('AKLT-***3F2 · SK***9B')).toBeInTheDocument()
    expect(screen.getByText('AK·SK')).toBeInTheDocument()
  })

  it('无绑定列/绑定按钮（凭据按厂商自动匹配，无主动绑定概念）；停用凭据测试按钮禁用', () => {
    renderPage()
    expect(screen.queryByText(/项绑定/)).not.toBeInTheDocument()
    expect(screen.queryByText('未绑定 · 通过「绑定」关联')).not.toBeInTheDocument()
    for (const op of ['测试', '编辑', '轮换', '删除']) {
      expect(screen.getAllByRole('button', { name: new RegExp(op) }).length).toBeGreaterThanOrEqual(1)
    }
    expect(screen.queryByRole('button', { name: '绑定' })).not.toBeInTheDocument()
    // 火山方舟行（archived）的测试按钮禁用
    const volcanoRow = screen.getByText('火山方舟 AK/SK').closest('tr') as HTMLElement
    const testBtn = Array.from(volcanoRow.querySelectorAll('button')).find((b) => b.textContent?.includes('测试'))
    expect(testBtn).toBeDisabled()
  })

  it('测试按钮按厂商可测试性 gating：不可测厂商禁用 + 悬浮原因；缺 Endpoint 的向量库凭据禁用', () => {
    renderPage()
    const testBtnOf = (name: string) => {
      const row = screen.getByText(name).closest('tr') as HTMLElement
      return Array.from(row.querySelectorAll('button')).find((b) => b.textContent?.includes('测试')) as HTMLButtonElement
    }

    // 模型厂商（openai）→ 可测试
    expect(testBtnOf('OpenAI · 生产密钥')).toBeEnabled()
    expect(testBtnOf('OpenAI · 生产密钥')).toHaveAttribute('title', '测试连接')

    // 停用凭据（volcano，archived）→ 禁用 + 停用原因（优先于厂商判断）
    const archived = testBtnOf('火山方舟 AK/SK')
    expect(archived).toBeDisabled()
    expect(archived).toHaveAttribute('title', '凭据已停用 · 无法测试')

    // 未入注册表的自定义服务标识（active）→ 禁用 + 原因
    const unregistered = testBtnOf('内网图数据库')
    expect(unregistered).toBeDisabled()
    expect(unregistered).toHaveAttribute('title', '厂商未入注册表 · 暂不支持自动连通性测试')

    // 向量库（dashvector）可测但要求 Endpoint：未填 → 禁用 + 提示补 Endpoint
    const noEndpoint = testBtnOf('DashVector · 未填接入点')
    expect(noEndpoint).toBeDisabled()
    expect(noEndpoint).toHaveAttribute('title', '该厂商接入点为实例专属地址，请先在凭据中填写 Endpoint 后再测试')

    // 已填 Endpoint → 可测试
    expect(testBtnOf('DashVector · 生产')).toBeEnabled()

    // 不可测厂商（tavily 联网搜索，验证会耗搜索配额）→ 禁用 + 后端原因透出
    const websearch = testBtnOf('Tavily · 联网搜索')
    expect(websearch).toBeDisabled()
    expect(websearch).toHaveAttribute('title', '联网搜索厂商无免费探测接口（真实验证会消耗搜索配额），暂不支持自动测试')
  })

  it('编辑弹窗仅编辑元数据：无密钥输入（不可回显），提示更换密钥走「轮换」', async () => {
    renderPage()
    const row = screen.getByText('OpenAI · 生产密钥').closest('tr') as HTMLElement
    const editBtn = Array.from(row.querySelectorAll('button')).find((b) => b.textContent?.includes('编辑'))
    fireEvent.click(editBtn!)

    // 回显名称与厂商（厂商下拉为统一 ProviderCombobox，触发器文本即当前厂商）
    expect(await screen.findByDisplayValue('OpenAI · 生产密钥')).toBeInTheDocument()
    expect(screen.getByLabelText('厂商')).toHaveTextContent('OpenAI') // 厂商回显（凭据注册表同源，无重复项）

    // 密钥加密存储不可回显：编辑弹窗不渲染密钥输入，仅提示走「轮换」
    expect(document.getElementById('mm-cred-key')).toBeNull()
    expect(screen.getByText(/如需更换密钥请在列表中使用「轮换」/)).toBeInTheDocument()
  })

  it('新建凭据：先按场景过滤厂商，再以统一下拉选择或手动输入', async () => {
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: '新建凭据' }))

    // 未选场景不可选厂商；先选向量库，厂商范围随 capabilities 收窄。
    expect(screen.getByRole('button', { name: '厂商' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: '使用场景' }))
    fireEvent.click(await screen.findByRole('option', { name: '向量库' }))
    fireEvent.click(screen.getByRole('button', { name: '厂商' }))
    const search = await screen.findByLabelText('厂商搜索')
    expect(screen.queryByRole('option', { name: /OpenAI/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /阿里云 DashScope/ })).not.toBeInTheDocument()
    expect(screen.getByRole('option', { name: /Milvus/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /DashVector/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /手动输入标识/ })).toBeInTheDocument()

    // 弹层内搜索过滤（按名称或标识）
    fireEvent.change(search, { target: { value: 'mil' } })
    fireEvent.click(screen.getByRole('option', { name: /Milvus/ }))
    // 选中后触发器回显，弹层关闭
    expect(screen.getByRole('button', { name: '厂商' })).toHaveTextContent('Milvus')
    expect(screen.queryByRole('option', { name: /Milvus/ })).not.toBeInTheDocument()

    // 尾部特殊项：切到手动输入模式，出现厂商标识输入框（CatalogPicker 自定义项同款）
    fireEvent.click(screen.getByRole('button', { name: '厂商' }))
    fireEvent.click(await screen.findByRole('option', { name: /手动输入标识/ }))
    expect(screen.getByPlaceholderText(/如 milvus-内网/)).toBeInTheDocument()
    // 可切回列表选择
    fireEvent.click(screen.getByRole('button', { name: '改从列表选择' }))
    expect(screen.getByRole('button', { name: '厂商' })).toBeInTheDocument()
  })

  it('按场景分类展示多个 Tab，不同 Tab 下新建凭据时场景不可换且厂商自动按场景收窄', async () => {
    renderPage()

    // 确认场景分类 Tab 栏与实时计数
    const tabList = screen.getByRole('tablist', { name: '按场景分类切换' })
    expect(tabList).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /全部/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /大模型/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /向量库/ })).toBeInTheDocument()

    // 切换到「向量库」Tab
    fireEvent.click(screen.getByRole('tab', { name: /向量库/ }))

    // 列表中仅展示向量库凭据
    expect(screen.getByText('DashVector · 生产')).toBeInTheDocument()
    expect(screen.queryByText('OpenAI · 生产密钥')).not.toBeInTheDocument()
    expect(screen.queryByText('Tavily · 联网搜索')).not.toBeInTheDocument()

    // 点击新建凭据
    fireEvent.click(screen.getByRole('button', { name: '新建凭据' }))

    // 场景已锁定不可换
    expect(screen.getByTestId('locked-scene')).toHaveTextContent('向量库')
    expect(screen.getByText('当前页签已锁定场景')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '使用场景' })).not.toBeInTheDocument()

    // 厂商下拉立即就绪，且仅展示向量库可选厂商
    const vendorBtn = screen.getByRole('button', { name: '厂商' })
    expect(vendorBtn).toBeEnabled()
    fireEvent.click(vendorBtn)
    expect(await screen.findByRole('option', { name: /Milvus/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /DashVector/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /OpenAI/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /阿里云/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /Tavily/ })).not.toBeInTheDocument()

    // 关闭抽屉并切换到「大模型」Tab
    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    fireEvent.click(screen.getByRole('tab', { name: /大模型/ }))

    // 列表中仅展示大模型凭据
    expect(screen.getByText('OpenAI · 生产密钥')).toBeInTheDocument()
    expect(screen.queryByText('DashVector · 生产')).not.toBeInTheDocument()

    // 在「大模型」Tab 下新建凭据：场景锁定为大模型，厂商自动限定为大模型厂商
    fireEvent.click(screen.getByRole('button', { name: '新建凭据' }))
    expect(screen.getByTestId('locked-scene')).toHaveTextContent('大模型')
    fireEvent.click(screen.getByRole('button', { name: '厂商' }))
    expect(await screen.findByRole('option', { name: /OpenAI/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /阿里云/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /Milvus/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /DashVector/ })).not.toBeInTheDocument()
  })
})
