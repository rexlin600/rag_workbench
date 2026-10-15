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
const qaConfig = {
  id: 1, name: '默认配置', is_active: true, answer_llm_config: {}, rewrite_scene: {},
  fast_llm_config: {
    eval: { llm_config_id: 1, prompt_template_id: 13, llm_parameters: { temperature: 0 } },
    graph_extract: { llm_config_id: 1, prompt_template_id: 14, llm_parameters: { temperature: 0.1 } },
    prompt_optimize: { llm_config_id: 1, prompt_template_id: 15, llm_parameters: { temperature: 0.2 } },
  },
}

vi.mock('@/api/generated/qa/qa', () => ({
  getGetQaConfigQueryKey: () => ['/api/v1/qa/config'],
  useGetQaConfig: vi.fn(() => ({ data: { data: qaConfig }, isLoading: false })),
  useUpdateQaConfig: vi.fn(() => ({ mutateAsync: vi.fn(async () => ({ data: qaConfig })), isPending: false })),
}))
vi.mock('@/api/generated/model-management/model-management', () => ({
  useListLlmConfigs: vi.fn(() => ({ data: { data: { items: llms } } })),
  useListPrompts: vi.fn(() => ({ data: { data: { items: prompts } } })),
  useTestLlmConfigConnection: vi.fn(() => ({ mutateAsync: vi.fn(async () => ({ data: { ok: true } })), isPending: false })),
  useListBindableCredentials: vi.fn(() => ({ data: { data: [] } })),
  getListLlmConfigsQueryOptions: () => ({ queryKey: ['llms'] }),
}))

function renderPage() {
  return render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><TaskModelsPage /></MemoryRouter></QueryClientProvider>)
}

describe('TaskModelsPage', () => {
  it('只展示三个后台支撑任务，并指向 Agent 预设', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '任务模型', level: 1 })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Agent 预设' })).toHaveAttribute('href', '/system/agent-presets')
    for (const name of ['提示词优化', '评测 LLM', '抽取 LLM']) expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '意图识别' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '检索规划' })).not.toBeInTheDocument()
    // 卡片不再有无凭据语义的「测试角色」快捷入口：测试连接统一收敛到抽屉（可选凭据）
    expect(screen.queryByRole('button', { name: /更多操作/ })).not.toBeInTheDocument()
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
})
