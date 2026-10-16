import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component as KnowledgeBaseWorkbenchPage } from './KnowledgeBaseWorkbenchPage'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const actual = await vi.importActual<Record<string, unknown>>('@/api/generated/pipeline/pipeline')
  return {
    ...actual,
    useGetKnowledgeBase: vi.fn(() => ({
      data: {
        data: {
          id: 1,
          name: '产品技术文档库',
          status: 'ready',
          storage_name: '本地文件存储',
          vector_store_name: 'Milvus · 生产',
          embedding_model: 'text-embedding-v4 · 1024 维',
        },
      },
      isLoading: false,
    })),
    useGetKnowledgeBaseConfig: vi.fn(() => ({
      data: {
        data: {
          active_index_revision_id: 3,
          config_revision: 7,
          model_bindings: [
            { role: 'embedding', model_key: 'text-embedding-v4 · 1024 维' },
            { role: 'rerank', model_key: 'bge-reranker-v2' },
            { role: 'summary', model_key: 'qwen-plus' },
          ],
        },
      },
      isLoading: false,
    })),
    useListKnowledgeBaseDocuments: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseAttempts: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseGraphBuilds: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseIndexRevisions: vi.fn(() => ({
      data: {
        data: [],
      },
      isLoading: false,
    })),
    useListKnowledgeBaseConfigOptions: vi.fn(() => ({
      data: {
        data: {},
      },
      isLoading: false,
    })),
    useUploadKnowledgeBaseDocument: vi.fn(() => ({
      mutateAsync: vi.fn(),
      isPending: false,
    })),
    useCancelKnowledgeBaseAttempt: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useRetryKnowledgeBaseAttempt: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useStartKnowledgeBaseGraphBuild: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    usePauseKnowledgeBaseGraphBuild: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useCancelKnowledgeBaseGraphBuild: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
    useUpdateKnowledgeBaseConfig: vi.fn(() => ({
      mutate: vi.fn(),
      isPending: false,
    })),
  }
})

describe('KnowledgeBaseWorkbenchPage', () => {
  it('渲染五标签页签与运行概览', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/pipeline/kb/1']}>
          <Routes>
            <Route path="/pipeline/kb/:id" element={<KnowledgeBaseWorkbenchPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    // 顶部面包屑与标题
    await waitFor(() => {
      expect(screen.getByText('知识加工')).toBeInTheDocument()
      expect(screen.getByText('资源健康：正常')).toBeInTheDocument()
      expect(screen.getByText('← 返回知识库列表')).toBeInTheDocument()
    })

    // 五个 Tab
    expect(screen.getByRole('tab', { name: '概览' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '文档' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '文档加工' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '图谱构建' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '索引与迁移' })).toBeInTheDocument()

    // 默认概览 Tab 渲染
    expect(screen.getByText('运行概览')).toBeInTheDocument()
    expect(screen.getByText('所有必需资源可用')).toBeInTheDocument()
    expect(screen.getByText('当前配置')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '管理知识库配置' })).toBeInTheDocument()
  })
})
