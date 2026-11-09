/**
 * CredentialsVaultPage 单测（厂商数据重构后 · 扁平列表口径）：
 * - 厂商能力声明已随内置目录同步下线：场景页签整体移除，列表为扁平分页列表；
 * - 列表展示凭据本体：名称 / 厂商（展示名优先）/ 掩码密钥 / 状态；无任何绑定动作或绑定列；
 * - 行内操作区承载全部基础管理：测试（按厂商可测性 gating）/ 编辑（仅元数据）/
 *   轮换 / 删除 + 工具栏「新建凭据」；
 * - 页头无「凭据管理」按钮（页面本身即凭据管理）。
 */
import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component } from './CredentialsVaultPage'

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

/** 厂商选项 = 新 ProviderOption 形态（无 capabilities / requires_auth / default_credential_type）。 */
const vendorOptions = [
  { value: 'openai', label: 'OpenAI', name_zh: null, name_en: 'OpenAI', base_url: 'https://api.openai.com/v1', website: '', icon_url: '/api/v1/models/providers/openai/icon', credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
  { value: 'aliyun', label: '阿里云百炼', name_zh: '阿里云百炼', name_en: 'Alibaba Cloud DashScope', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', website: '', icon_url: '/api/v1/models/providers/aliyun/icon', credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
  { value: 'milvus', label: 'Milvus', name_zh: null, name_en: 'Milvus', base_url: '', website: '', icon_url: '/api/v1/models/providers/milvus/icon', credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
  { value: 'dashvector', label: 'DashVector 向量检索', name_zh: null, name_en: 'DashVector', base_url: '', website: '', icon_url: '/api/v1/models/providers/dashvector/icon', credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
  { value: 'tavily', label: 'Tavily 搜索', name_zh: null, name_en: 'Tavily', base_url: '', website: '', icon_url: '/api/v1/models/providers/tavily/icon', credential_test_supported: false, credential_test_requires_endpoint: false, credential_test_note: '联网搜索厂商无免费探测接口（真实验证会消耗搜索配额），暂不支持自动测试' },
  // 凑足真实规模（>10 触发弹层内自动搜索）
  { value: 'deepseek', label: 'DeepSeek 深度求索', name_zh: null, name_en: 'DeepSeek', base_url: '', website: '', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
  { value: 'anthropic', label: 'Anthropic', name_zh: null, name_en: 'Anthropic', base_url: '', website: '', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
  { value: 'volcengine', label: '火山引擎', name_zh: '火山引擎', name_en: 'Volcengine Ark', base_url: '', website: '', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
  { value: 'zhipu', label: '智谱', name_zh: '智谱', name_en: 'Zhipu BigModel', base_url: '', website: '', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
  { value: 'siliconflow', label: '硅基流动', name_zh: '硅基流动', name_en: 'SiliconFlow', base_url: '', website: '', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: false, credential_test_note: '' },
  { value: 'elasticsearch', label: 'Elasticsearch（自托管）', name_zh: null, name_en: 'Elasticsearch', base_url: '', website: '', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
  { value: 'qdrant', label: 'Qdrant（自托管）', name_zh: null, name_en: 'Qdrant', base_url: '', website: '', icon_url: null, credential_test_supported: true, credential_test_requires_endpoint: true, credential_test_note: '接入点为实例专属地址，需在凭据中填写 Endpoint 后测试' },
]

vi.mock('@/api/generated/model-management/model-management', () => {
  const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
  const mutation = () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() })
  return {
    useListCredentials: vi.fn(() => query({ items: rows, total: rows.length, page: 1, size: 20 })),
    useListProviderOptions: vi.fn(() => query(vendorOptions)),
    useCreateCredential: mutation,
    useUpdateCredential: mutation,
    useDeleteCredential: mutation,
    useTestCredentialConnection: mutation,
    useRotateCredential: mutation,
  }
})

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/credentials']}>
        <Component />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const testBtnOf = (name: string) => {
  const row = screen.getByText(name).closest('tr') as HTMLElement
  return Array.from(row.querySelectorAll('button')).find((b) => b.textContent?.includes('测试')) as HTMLButtonElement
}

describe('CredentialsVaultPage · 凭据本体管理（扁平列表）', () => {
  beforeEach(() => vi.clearAllMocks())

  it('扁平列表：无场景页签；页头无「凭据管理」按钮（页面即管理）', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '凭据库' })).toBeInTheDocument()
    // 场景分组页签已随厂商能力声明下线
    expect(screen.queryByRole('tablist', { name: '凭据库分区' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tablist', { name: '按场景分类切换' })).not.toBeInTheDocument()
    // 全部凭据同页可见（不再按场景分组过滤）
    expect(screen.getByText('OpenAI · 生产密钥')).toBeInTheDocument()
    expect(screen.getByText('DashVector · 生产')).toBeInTheDocument()
    expect(screen.getByText('Tavily · 联网搜索')).toBeInTheDocument()
    // 无凭据管理按钮/抽屉；不展示冗余统计卡
    expect(screen.queryByRole('button', { name: '凭据管理' })).not.toBeInTheDocument()
    expect(screen.queryByText('凭据总数')).not.toBeInTheDocument()
  })

  it('列表展示凭据本体：名称 / 厂商（展示名优先）/ 掩码密钥与 AK·SK 徽章', () => {
    renderPage()
    expect(screen.getByText('sk-***81b4')).toBeInTheDocument()
    expect(screen.getByText('AKLT-***3F2 · SK***9B')).toBeInTheDocument()
    expect(screen.getByText('AK·SK')).toBeInTheDocument()
    // 厂商列展示厂商管理表的展示名（openai → OpenAI；neo4j-集群未入册 → 原值）
    expect(screen.getByText('OpenAI')).toBeInTheDocument()
    expect(screen.getByText('neo4j-集群')).toBeInTheDocument()
    // 场景列已移除
    expect(screen.queryByRole('columnheader', { name: '场景' })).not.toBeInTheDocument()
  })

  it('凭据库不做绑定：无绑定列、无绑定按钮、无 credential_id 引用展示', () => {
    renderPage()
    expect(screen.queryByRole('button', { name: /绑定/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: '绑定凭据' })).not.toBeInTheDocument()
    expect(screen.queryByText(/未绑定/)).not.toBeInTheDocument()
    // 操作区为四项基础管理
    for (const op of ['测试', '编辑', '轮换', '删除']) {
      expect(screen.getAllByRole('button', { name: new RegExp(op) }).length).toBeGreaterThanOrEqual(1)
    }
  })

  it('停用凭据测试按钮禁用；操作区四项管理动作齐备', () => {
    renderPage()
    const testBtn = testBtnOf('火山方舟 AK/SK')
    expect(testBtn).toBeDisabled()
    expect(testBtn).toHaveAttribute('title', '凭据已停用 · 无法测试')
  })

  it('测试按钮按厂商可测试性 gating：未入册/缺 Endpoint/不可测厂商禁用 + 悬浮原因', () => {
    renderPage()
    // 未入厂商管理的自定义服务标识（active）→ 禁用 + 原因
    const unregistered = testBtnOf('内网图数据库')
    expect(unregistered).toBeDisabled()
    expect(unregistered).toHaveAttribute('title', '厂商未入厂商管理 · 暂不支持自动连通性测试')

    // 向量库（dashvector）可测但要求 Endpoint：未填 → 禁用 + 提示补 Endpoint
    const noEndpoint = testBtnOf('DashVector · 未填接入点')
    expect(noEndpoint).toBeDisabled()
    expect(noEndpoint).toHaveAttribute('title', '该厂商接入点为实例专属地址，请先在凭据中填写 Endpoint 后再测试')

    // 已填 Endpoint → 可测试
    expect(testBtnOf('DashVector · 生产')).toBeEnabled()

    // 不可测厂商（tavily 联网搜索）→ 禁用 + 后端原因透出
    const websearch = testBtnOf('Tavily · 联网搜索')
    expect(websearch).toBeDisabled()
    expect(websearch).toHaveAttribute('title', '联网搜索厂商无免费探测接口（真实验证会消耗搜索配额），暂不支持自动测试')
  })

  it('编辑弹窗仅编辑元数据：无密钥输入（不可回显），提示更换密钥走「轮换」', async () => {
    renderPage()
    const row = screen.getByText('OpenAI · 生产密钥').closest('tr') as HTMLElement
    const editBtn = Array.from(row.querySelectorAll('button')).find((b) => b.textContent?.includes('编辑'))
    fireEvent.click(editBtn!)

    expect(await screen.findByDisplayValue('OpenAI · 生产密钥')).toBeInTheDocument()
    expect(screen.getByLabelText('厂商')).toHaveTextContent('OpenAI')
    // 密钥加密存储不可回显：编辑弹窗不渲染密钥输入，仅提示走「轮换」
    expect(document.getElementById('mm-cred-key')).toBeNull()
    expect(screen.getByText(/如需更换密钥请在列表中使用「轮换」/)).toBeInTheDocument()
  })

  it('新建凭据：先选场景解锁厂商下拉，统一下拉选择或手动输入标识', async () => {
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: '新建凭据' }))

    // 未选场景不可选厂商；场景只作标注，不再按能力收窄厂商范围
    expect(screen.getByRole('button', { name: '厂商' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: '使用场景' }))
    fireEvent.click(await screen.findByRole('option', { name: '向量库' }))
    fireEvent.click(screen.getByRole('button', { name: '厂商' }))
    const search = await screen.findByLabelText('厂商搜索')
    expect(screen.getByRole('option', { name: /OpenAI/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /DashVector/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /手动输入标识/ })).toBeInTheDocument()

    // 弹层内搜索过滤（按名称或标识）
    fireEvent.change(search, { target: { value: 'mil' } })
    fireEvent.click(screen.getByRole('option', { name: /Milvus/ }))
    expect(screen.getByRole('button', { name: '厂商' })).toHaveTextContent('Milvus')

    // 尾部特殊项：切到手动输入模式，出现厂商标识输入框
    fireEvent.click(screen.getByRole('button', { name: '厂商' }))
    fireEvent.click(await screen.findByRole('option', { name: /手动输入标识/ }))
    expect(screen.getByPlaceholderText(/如 milvus-内网/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '改从列表选择' }))
    expect(screen.getByRole('button', { name: '厂商' })).toBeInTheDocument()
  })
})
