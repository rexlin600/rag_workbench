import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component as ConfigsPage } from './ConfigsPage'

const llmPage = {
  items: [
    {
      id: 1,
      provider: 'openai',
      provider_display_name: 'OpenAI',
      model_name: 'gpt-4o',
      model_display_name: 'OpenAI 生产主力',
      model_type: 'chat',
      base_url: 'https://api.openai.com/v1',
      supports_vision: true,
      supports_reasoning: false,
      supports_streaming: true,
      supports_function: true,
      context_window: 131072,
      max_input_tokens: 131072,
      max_output_tokens: 16384,
      default_parameters: { temperature: 0.7 },
      provider_extra: { supports_json_output: true },
      is_enabled: true,
      credential_id: null,
      created_at: null,
      updated_at: null,
    },
    {
      id: 2,
      provider: 'zhipuai',
      provider_display_name: '智谱',
      model_name: 'glm-4.6',
      model_display_name: '智谱旗舰',
      base_url: null,
      supports_vision: false,
      supports_reasoning: true,
      supports_streaming: true,
      supports_function: false,
      context_window: null,
      max_input_tokens: null,
      max_output_tokens: null,
      default_parameters: {},
      provider_extra: {},
      is_enabled: false,
      credential_id: null,
      created_at: null,
      updated_at: null,
    },
  ],
  total: 12,
  page: 1,
  size: 20,
}

const catalogPage = {
  items: [
    {
      model_key: 'openai/gpt-4o',
      provider: 'openai',
      id: 'gpt-4o',
      name: 'gpt-4o',
      type: 'llm',
      context_window: 131072,
      max_output_tokens: 16384,
      cost: { input_per_1m: 2.5, output_per_1m: 10, cache_read_per_1m: 1.25 }, // 契约 R2：$/1M 单源直出
      supports_vision: true,
      supports_reasoning: false,
      supports_json_output: true,
      supports_function: true,
    },
  ],
  total: 1,
  page: 1,
  size: 100,
}

