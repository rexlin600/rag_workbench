import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MediaModelTab } from './MediaModelTab'

const page = (items: unknown[] = []) => ({
  data: { data: { items, total: items.length, page: 1, size: 20 } },
})

const visionRow = {
  id: 1,
  provider: 'dashscope',
  provider_display_name: '阿里云百炼',
  model_name: 'qwen-vl-max',
  model_display_name: 'Qwen-VL-Max',
  model_kind: 'vision',
  base_url: null,
  credential_id: 5,
  capabilities: {},
  default_parameters: {},
  is_enabled: true,
  config_revision: 1,
  created_at: null,
  updated_at: null,
}

const asrRow = {
  ...visionRow,
  id: 2,
  model_name: 'paraformer-v2',
  model_display_name: 'Paraformer',
  model_kind: 'asr',
  credential_id: null,
  is_enabled: false,
}

vi.mock('@/api/generated/model-management/model-management', () => ({
  useListMediaModels: vi.fn(() => page([visionRow, asrRow])),
  useSetMediaModelStatus: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
  useDeleteMediaModel: vi.fn(() => ({ mutate: vi.fn() })),
  useCreateMediaModel: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
  useUpdateMediaModel: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
  useListBindableCredentials: vi.fn(() => ({ data: { data: { items: [], total: 0 } } })),
  useListProviderOptions: vi.fn(() => ({ data: { data: [
    { value: 'dashscope', label: '阿里云百炼', capabilities: ['vision', 'asr'] },
    { value: 'openai', label: 'OpenAI', capabilities: ['vision', 'asr'] },
    { value: 'milvus', label: 'Milvus', capabilities: ['vector'] },
  ] } })),
}))

const renderTab = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <MediaModelTab />
      </MemoryRouter>
    </QueryClientProvider>,
  )

beforeEach(() => {
  vi.clearAllMocks()
})

describe('MediaModelTab', () => {
  it('渲染媒体模型表格：类别/接入点/凭据绑定列', async () => {
    renderTab()
    expect(await screen.findByText('qwen-vl-max')).toBeInTheDocument()
    expect(screen.getByText('视觉理解')).toBeInTheDocument()
    expect(screen.getByText('语音识别')).toBeInTheDocument()
    expect(screen.getByText('#5')).toBeInTheDocument()
    expect(screen.getByText('未绑定')).toBeInTheDocument()
  })

  it('搜索过滤：按模型名匹配（含展示名）', async () => {
    renderTab()
    await screen.findByText('qwen-vl-max')
    fireEvent.change(screen.getByPlaceholderText('按模型名筛选'), { target: { value: 'paraformer' } })
    expect(screen.queryByText('qwen-vl-max')).not.toBeInTheDocument()
    expect(screen.getByText('paraformer-v2')).toBeInTheDocument()
  })

  it('空态引导：视觉/语音模型绑定说明', async () => {
    const mod = await import('@/api/generated/model-management/model-management')
    vi.mocked(mod.useListMediaModels).mockReturnValueOnce(page([]) as never)
    renderTab()
    expect(await screen.findByText('无媒体模型')).toBeInTheDocument()
  })

  it('新建按钮打开抽屉', async () => {
    renderTab()
    await screen.findByText('qwen-vl-max')
    fireEvent.click(screen.getByRole('button', { name: '新建媒体模型' }))
    await waitFor(() => expect(screen.getByLabelText('模型类别')).toBeInTheDocument())
    expect(screen.getByLabelText('模型类别')).toBeEnabled()
    expect(screen.getByRole('button', { name: '媒体模型提供方' })).toHaveTextContent('选择支持该媒体能力的厂商…')
  })
})
