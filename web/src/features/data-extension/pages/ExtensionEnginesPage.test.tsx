import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component as ExtensionEnginesPage } from './ExtensionEnginesPage'

const parsingPage = {
  items: [
    {
      id: 1,
      engine_type: 'builtin',
      engine_name: 'pymupdf',
      display_name: 'PyMuPDF',
      description: '内置解析方式：PyMuPDF（支持格式 .pdf）',
      base_url: null,
      parameters: {},
      supported_formats: [{ extension: 'pdf' }],
      credential_id: null,
      is_builtin: true,
      enabled: true,
      created_at: null,
      updated_at: null,
    },
    {
      id: 2,
      engine_type: 'mineru',
      engine_name: 'mineru-自建',
      display_name: 'MinerU 自建部署',
      description: null,
      base_url: 'http://127.0.0.1:8888',
      parameters: { timeout_seconds: 120 },
      supported_formats: [{ extension: 'pdf' }],
      credential_id: null,
      is_builtin: false,
      enabled: false,
      created_at: null,
      updated_at: null,
    },
  ],
  total: 15,
  page: 1,
  size: 20,
}

const parsingTypes = [
  {
    type: 'builtin',
    display_name: '内置解析引擎',
    description: '本地代码解析能力（engine loader 注册表）',
    connection_fields: [],
  },
  {
    type: 'mineru',
    display_name: 'MinerU',
    description: 'MinerU 文档解析服务（PDF/图片 高保真结构化）',
    connection_fields: [],
  },
  {
    type: 'paddleocr_vl',
    display_name: 'PaddleOCR-VL',
    description: 'PaddleOCR-VL 版面解析服务',
    connection_fields: [],
  },
]

const webPage = {
  items: [
    {
      id: 5,
      provider: 'tavily',
      provider_display_name: 'Tavily',
      config_name: 'Tavily 主搜索',
      base_url: null,
      parameters: { region: '全球', count: 5, language: 'auto' },
      is_enabled: true,
      description: null,
      credential_id: 3,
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
    useListParsingEngines: vi.fn(() => query(parsingPage)),
    useListWebSearchConfigs: vi.fn(() => query(webPage)),
    useListParsingEngineTypes: vi.fn(() => query(parsingTypes)),
    useListParsingEngineCatalog: vi.fn(() => query([])),
    useDeleteParsingEngine: mutation,
    useSetParsingEngineStatus: mutation,
    useCreateParsingEngine: mutation,
    useUpdateParsingEngine: mutation,
    useTestParsingEngineConnection: mutation,
    useTestParsingEngineById: mutation,
    useListBindableCredentials: vi.fn(() => query([])),
    useDeleteWebSearchConfig: mutation,
    useUpdateWebSearchConfig: mutation,
    useCreateWebSearchConfig: mutation,
  }
})

function renderPage(initialPath = '/data/engines/parsing') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/data/engines/:kind" element={<ExtensionEnginesPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('ExtensionEnginesPage', () => {
  beforeEach(() => vi.clearAllMocks())

  it('渲染两 Tab（解析引擎/网络搜索）与计数徽标', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '扩展引擎' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /^解析引擎/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: /^网络搜索/ })).toBeInTheDocument()
  })

  it('解析引擎 Tab：按类型打包卡片（名称/描述/状态），未注册类型置灰提示', () => {
    renderPage('/data/engines/parsing')
    // 三张类型卡片：内置（1 个解析方式全部启用）/ MinerU（0/1 启用）/ 未注册
    expect(screen.getByText('内置解析引擎')).toBeInTheDocument()
    expect(screen.getByText('全部启用 · 1 个解析方式')).toBeInTheDocument()
    expect(screen.getByText('MinerU')).toBeInTheDocument()
    expect(screen.getByText('0/1 启用')).toBeInTheDocument()
    expect(screen.getByText('PaddleOCR-VL')).toBeInTheDocument()
    expect(screen.getByText('未注册')).toBeInTheDocument()
  })

  it('解析引擎 Tab：点击卡片进类型详情——内置行仅详情/启停，远程行可编辑/删除/注册', () => {
    renderPage('/data/engines/parsing')
    // 内置卡片 → 详情：解析方式行带 .pdf，详情/启停入口，无删除
    fireEvent.click(screen.getByText('内置解析引擎'))
    expect(screen.getByText('PyMuPDF')).toBeInTheDocument()
    expect(screen.getByText('.pdf')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '详情' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '删除' })).not.toBeInTheDocument()
    // 返回 → MinerU 卡片 → 详情：地址展示 + 编辑/删除/注册入口
    fireEvent.click(screen.getByRole('button', { name: '返回类型列表' }))
    fireEvent.click(screen.getByText('MinerU'))
    expect(screen.getByText('MinerU 自建部署')).toBeInTheDocument()
    expect(screen.getByText('http://127.0.0.1:8888')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '编辑' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '删除' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '注册MinerU实例' })).toBeInTheDocument()
  })

  it('解析引擎 Tab：未注册类型详情给注册引导空态', () => {
    renderPage('/data/engines/parsing')
    fireEvent.click(screen.getByText('PaddleOCR-VL'))
    expect(screen.getByText('尚未注册实例')).toBeInTheDocument()
    // 工具栏与空态各有一个注册入口
    expect(screen.getAllByRole('button', { name: '注册PaddleOCR-VL实例' }).length).toBe(2)
  })

  it('网络搜索 Tab：服务行展示供应商/地区/状态', () => {
    renderPage('/data/engines/web-search')
    expect(screen.getByRole('tab', { name: /^网络搜索/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText('Tavily 主搜索')).toBeInTheDocument()
    expect(screen.getByText('全球')).toBeInTheDocument()
    expect(screen.getByText(/已绑定凭据 #3/)).toBeInTheDocument()
  })
})
