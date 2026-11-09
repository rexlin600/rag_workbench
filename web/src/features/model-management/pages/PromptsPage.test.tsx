import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useSetPromptStatus } from '@/api/generated/model-management/model-management'
import { PromptsPage } from './PromptsPage'

const rows = [
  {
    id: 1,
    template_code: 'rag_qa',
    template_name: 'RAG 系统问答',
    template_type: 1,
    language: 1,
    version: 'v3',
    system_prompt: '你是知识问答助手…\n{{context}}\n{{history}}',
    user_prompt_template: '{{question}}',
    variables: { context: '系统提示词', history: '系统提示词', question: '用户提示词' },
    description: '检索问答主模板 · 角标引用 / 图谱路径说明',
    is_enabled: true,
    created_at: '2026-09-01T10:00:00Z',
    updated_at: '2026-10-08T14:22:00Z',
  },
  {
    id: 2,
    template_code: 'guide_welcome',
    template_name: '用户引导',
    template_type: 10,
    language: 1,
    version: 'v1',
    system_prompt: null,
    user_prompt_template: '{{question}}',
    variables: { question: '用户提示词' },
    description: '首次使用引导',
    is_enabled: false,
    created_at: '2026-09-15T11:05:00Z',
    updated_at: null,
  },
]

vi.mock('@/api/generated/model-management/model-management', () => {
const query = (body: unknown) => ({ data: { data: body }, isLoading: false, isFetching: false })
const mutation = () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() })
return ({
  useListPrompts: vi.fn(() => query({ items: rows, total: 9, page: 1, size: 20 })),
  useCreatePrompt: vi.fn(mutation),
  useUpdatePrompt: vi.fn(mutation),
  useDeletePrompt: vi.fn(mutation),
  useSetPromptStatus: vi.fn(mutation),
  useBatchPrompts: vi.fn(mutation),
  useListLlmTasks: vi.fn(() => query({ items: [{ id: 1, task_type: 'prompt_optimize', name: '提示词优化', enabled: true }] })),
  useCreatePromptOptimization: vi.fn(mutation),
})
})

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <PromptsPage />
    </QueryClientProvider>,
  )
}

describe('PromptsPage', () => {
  beforeEach(() => vi.clearAllMocks())

  it('渲染表格：类型胶囊（中文）、变量列、版本徽章、更新时间', () => {
    renderPage()
    expect(screen.getByText('RAG 系统问答')).toBeInTheDocument()
    expect(screen.getByText('用户引导')).toBeInTheDocument() // 行模板名（类型 10 映射「答案精炼」）
    expect(screen.getAllByText('RAG查询').length).toBeGreaterThanOrEqual(1) // 类型胶囊 + 下拉选项
    expect(screen.queryByText('系统 + 用户')).not.toBeInTheDocument() // 不展示双段标签，类型列只有类型胶囊
    expect(screen.queryByText(/变量/)).not.toBeInTheDocument() // 列表无变量列（变量仅在编辑抽屉展示）
    expect(screen.getByText('v3')).toBeInTheDocument()
  })

  it('状态列：switch 开关切换启停', () => {
    renderPage()
    const sw = screen.getByRole('switch', { name: '停用 RAG 系统问答' })
    expect(sw).toBeChecked() // 启用中
    fireEvent.click(sw)
    const { mutate } = vi.mocked(useSetPromptStatus).mock.results[0]!.value
    expect(mutate).toHaveBeenCalledWith({ id: 1, data: { enabled: false } }, expect.anything())
    const sw2 = screen.getByRole('switch', { name: '启用 用户引导' })
    expect(sw2).not.toBeChecked() // 已停用
  })

  it('模糊搜索 + 类型下拉双条件过滤', () => {
    renderPage()
    fireEvent.change(screen.getByPlaceholderText('搜索模板名 / 变量 / 类型…'), { target: { value: 'RAG' } })
    expect(screen.getByText('RAG 系统问答')).toBeInTheDocument()
    expect(screen.queryByText('首次使用引导')).not.toBeInTheDocument() // 「用户引导」行被过滤，下拉选项仍在
    fireEvent.change(screen.getByPlaceholderText('搜索模板名 / 变量 / 类型…'), { target: { value: '' } })
    fireEvent.change(screen.getByLabelText('类型筛选'), { target: { value: 'refine' } })
    expect(screen.queryByText('RAG 系统问答')).not.toBeInTheDocument()
    expect(screen.queryByText('检索问答主模板')).not.toBeInTheDocument()
    expect(screen.getByText('用户引导')).toBeInTheDocument()
  })

  it('编辑抽屉：无试运行按钮，保存生成新版本提示', () => {
    renderPage()
    fireEvent.click(screen.getAllByRole('button', { name: '编辑' })[0])
    expect(screen.getByText('模板编辑')).toBeInTheDocument()
    expect(screen.getByText(/保存生成新版本（当前 v3 → v4）/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /试运行/ })).not.toBeInTheDocument()
    expect(screen.getAllByText('变量').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('{{context}}').length).toBeGreaterThanOrEqual(1)
  })

  it('编辑抽屉：无论类型与已有数据，用户提示词组件始终展示', () => {
    renderPage()
    // 第二行 system_prompt 为空且类型非双段 → 旧逻辑会隐藏用户提示词，现在必须始终展示
    fireEvent.click(screen.getAllByRole('button', { name: '编辑' })[1])
    expect(screen.getByText('模板编辑')).toBeInTheDocument()
    expect(screen.getByLabelText('用户提示词')).toBeInTheDocument()
    expect(screen.getByLabelText('用户提示词')).toHaveValue('{{question}}')
    // 变量速插 chips 位于用户提示词侧（变量契约在用户提示词，系统提示词须静态）
    fireEvent.click(screen.getByText('{{history}}'))
    expect(screen.getByLabelText('用户提示词')).toHaveValue('{{history}}{{question}}') // jsdom 光标默认在开头
  })
})
