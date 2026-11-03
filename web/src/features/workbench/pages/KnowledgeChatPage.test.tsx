import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

// 用例内按需 mockImplementationOnce：成功空实现 / 注入 onError 等回调
const streamMock = vi.fn()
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

const historyMessage = {
  id: 101,
  role: 'user',
  content: '深链会话里的历史提问',
  citations: [],
  created_at: todayIso,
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
  useGetSession: vi.fn((id: number) => ({
    data: id === 1 ? { data: { messages: [historyMessage] } } : undefined,
    isLoading: false,
  })),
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
          { provider: 'openai', model_name: 'gpt-4o', model_display_name: 'gpt-4o', is_enabled: true, supports_reasoning: true },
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
import { useListLlmConfigs } from '@/api/generated/model-management/model-management'
import { useListPresets } from '@/api/generated/qa/qa'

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

/** 知识库范围在发送时自动解析（useQueries 拉集合）；发送前先 flush 异步查询，避免命中空范围守卫。 */
async function flushKbScope() {
  await act(async () => {
    await new Promise((r) => setTimeout(r, 20))
  })
}

describe('KnowledgeChatPage', () => {
  beforeEach(() => {
    streamMock.mockClear()
    createSessionMock.mockReset()
    // 单测对默认预设的覆写不跨用例泄漏
    vi.mocked(useListPresets).mockReturnValue({ data: presetsFixture } as never)
  })

  it('渲染会话列表与空态引导；预设与知识库选择不在此页暴露', () => {
    renderPage()

    // 左栏：分组与会话
    expect(screen.getByText('今天')).toBeInTheDocument()
    expect(screen.getByText('昨天')).toBeInTheDocument()
    expect(screen.getByText('GraphRAG 论文对比')).toBeInTheDocument()
    expect(screen.getByText('bge-m3 维度消融实验')).toBeInTheDocument()
    expect(screen.getByText('新会话')).toBeInTheDocument()

    // 中栏空态
    expect(screen.getByText('有什么可以帮你？')).toBeInTheDocument()
    expect(screen.getByPlaceholderText(/询问 GraphRAG/)).toBeInTheDocument()

    // 引用内容仅在点击回答引用角标后以弹窗展示
    expect(screen.queryByText('暂无引用')).not.toBeInTheDocument()

    // Nebula 减法：无预设下拉、无预设只读文案、无知识库选择控件、无检索范围提示文案
    expect(screen.queryByLabelText('问答预设')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('知识库')).not.toBeInTheDocument()
    expect(screen.queryByText('预设 深度研究')).not.toBeInTheDocument()
    expect(screen.queryByText('检索范围由系统预设自动决定，无需配置')).not.toBeInTheDocument()

    // 模型下拉默认选中第一个可用模型（gpt-4o 支持思考 → 出现「思考」开关 chip）
    expect(screen.getAllByText('gpt-4o').length).toBeGreaterThan(0)
    expect(screen.getByText('思考')).toBeInTheDocument()
  })

  it('空态建议 chip 回填输入框', () => {
    renderPage()
    fireEvent.click(screen.getByText('对比两个模型的索引成本'))
    expect(screen.getByPlaceholderText(/询问 GraphRAG/)).toHaveValue('对比两个模型的索引成本')
  })

  it('发送：无会话时先 createSession 再走 SSE 流式（Enter 发送）；知识库自动携带全部可选库', async () => {
    createSessionMock.mockResolvedValue({
      data: { id: 9, title: '测试', pinned: false, created_at: todayIso, updated_at: todayIso, message_count: 0 },
    })
    renderPage()

    // 知识库范围界面零选择：flush 查询后直接发送（契约 R2：libraries 自动携带全部可选库）
    const textarea = screen.getByPlaceholderText(/询问 GraphRAG/)
    fireEvent.change(textarea, { target: { value: '混合检索与图检索的成本差异？' } })
    await flushKbScope()
    fireEvent.keyDown(textarea, { key: 'Enter' })

    await waitFor(() => expect(createSessionMock).toHaveBeenCalledTimes(1))
    expect(createSessionMock).toHaveBeenCalledWith({ data: { title: expect.stringContaining('混合检索') } })

    await waitFor(() => expect(streamMock).toHaveBeenCalledTimes(1))
    const calls = streamMock.mock.calls as unknown as [string, Record<string, unknown>][]
    const [url, body] = calls[0]!
    expect(url).toBe('/api/v1/qa/answers')
    expect(body!).toMatchObject({
      question: '混合检索与图检索的成本差异？',
      session_id: 9,
      preset_id: 11,
      model_key: 'openai/gpt-4o',
      libraries: [{ provider: 'milvus', db: 'default', collection: 'news_kb' }],
    })
    expect(body!.runtime_overrides).toBeUndefined()
    // 用户消息（靠右气泡）与生成中状态出现
    expect(await screen.findByText('混合检索与图检索的成本差异？')).toBeInTheDocument()
    expect(screen.getByText('生成中')).toBeInTheDocument()
    expect(screen.getByTitle('停止生成（Esc）')).toBeInTheDocument()
  })

  it('Enter + Shift 换行不发送', () => {
    renderPage()
    const textarea = screen.getByPlaceholderText(/询问 GraphRAG/)
    fireEvent.change(textarea, { target: { value: '第一行' } })
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: true })
    expect(streamMock).not.toHaveBeenCalled()
  })

  it('深链会话点击新会话：清空选中回到新会话空态', () => {
    renderPage('/workbench/chat/s/1')
    expect(screen.getByText('深链会话里的历史提问')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '新会话' }))

    expect(screen.queryByText('深链会话里的历史提问')).not.toBeInTheDocument()
    expect(screen.getByText('有什么可以帮你？')).toBeInTheDocument()
  })

  it('生成失败后不卡死页面：点新会话清掉残留失败态，且可再次发送', async () => {
    createSessionMock.mockResolvedValue({
      data: { id: 9, title: '测试', pinned: false, created_at: todayIso, updated_at: todayIso, message_count: 0 },
    })
    // 第一次发送：服务端返回错误（如未配模型 / 连接中断）
    streamMock.mockImplementationOnce(async (_url: string, _body: unknown, handlers: { onError: (d: { code: string; message: string }) => void }) => {
      handlers.onError({ code: 'llm_error', message: '模型调用失败' })
    })
    renderPage()

    const textarea = screen.getByPlaceholderText(/询问 GraphRAG/)
    fireEvent.change(textarea, { target: { value: '触发一次失败' } })
    await flushKbScope()
    fireEvent.keyDown(textarea, { key: 'Enter' })

    expect(await screen.findByText(/模型调用失败/)).toBeInTheDocument()

    // 点新会话：残留失败直播态被清掉，回到空态（此前被「回答生成中」永久拦截）
    fireEvent.click(screen.getByRole('button', { name: '新会话' }))
    expect(screen.queryByText(/模型调用失败/)).not.toBeInTheDocument()
    expect(screen.getByText('有什么可以帮你？')).toBeInTheDocument()

    // 再次发送不再被 liveRef 卡住
    streamMock.mockImplementationOnce(async () => {})
    fireEvent.change(screen.getByPlaceholderText(/询问 GraphRAG/), { target: { value: '第二次提问' } })
    fireEvent.keyDown(screen.getByPlaceholderText(/询问 GraphRAG/), { key: 'Enter' })
    await waitFor(() => expect(streamMock).toHaveBeenCalledTimes(2))
  })

  it('模型不支持思考：不出现思考强度入口，请求不带 reasoning_effort', async () => {
    // 唯一模型未声明 supports_reasoning（缺省 = 不支持，与后端 D4 同标准）
    vi.mocked(useListLlmConfigs).mockReturnValue({
      data: {
        data: {
          items: [
            { provider: 'deepseek', model_name: 'deepseek-v3', model_display_name: 'deepseek-v3', is_enabled: true },
          ],
        },
      },
    } as never)

    createSessionMock.mockResolvedValue({
      data: { id: 9, title: '测试', pinned: false, created_at: todayIso, updated_at: todayIso, message_count: 0 },
    })
    renderPage()

    // 思考开关 chip 不出现
    await flushKbScope()
    expect(screen.queryByText('思考')).not.toBeInTheDocument()

    // 发送后请求体不带 runtime_overrides（模型选择仍正常下发）
    const textarea = screen.getByPlaceholderText(/询问 GraphRAG/)
    fireEvent.change(textarea, { target: { value: '普通模型也能答' } })
    await flushKbScope()
    fireEvent.keyDown(textarea, { key: 'Enter' })

    await waitFor(() => expect(streamMock).toHaveBeenCalledTimes(1))
    const [, body] = streamMock.mock.calls[0] as unknown as [string, Record<string, unknown>]
    expect(body!.model_key).toBe('deepseek/deepseek-v3')
    expect(body!.runtime_overrides).toBeUndefined()
  })

  it('无启用中的默认预设：请求不带 preset_id', async () => {
    vi.mocked(useListPresets).mockReturnValue({
      data: { data: [{ id: 11, name: '已停用预设', ...presetBase, is_current: true, enabled: false }] },
    } as never)

    createSessionMock.mockResolvedValue({
      data: { id: 9, title: '测试', pinned: false, created_at: todayIso, updated_at: todayIso, message_count: 0 },
    })
    renderPage()

    const textarea = screen.getByPlaceholderText(/询问 GraphRAG/)
    fireEvent.change(textarea, { target: { value: '预设字段缺失时如何请求？' } })
    await flushKbScope()
    fireEvent.keyDown(textarea, { key: 'Enter' })

    await waitFor(() => expect(streamMock).toHaveBeenCalledTimes(1))
    const [, body] = streamMock.mock.calls[0] as unknown as [string, Record<string, unknown>]
    expect(body!.preset_id).toBeUndefined()
  })
})
