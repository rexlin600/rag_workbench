import { fireEvent, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { Component as TaskModelsPage } from '@/features/system/pages/LlmRolesPage'

const llms = [{ id: 1, provider: 'qwen', provider_display_name: 'qwen', model_name: 'qwen-max', model_display_name: 'qwen-max' }]
const prompts = [
  { id: 13, template_code: 'judge', template_name: '评分准则', template_type: 20, user_prompt_template: '{{answer}}' },
  { id: 14, template_code: 'extract', template_name: '图谱抽取', template_type: 19, user_prompt_template: '{{answer}}' },
  { id: 15, template_code: 'optimize', template_name: '提示词优化', template_type: 14, user_prompt_template: '{{answer}}' },
]
const llmTasks = [
  { id: 11, task_type: 'eval', name: '评测 LLM', llm_config_id: 1, prompt_template_id: 13, llm_parameters: { temperature: 0 }, enabled: true },
  { id: 12, task_type: 'graph_extract', name: '抽取 LLM', llm_config_id: 1, prompt_template_id: 14, llm_parameters: { temperature: 0.1 }, enabled: true },
  // prompt_optimize 未创建：显示「新建」入口
]

const createLlmTask = vi.fn(async () => ({ data: llmTasks[0] }))
const updateLlmTask = vi.fn(async () => ({ data: llmTasks[0] }))
const deleteLlmTask = vi.fn(async () => ({ data: undefined }))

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

function renderPage() {
  return render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><TaskModelsPage /></MemoryRouter></QueryClientProvider>)
}

describe('TaskModelsPage', () => {
  it('展示三个后台支撑任务，未创建的类型给「新建」入口并指向 Agent 预设', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '任务模型', level: 1 })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Agent 预设' })).toHaveAttribute('href', '/system/agent-presets')
    for (const name of ['提示词优化', '评测 LLM', '抽取 LLM']) expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '意图识别' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '检索规划' })).not.toBeInTheDocument()
    // prompt_optimize 无记录：新建入口、无启停开关
    const uncreated = screen.getByRole('heading', { name: '提示词优化' }).closest('.role-card') as HTMLElement
    expect(within(uncreated).getByRole('button', { name: '新建' })).toBeInTheDocument()
    expect(within(uncreated).queryByRole('switch', { name: '启用 提示词优化' })).not.toBeInTheDocument()
    // 有记录的类型：编辑/启停/删除三件套
    const judge = screen.getByRole('heading', { name: '评测 LLM' }).closest('.role-card') as HTMLElement
    expect(within(judge).getByRole('button', { name: '配置' })).toBeInTheDocument()
    expect(within(judge).getByRole('switch', { name: '启用 评测 LLM' })).toBeInTheDocument()
    expect(within(judge).getByRole('button', { name: '删除' })).toBeInTheDocument()
  })

  it('支撑任务仍可打开模型、提示词与参数配置', () => {
    renderPage()
    const card = screen.getByRole('heading', { name: '评测 LLM' }).closest('.role-card') as HTMLElement
    fireEvent.click(within(card).getByRole('button', { name: '配置' }))
    const dialog = screen.getByRole('dialog', { name: '角色配置' })
    expect(within(dialog).getByText('绑定')).toBeInTheDocument()
    expect(within(dialog).getByText('LLM 参数')).toBeInTheDocument()
    // ③ 测试连接：提供「测试凭据」选择后才能发起测试
    expect(within(dialog).getByRole('button', { name: '测试连接' })).toBeInTheDocument()
    expect(within(dialog).getByLabelText('测试凭据')).toBeInTheDocument()
  })

  it('停用走 PUT 全量更新（enabled 覆盖），删除走 DELETE', async () => {
    renderPage()
    const card = screen.getByRole('heading', { name: '抽取 LLM' }).closest('.role-card') as HTMLElement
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
