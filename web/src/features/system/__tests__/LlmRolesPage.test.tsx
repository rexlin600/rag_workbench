import { fireEvent, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component as LlmRolesPage } from '@/features/system/pages/LlmRolesPage'

const llms = [
  { id: 1, provider: 'qwen', provider_display_name: 'qwen', model_name: 'qwen-max', model_display_name: 'qwen-max' },
  { id: 2, provider: 'deepseek', provider_display_name: 'deepseek', model_name: 'deepseek-v3', model_display_name: 'deepseek-v3' },
  { id: 3, provider: 'openai', provider_display_name: 'openai', model_name: 'gpt-4o-mini', model_display_name: 'gpt-4o-mini' },
]

const prompts = [
  { id: 11, template_code: 'intent_v1', template_name: '意图路由 v1', template_type: 12, user_prompt_template: '{{question}}' },
  { id: 12, template_code: 'rewrite_v2', template_name: '查询改写 v3', template_type: 2, user_prompt_template: '{{question}}' },
  { id: 13, template_code: 'judge_v1', template_name: '评分准则 v1', template_type: 20, user_prompt_template: '{{answer}}' },
  { id: 14, template_code: 'extract_v2', template_name: '抽取模板 v2', template_type: 19, user_prompt_template: '{{answer}}' },
]

/** 四个角色已绑定，prompt_optimize 未绑定（= 停用）。 */
const qaConfig = {
  id: 1,
  name: '默认配置',
  description: null,
  is_active: true,
  answer_llm_config: { llm_config_id: 1, prompt_template_id: 11 },
  fast_llm_config: {
    intent: { llm_config_id: 1, prompt_template_id: 11, llm_parameters: { temperature: 0.1 } },
    eval: { llm_config_id: 2, prompt_template_id: 13, llm_parameters: { temperature: 0 } },
    graph_extract: { llm_config_id: 1, prompt_template_id: 14, llm_parameters: { temperature: 0.1 } },
    prompt_optimize: {},
  },
  rewrite_scene: {
    enabled: true,
    llm_config_id: 2,
    prompt_template_id: 12,
    llm_parameters: { temperature: 0.2 },
    prompt_template_mode: 'system',
    max_query_chars: 1000,
  },
}

const updateMutateAsync = vi.fn(async () => ({ data: qaConfig }))
const testMutateAsync = vi.fn(async () => ({ data: { ok: true, message: '连通正常', latency_ms: 320 } }))

vi.mock('@/api/generated/qa/qa', () => ({
  getGetQaConfigQueryKey: () => ['/api/v1/qa/config'],
  useGetQaConfig: vi.fn(() => ({ data: { data: qaConfig }, isLoading: false, isFetching: false })),
  useUpdateQaConfig: vi.fn(() => ({ mutateAsync: updateMutateAsync, isPending: false })),
}))

vi.mock('@/api/generated/model-management/model-management', () => ({
  useListLlmConfigs: vi.fn(() => ({ data: { data: { items: llms, total: 3, page: 1, size: 200 } }, isLoading: false })),
  useListPrompts: vi.fn(() => ({ data: { data: { items: prompts, total: 4, page: 1, size: 200 } }, isLoading: false })),
  useTestLlmConfigConnection: vi.fn(() => ({ mutateAsync: testMutateAsync, isPending: false })),
}))

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LlmRolesPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('LlmRolesPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('渲染五个系统角色卡与计数（4 启用 · 1 停用）', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: '问答编排', level: 1 })).toBeInTheDocument()
    for (const name of ['意图识别', '检索规划', '提示词优化', '评测 LLM', '抽取 LLM']) {
      expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    }
    expect(screen.getByText('4', { selector: '.toolbar b.num' })).toBeInTheDocument()
    expect(screen.getByText('1', { selector: '.toolbar b.num' })).toBeInTheDocument()
    // 停用卡半透明 + 调用链标注跳过
    expect(document.querySelector('.role-card.off')).toBeTruthy()
    expect(screen.getByText('[ 提示词优化 · 停用跳过 ]')).toBeInTheDocument()
  })

  it('角色卡展示绑定摘要（LLM · 提示词 · 温度）', () => {
    renderPage()
    const intentCard = screen.getByRole('heading', { name: /意图识别/ }).closest('.role-card') as HTMLElement
    const metrics = intentCard.querySelector('.metrics') as HTMLElement
    expect(metrics.textContent).toContain('qwen-max')
    expect(metrics.textContent).toContain('意图路由 v1')
    expect(metrics.textContent).toContain('0.1')
  })

  it('点击配置打开抽屉：三节（绑定 / LLM 参数 / 测试连接）与回填', () => {
    renderPage()
    fireEvent.click(screen.getAllByRole('button', { name: '配置' })[0])
    const dialog = screen.getByRole('dialog', { name: '角色配置' })
    expect(within(dialog).getByText('当前编辑：意图识别；保存后即时生效于问答链路')).toBeInTheDocument()
    expect(within(dialog).getByText('绑定')).toBeInTheDocument()
    expect(within(dialog).getByText('LLM 参数')).toBeInTheDocument()
    // 「测试连接」同时出现在分节标题与按钮上
    expect(within(dialog).getAllByText('测试连接').length).toBeGreaterThanOrEqual(2)
    expect((within(dialog).getByLabelText(/LLM 绑定/) as HTMLSelectElement).value).toBe('1')
    expect((within(dialog).getByLabelText(/提示词绑定/) as HTMLSelectElement).value).toBe('11')
  })

  it('保存走 useUpdateQaConfig（fast_llm_config 角色节整体提交）', async () => {
    renderPage()
    fireEvent.click(screen.getAllByRole('button', { name: '配置' })[0])
    fireEvent.click(within(screen.getByRole('dialog', { name: '角色配置' })).getByRole('button', { name: '保存' }))
    expect(updateMutateAsync).toHaveBeenCalledTimes(1)
    expect(updateMutateAsync).toHaveBeenCalledWith({
      data: {
        fast_llm_config: {
          intent: {
            llm_config_id: 1,
            prompt_template_id: 11,
            llm_parameters: { temperature: 0.1 },
          },
        },
      },
    })
  })
})
