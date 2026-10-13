import { render, screen } from '@testing-library/react'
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
    bound_config_ids: [11, 12, 13],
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
    bound_config_ids: [],
  },
]

vi.mock('@/api/generated/model-management/model-management', () => {
const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
const mutation = () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() })
return ({
  useListCredentials: vi.fn(() => query({ items: rows, total: 8, page: 1, size: 20 })),
  useGetCredentialBindings: vi.fn(() => query({ credential_id: 1, items: [] })),
  useCreateCredential: mutation,
  useUpdateCredential: mutation,
  useDeleteCredential: mutation,
  useTestCredentialConnection: mutation,
  useRotateCredential: mutation,
  useUpdateCredentialBindings: mutation,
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

  it('渲染 MASTER_KEY 警示与四张统计卡', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '凭据库' })).toBeInTheDocument()
    expect(screen.getByText(/MASTER_KEY 是唯一解密密钥/)).toBeInTheDocument()
    const stats = screen.getAllByText(/^[0-9]+(条|bit)?$/)
    const texts = stats.map((el) => el.textContent)
    expect(texts).toContain('8条') // 总数（服务端 total）
    expect(texts).toContain('256bit')
    expect(screen.getByText(/AES-GCM/)).toBeInTheDocument()
  })

  it('列表展示掩码密钥（写后即焚）与 AK·SK 徽章', () => {
    renderPage()
    expect(screen.getByText('OpenAI · 生产密钥')).toBeInTheDocument()
    expect(screen.getByText('sk-***81b4')).toBeInTheDocument()
    expect(screen.getByText('AKLT-***3F2 · SK***9B')).toBeInTheDocument()
    expect(screen.getByText('AK·SK')).toBeInTheDocument()
  })

  it('绑定资源列显示计数徽章，未绑定显示提示；停用凭据测试按钮禁用', () => {
    renderPage()
    expect(screen.getByText('3 项绑定')).toBeInTheDocument()
    expect(screen.getByText('未绑定 · 通过「绑定」关联')).toBeInTheDocument()
    // 火山方舟行（archived）的测试按钮禁用
    const volcanoRow = screen.getByText('火山方舟 AK/SK').closest('tr') as HTMLElement
    const testBtn = Array.from(volcanoRow.querySelectorAll('button')).find((b) => b.textContent?.includes('测试'))
    expect(testBtn).toBeDisabled()
  })

  it('操作列含 测试/编辑/绑定/轮换/删除', () => {
    renderPage()
    for (const op of ['测试', '编辑', '绑定', '轮换', '删除']) {
      expect(screen.getAllByRole('button', { name: new RegExp(op) }).length).toBeGreaterThanOrEqual(1)
    }
  })
})