const embeddingPage = {
  items: [
    {
      id: 11,
      provider: 'dashscope',
      provider_display_name: '阿里云 DashScope',
      model_name: 'text-embedding-v4',
      model_display_name: 'Tongyi text-embedding-v4',
      description: null,
      dimensions: [768, 2048, 1536, 1024],
      max_input_length: 8192,
      tokenizer_path: null,
      base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
      model_config_extra: {},
      is_enabled: true,
      credential_id: null,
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
return ({
  useListLlmConfigs: vi.fn(() => query(llmPage)),
  useListEmbeddingConfigs: vi.fn(() => query(embeddingPage)),
  useListRerankConfigs: vi.fn(() => query({ items: [], total: 2, page: 1, size: 1 })),
  useListMediaModels: vi.fn(() => query({ items: [], total: 0, page: 1, size: 1 })),
  useListVectorStores: vi.fn(() => query({ items: [], total: 3, page: 1, size: 1 })),
  useListWebSearchConfigs: vi.fn(() => query({ items: [], total: 1, page: 1, size: 1 })),
  useListModels: vi.fn(() => query(catalogPage)),
  useListVectorStoreTypes: vi.fn(() => query([])),
  listVectorStoreTypes: vi.fn(async () => ({ data: [] })),
  getListVectorStoreTypesQueryKey: vi.fn(() => ['/api/v1/vector-store-types']),
  listModels: vi.fn(async () => ({ data: catalogPage })),
  getListModelsQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/models', ...rest]),
  useListModelProviders: vi.fn(() => query([])),
  useListGraphStores: vi.fn(() => query({ items: [], total: 2, page: 1, size: 1 })),
  useGetModel: vi.fn(() => ({ data: undefined, isLoading: false })),
  useSetLlmConfigStatus: mutation,
  useSetEmbeddingConfigStatus: mutation,
  useSetRerankConfigStatus: mutation,
  useSetVectorStoreStatus: mutation,
  useDeleteLlmConfig: mutation,
  useDeleteEmbeddingConfig: mutation,
  useDeleteRerankConfig: mutation,
  useDeleteVectorStore: mutation,
  useDeleteWebSearchConfig: mutation,
  useTestLlmConfigConnection: mutation,
  useTestVectorStoreConnection: mutation,
  useUpdateWebSearchConfig: mutation,
  useCreateLlmConfig: mutation,
  useUpdateLlmConfig: mutation,
  useCreateEmbeddingConfig: mutation,
  useUpdateEmbeddingConfig: mutation,
  useCreateRerankConfig: mutation,
  useUpdateRerankConfig: mutation,
  useCreateVectorStore: mutation,
  useCreateWebSearchConfig: mutation,
  useCreateGraphStore: mutation,
  useUpdateGraphStore: mutation,
  useDeleteGraphStore: mutation,
  useTestGraphStoreConnection: mutation,
  useUpdateVectorStore: mutation,
})
})

vi.mock('@/api/generated/pipeline/pipeline', () => {
const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
return ({
  useListVectorCollections: vi.fn(() => query({ items: [], total: 6, page: 1, size: 1 })),
})
})

function renderPage(initialPath = '/models/configs/llm') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/models/configs/:kind" element={<ConfigsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('ConfigsPage', () => {
  beforeEach(() => vi.clearAllMocks())

  it('渲染三类模型 Tab（路由参数驱动；向量/图/文件存储/搜索已迁移「数据与扩展」）', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '模型配置' })).toBeInTheDocument()
    for (const label of ['大模型', '嵌入模型', '重排序模型']) {
      const tabs = screen.getAllByRole('tab', { name: new RegExp(`^${label}`) })
      expect(tabs.length).toBeGreaterThanOrEqual(1)
    }
    for (const migrated of ['向量库', '网络搜索', '图数据库']) {
      expect(screen.queryByRole('tab', { name: new RegExp(`^${migrated}`) })).not.toBeInTheDocument()
    }
  })

  it('大模型表格：目录快照带出 $/1M 价格、能力中文胶囊与操作列', async () => {
    renderPage()
    // 目录快照走 useStableQuery（SWR 异步落位），价格列异步出现
    await screen.findByText('gpt-4o')
    await waitFor(() => expect(screen.getByText('$2.5')).toBeInTheDocument())
    // 价格：契约 R2 单源 $/1M 直出（input_per_1m=2.5 → $2.5；output_per_1m=10 → $10）
    expect(screen.getByText('$2.5')).toBeInTheDocument() // formatPricePerMillion: $2.5/1M
    expect(screen.getByText('$10')).toBeInTheDocument()
    // 能力胶囊（中文）
    expect(screen.getByText('视觉')).toBeInTheDocument()
    expect(screen.getByText('JSON 输出')).toBeInTheDocument()
    expect(screen.getByText('工具调用')).toBeInTheDocument()
    // glm 行：深度思考胶囊
    expect(screen.getByText('深度思考')).toBeInTheDocument()
    // 操作列：无「测试」「详情」（连通状态不再暴露），保留编辑/启停/删除
    for (const op of ['编辑', '停用', '启用', '删除']) {
      expect(screen.getAllByRole('button', { name: op }).length).toBeGreaterThanOrEqual(1)
    }
    expect(screen.queryByRole('button', { name: '测试' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '详情' })).not.toBeInTheDocument()
  })

  it('状态列：is_enabled 驱动 启用中/已停用 徽章（列表不展示连通状态）', () => {
    renderPage()
    // 状态列徽章 + 工具栏筛选 option 各含同名文案，故用 getAllByText
    expect(screen.getAllByText('启用中').length).toBeGreaterThanOrEqual(1) // gpt-4o（is_enabled: true）
    expect(screen.getAllByText('已停用').length).toBeGreaterThanOrEqual(1) // glm-4.6（is_enabled: false）
    expect(screen.queryByText('连通状态')).not.toBeInTheDocument()
    expect(screen.queryByText('未测试')).not.toBeInTheDocument()
  })

  it('最大输入/输出按 K 展示（131072 → 128K）', () => {
    renderPage()
    expect(screen.getByText('128K')).toBeInTheDocument()
    expect(screen.getByText('16K')).toBeInTheDocument()
  })

  it('嵌入模型表格：维度多值展示、无「默认」列', () => {
    renderPage('/models/configs/embedding')
    expect(screen.getByText('text-embedding-v4')).toBeInTheDocument()
    // dimensions 多值展示：统一从大到小排序（mock 故意乱序）
    expect(screen.getByText('2048 / 1536 / 1024 / 768')).toBeInTheDocument()
    // 嵌入模型表不设「默认」列（无列头、无徽章）
    expect(screen.queryByRole('columnheader', { name: '默认' })).not.toBeInTheDocument()
    expect(screen.queryByText('默认', { selector: '.badge' })).not.toBeInTheDocument()
  })

  it('大模型表格：无「默认」列（模型不设全局默认，由各场景显式绑定）', () => {
    renderPage('/models/configs/llm')
    expect(screen.getByText('gpt-4o')).toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: '默认' })).not.toBeInTheDocument()
    expect(screen.queryByText('默认', { selector: '.badge' })).not.toBeInTheDocument()
  })

  it('重排模型表格：无「默认」列（模型不设全局默认，由各场景显式绑定）', () => {
    renderPage('/models/configs/rerank')
    expect(screen.queryByRole('columnheader', { name: '默认' })).not.toBeInTheDocument()
    expect(screen.queryByText('默认', { selector: '.badge' })).not.toBeInTheDocument()
  })

  it('未知 kind 回退到大模型 Tab（旧 vector/web-search 路由由全局重定向接管）', () => {
    renderPage('/models/configs/unknown-kind')
    expect(screen.getByRole('tab', { name: /^大模型/ })).toHaveAttribute('aria-selected', 'true')
  })
})
