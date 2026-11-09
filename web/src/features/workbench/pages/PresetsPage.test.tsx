import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const { createMutate, patchMutate } = vi.hoisted(() => ({ createMutate: vi.fn(), patchMutate: vi.fn() }))

const retrievalBase = {
  retrieve_n: 24,
  top_k: 10,
  similarity_threshold: 0.35,
  retrieval_mode: 'hybrid' as const,
  enable_rerank: true,
  rerank_model_id: 3,
  rerank_top_n: 10,
}
const contextBase = {
  enable_parent_context: false,
  inject_parent_content: false,
  parent_inject_mode: 'window' as const,
  parent_window_tokens: 600,
  parent_max_tokens: 8000,
}

const agentFields = { intent_config: { llm_config_id: 1, prompt_template_id: 11, llm_parameters: {} }, planner_config: { enabled: true, llm_config_id: 1, prompt_template_id: 12, llm_parameters: {}, max_query_chars: 1000 }, schema_version: 1, revision: 1, is_system: false }
// 唯一启用契约：列表最多一行 enabled=true（问答生效预设）
const presetsFixture = {
  data: [
    { ...agentFields, id: 11, name: '快速问答', description: '低延迟优先', enabled: false, is_current: false, retrieval_config: retrievalBase, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { ...agentFields, id: 12, name: '精准检索', description: '混合检索 + 重排序', enabled: true, is_current: true, retrieval_config: retrievalBase, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { ...agentFields, id: 13, name: '深度研究', description: '全局检索 + 图谱扩展 + 长上下文', enabled: false, is_current: false, retrieval_config: { ...retrievalBase, retrieval_mode: 'global' }, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { ...agentFields, id: 14, name: '代码库问答', description: '仓库语料专用', enabled: false, is_current: false, retrieval_config: { ...retrievalBase, retrieval_mode: 'graph' }, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
    { ...agentFields, id: 15, name: '通用问答', description: '系统预置', enabled: false, is_current: false, is_system: true, retrieval_config: retrievalBase, context_config: contextBase, kb_filter: null, created_at: '2026-10-01T00:00:00Z' },
  ],
}

vi.mock('@/api/generated/qa/qa', () => ({
  useListPresets: vi.fn(() => ({ data: presetsFixture, isLoading: false })),
  useCreatePreset: vi.fn(() => ({ mutate: createMutate, isPending: false })),
  useUpdatePreset: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
  usePatchPreset: vi.fn(() => ({ mutate: patchMutate })),
  useDeletePreset: vi.fn(() => ({ mutateAsync: vi.fn() })),
  getListPresetsQueryKey: vi.fn(() => ['/api/v1/qa/presets']),
  // 问答流程弹窗默认关闭（query enabled=false），仅要求导出存在
  useGetQaFlow: vi.fn(() => ({ data: null, isLoading: false, isError: false, refetch: vi.fn(), isFetching: false })),
}))

vi.mock('@/api/generated/model-management/model-management', () => ({
  useListLlmConfigs: vi.fn(() => ({ data: { data: { items: [{ id: 1, model_name: 'qwen', model_display_name: 'Qwen', is_enabled: true }] } } })),
  useListPrompts: vi.fn(() => ({ data: { data: { items: [{ id: 11, template_name: '意图', template_type: 12, is_enabled: true }, { id: 12, template_name: '规划', template_type: 2, is_enabled: true }] } } })),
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

import { useListPresets } from '@/api/generated/qa/qa'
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
  it('无预设时展示「暂无问答预设」引导与新建入口', () => {
    vi.mocked(useListPresets).mockReturnValueOnce({ data: { data: [] }, isLoading: false } as never)
    renderPage()

    expect(screen.getByText('暂无问答预设', { selector: '.e-t' })).toBeInTheDocument()
    expect(screen.getByText(/预设不再内置/)).toBeInTheDocument()
    expect(screen.getByText(/「新建问答预设」/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /新建问答预设/ })).toBeInTheDocument()
    expect(screen.queryByText('快速问答')).not.toBeInTheDocument()
  })

  it('渲染预设卡片、问答生效徽章与工具栏生效预设提示', () => {
    renderPage()

    expect(screen.getByText('问答预设', { selector: 'h1' })).toBeInTheDocument()
    expect(screen.getByText('快速问答')).toBeInTheDocument()
    expect(screen.getByText('深度研究')).toBeInTheDocument()
    expect(screen.getByText('代码库问答')).toBeInTheDocument()
    // 唯一启用：仅 enabled=true 的预设带「问答生效中」徽章
    expect(screen.getAllByText('问答生效中').length).toBe(1)
    expect(
      screen.getByText((_, el) => el?.tagName === 'SPAN' && el.textContent === '共 5 个预设 · 全局仅一个启用 · 问答生效：精准检索'),
    ).toBeInTheDocument()
    // 卡片指标：TopN 与重排模型
    expect(
      screen.getAllByText((_, el) => Boolean(el?.textContent?.includes('TopN 10'))).length,
    ).toBeGreaterThan(0)
    expect(screen.getAllByText(/重排/).length).toBeGreaterThan(0)
    // 系统预设带「系统」徽章（fixture 共 5 行：4 自定义 + 1 系统）
    expect(screen.getByText('系统')).toBeInTheDocument()
  })

  it('启用开关为唯一启用语义：PATCH 仅携带 enabled，toast 说明其余预设自动停用', () => {
    renderPage()

    // 启用停用中的「快速问答」→ enabled=true（后端接管生效位）
    fireEvent.click(screen.getByRole('switch', { name: '启用 快速问答' }))
    expect(patchMutate).toHaveBeenCalledWith(
      { id: 11, data: { enabled: true } },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    )

    // 停用当前生效的「精准检索」→ enabled=false（问答回落系统默认）
    fireEvent.click(screen.getByRole('switch', { name: '启用 精准检索' }))
    expect(patchMutate).toHaveBeenCalledWith(
      { id: 12, data: { enabled: false } },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    )
  })

  it('系统预设可打开配置（名称锁定，说明/启用可改）', () => {
    renderPage()

    // 「配置」按钮对所有预设可用，系统预设同样打开编辑抽屉
    const buttons = screen.getAllByText('配置')
    fireEvent.click(buttons[buttons.length - 1]) // 通用问答（系统）
    expect(screen.getByText('配置问答预设')).toBeInTheDocument()

    // 名称锁定；说明与启用可改；走到最后一步出现保存
    const nameInput = screen.getByLabelText(/预设名称/) as HTMLInputElement
    expect(nameInput).toHaveValue('通用问答')
    expect(nameInput).toBeDisabled()
    expect(screen.getByLabelText('适用场景')).not.toBeDisabled()
    expect(screen.getByRole('switch')).not.toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    expect(screen.getByText('保存预设')).toBeInTheDocument()
    expect(screen.queryByText('复制为自定义预设')).not.toBeInTheDocument()
  })

  it('点系统预设卡片主体打开配置抽屉', () => {
    renderPage()

    fireEvent.click(screen.getByText('通用问答'))
    expect(screen.getByText('配置问答预设')).toBeInTheDocument()
  })

  it('点击「配置」打开抽屉：四步向导逐步展示分节卡，名称锁定回填', () => {
    renderPage()

    const buttons = screen.getAllByText('配置')
    fireEvent.click(buttons[0]) // 快速问答

    expect(screen.getByText('配置问答预设')).toBeInTheDocument()
    // 步骤条：四步 tab 可见
    expect(screen.getByRole('tab', { name: /基础信息/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /检索链路/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /召回与上下文/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /应答生成/ })).toBeInTheDocument()

    // 第 1 步：名称锁定回填，说明回填；知识库约束同展示，后续步骤未渲染
    const nameInput = screen.getByLabelText(/预设名称/) as HTMLInputElement
    expect(nameInput).toHaveValue('快速问答')
    expect(nameInput).toBeDisabled()
    expect(screen.getByLabelText('适用场景')).toHaveValue('低延迟优先')
    expect(screen.getByText('知识库约束')).toBeInTheDocument()
    expect(screen.queryByText('意图识别')).not.toBeInTheDocument()

    // 第 2 步：检索链路（意图识别 + 检索规划）
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    expect(screen.getByText('意图识别')).toBeInTheDocument()
    expect(screen.getByText('检索规划')).toBeInTheDocument()
    expect(screen.queryByText(/预设名称/)).not.toBeInTheDocument()

    // 第 3 步：召回与上下文
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    for (const title of ['召回与模式', '重排序', '上下文注入']) {
      expect(screen.getByText(title)).toBeInTheDocument()
    }

    // 上一步回退到第 2 步再前进
    fireEvent.click(screen.getByRole('button', { name: '上一步' }))
    expect(screen.getByText('检索规划')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))

    // 第 4 步：应答生成只配提示词模板（无任务模型 / 温度），保存出现
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    const answerCard = screen.getByText('应答生成', { selector: '.fcard-t' }).closest('.fcard') as HTMLElement
    expect(answerCard).toHaveTextContent('提示词模板')
    expect(answerCard).not.toHaveTextContent('任务模型')
    expect(answerCard).not.toHaveTextContent('温度')
    expect(screen.getByText('保存预设')).toBeInTheDocument()
    expect(screen.queryByText('复制为自定义预设')).not.toBeInTheDocument()
  })

  it('「新建问答预设」默认使用 20 / 0.2 / 10 质量基线，重排/上下文默认关闭', () => {
    renderPage()

    fireEvent.click(screen.getByText('新建问答预设'))
    expect(screen.getByRole('heading', { name: '新建问答预设' })).toBeInTheDocument()
    expect(screen.getByLabelText(/预设名称/)).toHaveValue('')

    // 前进到第 3 步（召回与上下文）校验默认基线
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    expect(screen.getByText('初始候选').closest('label')?.querySelector('input')).toHaveValue(20)
    expect(screen.getByText('相似度阈值').closest('label')?.querySelector('input')).toHaveValue(0.2)
    expect(screen.getByText('最终上下文').closest('label')?.querySelector('input')).toHaveValue(10)
    expect(screen.getByText('启用二阶段精排').closest('label')?.querySelector('input')).not.toBeChecked()
    expect(screen.getByText('启用父块上下文注入').closest('label')?.querySelector('input')).not.toBeChecked()

    // 最后一步：名称/模型未填 → 校验未过，保存禁用
    fireEvent.click(screen.getByRole('button', { name: '下一步' }))
    expect(screen.getByText('保存预设')).toBeDisabled()
  })
})
