/** vi.mock 工厂：生成 pipeline / model-management / graph 三个生成客户端模块的 mock。
 * 测试内用法：vi.mock('<模块>', async () => (await import('<本文件>')).pipelineApiMock())
 * 阶段 3（产物登记退役）：旧链 hooks（documents/jobs/records/uploads）已随
 * /pipeline/{documents,jobs,records,files} 端点下线，不再出现在本 mock。 */
import { vi } from 'vitest'
import { idleMutation, makeCollection, q } from '@/features/pipeline/test-support/fixtures'

export interface PipelineApiMockOverrides {
  knowledgeBases?: unknown
  collections?: unknown
  collection?: unknown
}

export function pipelineApiMock(over: PipelineApiMockOverrides = {}) {
  const collections = over.collections ?? { items: [], total: 0, page: 1, size: 12 }
  const rawKnowledgeBases = over.knowledgeBases ?? []
  const knowledgeBases = Array.isArray(rawKnowledgeBases)
    ? { items: rawKnowledgeBases, total: rawKnowledgeBases.length, page: 1, size: 12 }
    : rawKnowledgeBases
  /* 稳定引用：KBSettingsDialog 的 effect 依赖 existing.data?.data / options.data?.data，
   * 若每次渲染返回新对象会引发无限 setCfg 重渲染（测试进程堆 OOM）。 */
  const kbConfigResult = q({})
  const kbOptionsResult = q({})
  const kbSummaryResult = q({ document_count: 0, active_index_revision_id: null })

  return {
    /* queries（AxiosResponse 包裹：{ data: { data: payload } }） */
    useListVectorCollections: vi.fn(() => q(collections)),
    useListKnowledgeBases: vi.fn(() => q(knowledgeBases)),
    useGetKnowledgeBaseConfig: vi.fn(() => kbConfigResult),
    useGetKnowledgeBase: vi.fn(() => kbSummaryResult),
    useListKnowledgeBaseConfigOptions: vi.fn(() => kbOptionsResult),
    useCreateKnowledgeBaseDirect: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
    useUpdateKnowledgeBaseConfig: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
    useCreateKnowledgeBase: vi.fn(() => idleMutation()),
    useGetVectorCollection: vi.fn(() => q(over.collection ?? makeCollection('kb_prod'))),
    /* mutations */
    useCreateVectorCollection: vi.fn(() => idleMutation()),
    useDeleteVectorCollection: vi.fn(() => idleMutation()),
    useDeleteKnowledgeBase: vi.fn(() => idleMutation()),
    usePreviewChunkStrategy: vi.fn(() => idleMutation()),
    /* query key helpers（invalidate 用） */
    getListKnowledgeBasesQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/knowledge-bases', ...rest]),
    getListVectorCollectionsQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/vector/stores/collections', ...rest]),
    listVectorCollectionVectors: vi.fn(),
  }
}

export function modelMgmtApiMock() {
  return {
    /* 厂商选项（厂商管理表；目录自动同步已下线） */
    useListProviderOptions: vi.fn(() => q({ items: [], total: 0, page: 1, size: 100 })),
    useListVectorStores: vi.fn(() =>
      q({
        items: [{ provider: 'milvus', vector_db_name: 'default', provider_display_name: 'Milvus', vector_db_display_name: 'Milvus 主库', enable: true, is_local: true }],
        total: 1,
        page: 1,
        size: 20,
      }),
    ),
  }
}

export function graphApiMock() {
  return {
    useListGraphEntities: vi.fn(() =>
      q({
        items: [
          { id: 'e1', name: 'GraphRAG', type: '技术', aliases: [], description: '检索增强生成范式', sources: [] },
          { id: 'e2', name: '社区摘要', type: '概念', aliases: [], description: '', sources: [] },
        ],
        total: 2,
        page: 1,
        size: 6,
      }),
    ),
  }
}
