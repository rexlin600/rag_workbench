import { fireEvent, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { Component as TaskModelsPage } from '@/features/system/pages/LlmRolesPage'
import { useListLlmTasks } from '@/api/generated/model-management/model-management'

const llms = [{ id: 1, provider: 'qwen', provider_display_name: 'qwen', model_name: 'qwen-max', model_display_name: 'qwen-max' }]
const prompts = [
  { id: 13, template_code: 'judge', template_name: '评分准则', template_type: 20, user_prompt_template: '{{answer}}' },
  { id: 14, template_code: 'extract', template_name: '图谱抽取', template_type: 19, user_prompt_template: '{{answer}}' },
  { id: 15, template_code: 'optimize', template_name: '提示词优化', template_type: 14, user_prompt_template: '{{answer}}' },
]
const llmTasks = [
  { id: 11, task_type: 'eval', name: '评测 LLM', description: 'RAGAS 评测裁判。', llm_config_id: 1, prompt_template_id: 13, llm_parameters: { temperature: 0 }, enabled: true },
  { id: 12, task_type: 'graph_extract', name: '抽取 LLM', description: '图谱抽取。', llm_config_id: 1, prompt_template_id: 14, llm_parameters: { temperature: 0.1 }, enabled: true },
  // prompt_optimize 未创建：显示「配置此任务」引导卡
]

const createLlmTask = vi.fn(async () => ({ data: llmTasks[0] }))
const updateLlmTask = vi.fn(async () => ({ data: llmTasks[0] }))
const deleteLlmTask = vi.fn(async () => ({ data: undefined }))

// ProviderIconSelect 为 radix 组合框；测试以原生 select 等价替换，使 fireEvent.change 可驱动 onValueChange
vi.mock('@/features/model-management/components/ModelMgmtProviderIcon', async (importOriginal) => {
  const { createElement } = await import('react')
  const actual = await importOriginal<typeof import('@/features/model-management/components/ModelMgmtProviderIcon')>()
  // 通用原生 select 替身：props.value 受控 + options 选项，使 fireEvent.change 可驱动 onValueChange
  const asSelect = (props: {
    'aria-label'?: string
    id?: string
    value?: string
    options: Array<{ value: string; label: string }>
    onValueChange: (v: string) => void
  }) =>
    createElement(
      'select',
      {
        id: props.id,
        'aria-label': props['aria-label'],
        value: props.value,
        onChange: (e: { target: { value: string } }) => props.onValueChange(e.target.value),
      },
      props.options.map((o) => createElement('option', { key: o.value, value: o.value }, o.label)),
    )
  return {
    ...actual,
    ProviderIconSelect: (props: {
      'aria-label'?: string
      id?: string
      value?: string
      options: Array<{ value: string; label: string }>
      onValueChange: (v: string) => void
    }) => asSelect(props),
    ModelMgmtProviderIcon: (props: {
      id?: string
      'aria-label'?: string
      ariaLabel?: string
      value?: string
      options: Array<{ value: string; label: string }>
      onValueChange: (v: string) => void
    }) =>
      createElement(
        'select',
        {
          id: props.id,
          'aria-label': props['aria-label'] ?? props.ariaLabel,
          value: props.value,
          onChange: (e: { target: { value: string } }) => props.onValueChange(e.target.value),
        },
        props.options.map((o) => createElement('option', { key: o.value, value: o.value }, o.label)),
      ),
  }
})

vi.mock('@/api/generated/model-management/model-management', () => ({
  getListLlmTasksQueryKey: () => ['/api/v1/llm-tasks'],
  useListLlmTasks: vi.fn(() => ({
    data: { data: { items: llmTasks, total: llmTasks.length, page: 1, size: 100 } },
    isLoading: false,
  })),
  useCreateLlmTask: vi.fn(() => ({ mutateAsync: createLlmTask, isPending: false })),
  useUpdateLlmTask: vi.fn(() => ({ mutateAsync: updateLlmTask, isPending: false })),
  useDeleteLlmTask: vi.fn(() => ({ mutateAsync: deleteLlmTask, isPending: false })),
  useListLlmConfigs: vi.fn(() => ({ data: { data: { items: llms } } })),
  useListPrompts: vi.fn(() => ({ data: { data: { items: prompts } } })),
  useTestLlmConfigConnection: vi.fn(() => ({ mutateAsync: vi.fn(async () => ({ data: { ok: true } })), isPending: false })),
  useListBindableCredentials: vi.fn(() => ({ data: { data: [] } })),
}))

function renderPage(items: typeof llmTasks = llmTasks) {
  vi.mocked(useListLlmTasks).mockReturnValue({
    data: { data: { items, total: items.length, page: 1, size: 100 } },
    isLoading: false,
  } as never)
  return render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><TaskModelsPage /></MemoryRouter></QueryClientProvider>)
}

