import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const retrievalBase = {
  retrieve_n: 24,
  top_k: 8,
  similarity_threshold: 0.35,
  retrieval_mode: 'hybrid' as const,
  enable_rerank: true,
  rerank_model_id: 3,
  rerank_top_n: 8,
}
const contextBase = {
  enable_parent_context: false,
  inject_parent_content: false,
  parent_inject_mode: 'window' as const,
  parent_window_tokens: 600,
  parent_max_tokens: 8000,
}

const presetsFixture = {
  data: [
    { id: 11, name: '快速问答', description: '低延迟优先', enabled: true, is_current: false, retrieval_config: retrievalBase, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { id: 12, name: '精准检索', description: '混合检索 + 重排序', enabled: true, is_current: false, retrieval_config: retrievalBase, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { id: 13, name: '深度研究', description: '全局检索 + 图谱扩展 + 长上下文', enabled: true, is_current: true, retrieval_config: { ...retrievalBase, retrieval_mode: 'global' }, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { id: 14, name: '代码库问答', description: '仓库语料专用', enabled: false, is_current: false, retrieval_config: { ...retrievalBase, retrieval_mode: 'graph' }, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { id: 15, name: '通用问答', description: '系统预置', enabled: true, is_current: false, is_system: true, retrieval_config: retrievalBase, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
  ],
}

vi.mock('@/api/generated/qa/qa', () => ({
  useListPresets: vi.fn(() => ({ data: presetsFixture, isLoading: false })),
  useCreatePreset: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
  useUpdatePreset: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
  usePatchPreset: vi.fn(() => ({ mutate: vi.fn() })),
  useDeletePreset: vi.fn(() => ({ mutateAsync: vi.fn() })),
  getListPresetsQueryKey: vi.fn(() => ['/api/v1/qa/presets']),
}))

vi.mock('@/api/generated/model-management/model-management', () => ({
  useListVectorStores: vi.fn(() => ({ data: { data: { items: [], total: 0, page: 1, size: 50 } } })),
  useListRerankConfigs: vi.fn(() => ({
    data: {
      data: {
        items: [
          { id: 3, provider: 'bge', model_name: 'bge-reranker-v2-m3', model_display_name: 'bge-reranker-v2-m3', is_enabled: true },
        ],
      },
    },
  })),
}))

vi.mock('@/api/generated/pipeline/pipeline', () => ({
  getListVectorCollectionsQueryOptions: vi.fn(() => ({
    queryKey: ['vector-collections-mock'],
    queryFn: async () => ({ data: { items: [], total: 0, page: 1, size: 100 } }),
  })),
}))

import { Component } from './PresetsPage'

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <Component />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('PresetsPage', () => {
  it('渲染模版卡片、当前使用徽章与计数', () => {
    renderPage()

    expect(screen.getByText('问答模板', { selector: 'h1' })).toBeInTheDocument()
    expect(screen.getByText('快速问答')).toBeInTheDocument()
    expect(screen.getByText('深度研究')).toBeInTheDocument()
    expect(screen.getByText('代码库问答')).toBeInTheDocument()
    expect(screen.getAllByText('当前使用').length).toBe(1)
    expect(
      screen.getByText((_, el) => el?.tagName === 'SPAN' && el.textContent === '共 5 个模板 · 4 个启用'),
    ).toBeInTheDocument()
    // 卡片指标：TopN 与重排模型
    expect(
      screen.getAllByText((_, el) => Boolean(el?.textContent?.includes('TopN 8'))).length,
    ).toBeGreaterThan(0)
    expect(screen.getAllByText(/重排/).length).toBeGreaterThan(0)
    // 系统预置模版带「系统」徽章（fixture 共 5 行：4 自定义 + 1 系统）
    expect(screen.getByText('系统')).toBeInTheDocument()
  })

  it('系统预置模版不可进入编辑（配置按钮禁用，点卡片提示）', async () => {
    const { toast } = await import('sonner')
    renderPage()

    const buttons = screen.getAllByText('配置')
    const systemBtn = buttons[buttons.length - 1] as HTMLButtonElement // 通用问答（系统）
    expect(systemBtn).toBeDisabled()
    // 点卡片主体：toast 提示而非打开抽屉
    fireEvent.click(screen.getByText('通用问答'))
    expect(screen.queryByText('模板配置')).not.toBeInTheDocument()
    expect(toast.info).toHaveBeenCalledWith(expect.stringContaining('系统预置模版不可编辑'))
  })

  it('点击「配置」打开四节折叠抽屉并回填', () => {
    renderPage()

    const buttons = screen.getAllByText('配置')
    fireEvent.click(buttons[0]) // 快速问答

    expect(screen.getByText('模板配置')).toBeInTheDocument()
    expect(screen.getByText(/当前编辑：快速问答/)).toBeInTheDocument()
    // ①② 默认展开，③④ 折叠标签可见
    expect(screen.getByText('基本信息')).toBeInTheDocument()
    expect(screen.getByText('知识库')).toBeInTheDocument()
    expect(screen.getByText('检索配置')).toBeInTheDocument()
    expect(screen.getByText('上下文')).toBeInTheDocument()
    // 基本信息：名称与说明回填
    expect(screen.getByLabelText(/模板名/)).toHaveValue('快速问答')
    expect(screen.getByLabelText('说明')).toHaveValue('低延迟优先')
    // 保存按钮存在
    expect(screen.getByText('保存模板')).toBeInTheDocument()
  })

  it('「新建模板」打开抽屉为新建模式（无当前编辑摘要）', () => {
    renderPage()

    fireEvent.click(screen.getByText('新建模板'))
    expect(screen.getByRole('heading', { name: '新建模板' })).toBeInTheDocument()
    expect(screen.queryByText(/当前编辑：/)).not.toBeInTheDocument()
    expect(screen.getByLabelText(/模板名/)).toHaveValue('')
  })
})
