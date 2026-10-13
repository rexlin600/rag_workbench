import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Component as PromptsPage } from './PromptsPage'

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
  useCreatePrompt: mutation,
  useUpdatePrompt: mutation,
  useDeletePrompt: mutation,
  useSetPromptStatus: mutation,
  useBatchPrompts: mutation,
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
    expect(screen.getByRole('heading', { name: '提示词模板' })).toBeInTheDocument()
    expect(screen.getByText('RAG 系统问答')).toBeInTheDocument()
    expect(screen.getAllByText('用户引导').length).toBeGreaterThanOrEqual(1) // 行 + 下拉选项
    expect(screen.getAllByText('RAG 问答').length).toBeGreaterThanOrEqual(1) // 类型胶囊 + 下拉选项
    expect(screen.getByText('系统 + 用户')).toBeInTheDocument() // 双段徽章
    expect(screen.getByText('{{context}} {{history}} {{question}}')).toBeInTheDocument()
    expect(screen.getByText('v3')).toBeInTheDocument()
  })

  it('模糊搜索 + 类型下拉双条件过滤', () => {
    renderPage()
    fireEvent.change(screen.getByPlaceholderText('搜索模板名 / 变量 / 类型…'), { target: { value: 'RAG' } })
    expect(screen.getByText('RAG 系统问答')).toBeInTheDocument()
    expect(screen.queryByText('首次使用引导')).not.toBeInTheDocument() // 「用户引导」胶囊/下拉仍存在，以行描述为准
    fireEvent.change(screen.getByPlaceholderText('搜索模板名 / 变量 / 类型…'), { target: { value: '' } })
    fireEvent.change(screen.getByLabelText('类型筛选'), { target: { value: 'guide' } })
    expect(screen.queryByText('RAG 系统问答')).not.toBeInTheDocument()
    expect(screen.queryByText('检索问答主模板')).not.toBeInTheDocument()
    expect(screen.getAllByText('用户引导').length).toBeGreaterThanOrEqual(1)
  })

  it('编辑抽屉：试运行按钮置灰（契约未提供运行端点），保存生成新版本提示', () => {
    renderPage()
    fireEvent.click(screen.getAllByRole('button', { name: '编辑' })[0])
    expect(screen.getByText('模板编辑')).toBeInTheDocument()
    expect(screen.getByText(/保存生成新版本（当前 v3 → v4）/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /试运行/ })).toBeDisabled()
    expect(screen.getAllByText('变量').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('{{context}}').length).toBeGreaterThanOrEqual(1)
  })
})