describe('TaskModelsPage（DB 驱动任务类型）', () => {
  it('默认空态：无任务行时不预置任何卡片（内建类型不在页面展示），保留新增入口', () => {
    vi.mocked(useListLlmTasks).mockReturnValue({
      data: { data: { items: [], total: 0, page: 1, size: 100 } },
      isLoading: false,
    } as never)
    renderPage([])
    expect(screen.getByRole('heading', { name: '任务模型', level: 1 })).toBeInTheDocument()
    expect(screen.getByText('暂无任务模型')).toBeInTheDocument()
    // 内建三类不做页面预置展示
    expect(screen.queryByText('提示词优化')).not.toBeInTheDocument()
    expect(screen.queryByText('评测 LLM')).not.toBeInTheDocument()
    expect(screen.queryByText('抽取 LLM')).not.toBeInTheDocument()
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
    // 新增入口与引导链接保留
    expect(screen.getByRole('button', { name: /新增任务类型/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '问答预设' })).toHaveAttribute('href', '/system/qa-presets')
  })

  it('打开抽屉（编辑模式）：任务信息节回填类型/名称/描述，类型只读', () => {
    renderPage()
    fireEvent.click(within(screen.getByRole('heading', { name: '评测 LLM' }).closest('.card') as HTMLElement).getByRole('button', { name: '编辑' }))
    const dialog = screen.getByRole('dialog', { name: '任务配置' })
    // 平铺结构：字段直接可见（类型只读 / 名称 / LLM / 提示词 / 测试凭据）
    expect((within(dialog).getByLabelText(/任务类型/) as HTMLInputElement).disabled).toBe(true)
    expect(within(dialog).getByRole('textbox', { name: /任务名称/ })).toBeInTheDocument()
    expect(within(dialog).getByLabelText(/LLM 绑定/)).toBeInTheDocument()
    expect(within(dialog).getByLabelText(/提示词绑定/)).toBeInTheDocument()
    expect(within(dialog).getByLabelText('测试凭据')).toBeInTheDocument()
  })

  it('创建模式：选择内建类型自动带入默认名称与描述', () => {
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: /新增任务类型/ }))
    const dialog = screen.getByRole('dialog', { name: '任务配置' })
    fireEvent.change(within(dialog).getByLabelText(/任务类型/), { target: { value: 'prompt_optimize' } })
    // 内建类型自动带入默认名称与描述
    expect(within(dialog).getByRole('textbox', { name: /任务名称/ })).toHaveValue('提示词优化')
    expect((within(dialog).getByRole('textbox', { name: /任务描述/ }) as HTMLTextAreaElement).value).toContain('模板库提示词的智能改写')
  })

  it('创建模式：已配置类型置灰禁选，不再提供自定义任务类型', () => {
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: /新增任务类型/ }))
    const dialog = screen.getByRole('dialog', { name: '任务配置' })
    const typeSelect = within(dialog).getByLabelText(/任务类型/)
    // eval / graph_extract 已有配置 → option disabled；prompt_optimize 未配置 → 可选
    expect(within(typeSelect).getByRole('option', { name: /评测 LLM/ })).toBeDisabled()
    expect(within(typeSelect).getByRole('option', { name: /抽取 LLM/ })).toBeDisabled()
    expect(within(typeSelect).getByRole('option', { name: /提示词优化/ })).toBeEnabled()
    // 自定义任务类型入口已移除
    expect(within(typeSelect).queryByRole('option', { name: /自定义/ })).toBeNull()
    expect(within(dialog).queryByPlaceholderText('自定义类型 key（小写字母开头）')).toBeNull()
  })

  it('创建模式：选定类型与 LLM 绑定后参数预填默认值，payload 携带默认参数', async () => {
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: /新增任务类型/ }))
    const dialog = screen.getByRole('dialog', { name: '任务配置' })
    fireEvent.change(within(dialog).getByLabelText(/任务类型/), { target: { value: 'prompt_optimize' } })
    // 选定类型即预填默认参数（温度随类型建议值 0.4）
    expect(within(dialog).getByLabelText('温度')).toHaveValue(0.4)
    expect(within(dialog).getByLabelText('max_tokens')).toHaveValue(4096)
    expect(within(dialog).getByLabelText('超时秒数')).toHaveValue(60)
    expect(within(dialog).getByLabelText('重试次数')).toHaveValue(2)
    fireEvent.change(within(dialog).getByLabelText(/LLM 绑定/), { target: { value: '1' } })
    fireEvent.change(within(dialog).getByLabelText(/提示词绑定/), { target: { value: '15' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '保存' }))
    await vi.waitFor(() => {
      // 抽屉关闭 = 创建成功（失败时停留抽屉并 toast）
      expect(screen.queryByRole('dialog', { name: '任务配置' })).toBeNull()
    })
    expect(createLlmTask).toHaveBeenCalledWith({
      data: expect.objectContaining({
        task_type: 'prompt_optimize',
        llm_config_id: 1,
        prompt_template_id: 15,
        llm_parameters: expect.objectContaining({
          temperature: 0.4,
          max_tokens: 4096,
          timeout: 60,
          max_retries: 2,
        }),
      }),
    })
  })

  it('停用走 PUT 全量更新（enabled 覆盖），删除走 DELETE', async () => {
    renderPage()
    const card = screen.getByRole('heading', { name: '抽取 LLM' }).closest('.card') as HTMLElement
    fireEvent.click(within(card).getByRole('switch', { name: '启用 抽取 LLM' }))
    await vi.waitFor(() => {
      expect(updateLlmTask).toHaveBeenCalledWith(
        expect.objectContaining({
          id: 12,
          data: expect.objectContaining({ enabled: false, llm_config_id: 1, prompt_template_id: 14 }),
        }),
      )
    })

    window.confirm = vi.fn(() => true)
    fireEvent.click(within(card).getByRole('button', { name: '删除' }))
    await vi.waitFor(() => {
      expect(deleteLlmTask).toHaveBeenCalledWith({ id: 12 })
    })
  })
})
