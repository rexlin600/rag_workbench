/** vi.mock 工厂：生成 pipeline / model-management / graph 三个生成客户端模块的 mock。
 * 测试内用法：vi.mock('<模块>', async () => (await import('<本文件>')).pipelineApiMock()) */
import { vi } from 'vitest'
import { idleMutation, makeRecord, q } from '@/features/pipeline/test-support/fixtures'

export interface PipelineApiMockOverrides {
  knowledgeBases?: unknown
  documents?: unknown
  jobs?: unknown
  collections?: unknown
  collection?: unknown
  records?: unknown
  recordContent?: unknown
}

export function pipelineApiMock(over: PipelineApiMockOverrides = {}) {
  const documents = over.documents ?? { items: [], total: 0, page: 1, size: 16 }
  const jobs = over.jobs ?? { items: [], total: 0, page: 1, size: 8 }
  const collections = over.collections ?? { items: [], total: 0, page: 1, size: 12 }
  const rawKnowledgeBases = over.knowledgeBases ?? []
  const knowledgeBases = Array.isArray(rawKnowledgeBases)
    ? { items: rawKnowledgeBases, total: rawKnowledgeBases.length, page: 1, size: 12 }
    : rawKnowledgeBases
  const records = over.records ?? { items: [makeRecord()], total: 1, page: 1, size: 3 }
  const recordContent =
    over.recordContent ?? { items: [{ ts: '14:02:11', level: 'info', tag: '解析', message: '解析启动' }], total: 1 }
  /* 稳定引用：KBSettingsDialog 的 effect 依赖 existing.data?.data / options.data?.data，
   * 若每次渲染返回新对象会引发无限 setCfg 重渲染（测试进程堆 OOM）。 */
  const kbConfigResult = q({})
  const kbOptionsResult = q({})

  return {
    /* queries（AxiosResponse 包裹：{ data: { data: payload } }） */
    useListPipelineDocuments: vi.fn(() => q(documents)),
    useListPipelineJobs: vi.fn(() => q(jobs)),
    useListVectorCollections: vi.fn(() => q(collections)),
    useListKnowledgeBases: vi.fn(() => q(knowledgeBases)),
    useGetKnowledgeBaseConfig: vi.fn(() => kbConfigResult),
    useListKnowledgeBaseConfigOptions: vi.fn(() => kbOptionsResult),
    useCreateKnowledgeBaseDirect: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
    useUpdateKnowledgeBaseConfig: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
    useCreateKnowledgeBase: vi.fn(() => idleMutation()),
    useGetVectorCollection: vi.fn(() => q(over.collection ?? { name: 'kb_prod', dimension: 1024, metric_type: 'COSINE', provider: 'milvus', db: 'default' })),
    useListPipelineRecords: vi.fn((_stage: unknown, _params?: unknown) => q(records)),
    useGetPipelineRecordContent: vi.fn(() => q(recordContent)),
    useListLoaders: vi.fn(() => q({ items: [{ loader_code: 'mineru', display_name: 'MinerU', class_path: 'x' }], total: 1, page: 1, size: 100 })),
    useListLoaderFileTypes: vi.fn(() => q(['pdf', 'docx', 'md'])),
    useListChunkStrategies: vi.fn(() => q({ items: [{ strategy_code: 'recursive', display_name: '递归字符', class_path: 'x' }], total: 1, page: 1, size: 100 })),
    /* R2-D 数据层 SWR（useStableQuery 直连 fetcher + queryKey） */
    listLoaders: vi.fn(async () => ({ data: { data: { items: [{ loader_code: 'mineru', display_name: 'MinerU', class_path: 'x' }], total: 1, page: 1, size: 100 } } })),
    getListLoadersQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/loaders', ...rest]),
    listChunkStrategies: vi.fn(async () => ({ data: { data: { items: [{ strategy_code: 'recursive', display_name: '递归字符', class_path: 'x' }], total: 1, page: 1, size: 100 } } })),
    getListChunkStrategiesQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/chunk-strategies', ...rest]),
    /* mutations */
    useCreatePipelineJob: vi.fn(() => idleMutation()),
    useCancelPipelineJob: vi.fn(() => idleMutation()),
    useUploadPipelineFile: vi.fn(() => idleMutation()),
    useCreateVectorCollection: vi.fn(() => idleMutation()),
    useDeleteVectorCollection: vi.fn(() => idleMutation()),
    useDeletePipelineRecord: vi.fn(() => idleMutation()),
    usePreviewChunkStrategy: vi.fn(() => idleMutation()),
    /* query key helpers（invalidate 用） */
    getListPipelineDocumentsQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/pipeline/documents', ...rest]),
    getListPipelineJobsQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/pipeline/jobs', ...rest]),
    getListKnowledgeBasesQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/knowledge-bases', ...rest]),
    getListVectorCollectionsQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/vector/stores/collections', ...rest]),
    getListPipelineRecordsQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/pipeline/records', ...rest]),
    listVectorCollectionVectors: vi.fn(),
  }
}

export function modelMgmtApiMock() {
  return {
    /* R2-D 数据层 SWR（useStableQuery 直连 fetcher + queryKey） */
    listModels: vi.fn(async () => ({ data: { data: { items: [], total: 0, page: 1, size: 100 } } })),
    getListModelsQueryKey: vi.fn((...rest: unknown[]) => ['/api/v1/models', ...rest]),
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
