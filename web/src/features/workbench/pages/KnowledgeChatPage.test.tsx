import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const streamMock = vi.fn(async () => {})
const stopMock = vi.fn()
vi.mock('@/api/sse', () => ({ useSSE: () => ({ stream: streamMock, stop: stopMock }) }))

const createSessionMock = vi.fn()

const now = new Date()
const todayIso = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 14, 32).toISOString()
const yesterdayIso = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1, 16, 20).toISOString()

const sessionsFixture = {
  data: {
    items: [
      { id: 1, title: 'GraphRAG 论文对比', pinned: false, created_at: todayIso, updated_at: todayIso, message_count: 2 },
      { id: 2, title: 'bge-m3 维度消融实验', pinned: false, created_at: yesterdayIso, updated_at: yesterdayIso, message_count: 5 },
    ],
    total: 2,
    page: 1,
    size: 100,
  },
}

const presetBase = {
  description: '全局检索 + 图谱扩展',
  enabled: true,
  is_current: false,
  retrieval_config: {
    retrieve_n: 24,
    top_k: 8,
    similarity_threshold: 0.35,
    retrieval_mode: 'hybrid' as const,
    enable_rerank: true,
    rerank_model_id: 3,
    rerank_top_n: 8,
  },
  context_config: {
    enable_parent_context: false,
    inject_parent_content: false,
    parent_inject_mode: 'window' as const,
    parent_window_tokens: 600,
    parent_max_tokens: 8000,
  },
  kb_filter: null,
  created_at: '2026-10-01T00:00:00Z',
}

const presetsFixture = {
  data: [
    { id: 11, name: '深度研究', ...presetBase, is_current: true },
    { id: 12, name: '快速问答', ...presetBase },
  ],
}

vi.mock('@/api/generated/qa/qa', () => ({
  useListSessions: vi.fn(() => ({ data: sessionsFixture, isLoading: false })),
  useCreateSession: vi.fn(() => ({ mutateAsync: createSessionMock })),
  useGetSession: vi.fn(() => ({ data: undefined, isLoading: false })),
  useUpdateSession: vi.fn(() => ({ mutate: vi.fn() })),
  useDeleteSession: vi.fn(() => ({ mutateAsync: vi.fn() })),
  useListPresets: vi.fn(() => ({ data: presetsFixture })),
  getSubmitQaAnswerUrl: vi.fn(() => '/api/v1/qa/answers'),
  getListSessionsQueryKey: vi.fn(() => ['/api/v1/qa/sessions']),
  getGetSessionQueryKey: vi.fn(() => ['/api/v1/qa/sessions/0']),
}))

vi.mock('@/api/generated/model-management/model-management', () => ({
  useListVectorStores: vi.fn(() => ({ data: { data: { items: [{ provider: 'milvus', vector_db_name: 'default' }] } } })),
  useListLlmConfigs: vi.fn(() => ({
    data: {
      data: {
        items: [
          { provider: 'openai', model_name: 'gpt-4o', model_display_name: 'gpt-4o', is_enabled: true },
          { provider: 'deepseek', model_name: 'deepseek-v3', model_display_name: 'deepseek-v3', is_enabled: true },
        ],
      },
    },
  })),
}))

vi.mock('@/api/generated/pipeline/pipeline', () => ({
  getListVectorCollectionsQueryOptions: vi.fn(() => ({
    queryKey: ['collections'],
    queryFn: async () => ({ data: { items: [{ name: 'news_kb', enable_hybrid_search: true }] } }),
  })),
}))

import { Component } from './KnowledgeChatPage'

function renderPage(initialEntry = '/workbench/chat') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/workbench/chat" element={<Component />} />
          <Route path="/workbench/chat/s/:sessionId" element={<Component />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('KnowledgeChatPage', () => {
  beforeEach(() => {
    streamMock.mockClear()
    createSessionMock.mockReset()
  })

  it('渲染三栏骨架：会话分组（今天/昨天）、空态引导、Composer 预设与模型', () => {
    renderPage()

    // 左栏：分组与会话
    expect(screen.getByText('今天')).toBeInTheDocument()
    expect(screen.getByText('昨天')).toBeInTheDocument()
    expect(screen.getByText('GraphRAG 论文对比')).toBeInTheDocument()
    expect(screen.getByText('bge-m3 维度消融实验')).toBeInTheDocument()
    expect(screen.getByText('新会话')).toBeInTheDocument()

    // 中栏空态
    expect(screen.getByText('从一个问题开始')).toBeInTheDocument()
    expect(screen.getByPlaceholderText(/输入问题/)).toBeInTheDocument()

    // 右栏引用面板空态
    expect(screen.getByText('暂无引用')).toBeInTheDocument()
    expect(screen.getByText('图谱关联')).toBeInTheDocument()

    // Composer 默认选中当前模版与第一个模型
    expect((screen.getByLabelText('问答模板') as HTMLSelectElement).value).toBe('11')
    expect(screen.getAllByText('gpt-4o').length).toBeGreaterThan(0)
  })

  it('空态建议 chip 回填输入框', () => {
    renderPage()
    fireEvent.click(screen.getByText('对比两个模型的索引成本'))
    expect(screen.getByPlaceholderText(/输入问题/)).toHaveValue('对比两个模型的索引成本')
  })

  it('发送：无会话时先 createSession 再走 SSE 流式（Enter 发送）', async () => {
    createSessionMock.mockResolvedValue({
      data: { id: 9, title: '测试', pinned: false, created_at: todayIso, updated_at: todayIso, message_count: 0 },
    })
    renderPage()

    // 先选择知识库（契约 R2：请求携带 libraries = LibraryRef 三元组）
    const kbSelect = (await screen.findByLabelText('知识库')) as HTMLSelectElement
    await waitFor(() => {
      expect(Array.from(kbSelect.options).some((o) => o.value === 'news_kb')).toBe(true)
    })
    fireEvent.change(kbSelect, { target: { value: 'news_kb' } })

    const textarea = screen.getByPlaceholderText(/输入问题/)
    fireEvent.change(textarea, { target: { value: 'LightRAG 与 GraphRAG 的成本差异？' } })
    fireEvent.keyDown(textarea, { key: 'Enter' })

    await waitFor(() => expect(createSessionMock).toHaveBeenCalledTimes(1))
    expect(createSessionMock).toHaveBeenCalledWith({ data: { title: expect.stringContaining('LightRAG') } })

    await waitFor(() => expect(streamMock).toHaveBeenCalledTimes(1))
    const calls = streamMock.mock.calls as unknown as [string, Record<string, unknown>][]
    const [url, body] = calls[0]!
    expect(url).toBe('/api/v1/qa/answers')
    expect(body!).toMatchObject({
      question: 'LightRAG 与 GraphRAG 的成本差异？',
      session_id: 9,
      preset_id: 11,
      model_key: 'openai/gpt-4o',
      libraries: [{ provider: 'milvus', db: 'default', collection: 'news_kb' }],
    })
    expect(body!.runtime_overrides).toBeUndefined()

    // 用户消息（靠右气泡）与生成中状态出现
    expect(await screen.findByText('LightRAG 与 GraphRAG 的成本差异？')).toBeInTheDocument()
    expect(screen.getByText('生成中')).toBeInTheDocument()
    expect(screen.getByTitle('停止生成（Esc）')).toBeInTheDocument()
  })

  it('Enter + Shift 换行不发送', () => {
    renderPage()
    const textarea = screen.getByPlaceholderText(/输入问题/)
    fireEvent.change(textarea, { target: { value: '第一行' } })
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: true })
    expect(streamMock).not.toHaveBeenCalled()
  })
})
