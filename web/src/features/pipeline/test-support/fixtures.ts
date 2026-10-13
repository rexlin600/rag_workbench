/** 管道域测试夹具：vi.mock 生成的 hooks 模块时使用。
 * 仅测试环境使用（不在页面 import 图内，不进产物）。 */
import { vi } from 'vitest'
import type { DocumentStatus, PipelineJobView, PipelineRecord } from '@/api/generated/model'

/** AxiosResponse 包装的 query 结果形态。 */
export const q = <T,>(payload: T) => ({
  data: { data: payload },
  isLoading: false,
  isPending: false,
  isError: false,
  error: null,
  refetch: vi.fn(),
})

export const idleMutation = () => ({
  mutate: vi.fn(),
  mutateAsync: vi.fn(async () => ({ data: {} })),
  isPending: false,
  isError: false,
  error: null,
})

export const makeDoc = (over: Partial<DocumentStatus> = {}): DocumentStatus => ({
  id: 12,
  file_name: 'GraphRAG技术白皮书.pdf',
  file_type: 'pdf',
  size_bytes: 24_600_000,
  page_count: 86,
  status: 'graphed',
  fail_stage: null,
  fail_reason: null,
  chunk_count: 438,
  vector_count: 438,
  entity_count: 512,
  collection: 'kb_prod',
  library: { provider: '', db: 'default', collection: 'kb_prod' },
  created_at: '2026-10-08T06:22:00Z',
  active_job_id: null,
  active_stage: null,
  progress: null,
  ...over,
})

export const makeJob = (over: Partial<PipelineJobView> = {}): PipelineJobView => ({
  id: 'job-0001-abcd',
  job_type: 'embed',
  label: 'GraphRAG技术白皮书.pdf',
  status: 'running',
  progress: { value: 41 },
  result: null,
  error: null,
  created_at: '2026-10-10T06:00:00Z',
  updated_at: '2026-10-10T06:10:00Z',
  ...over,
})

export const makeRecord = (over: Partial<PipelineRecord> = {}): PipelineRecord => ({
  id: 'rec-0001-abcd',
  stage: 'chunk',
  file_name: 'GraphRAG技术白皮书.pdf',
  status: 'done',
  content_count: 2,
  created_at: '2026-10-10T06:07:00Z',
  updated_at: '2026-10-10T06:09:00Z',
  ...over,
})

export const makeCollection = (name: string, over: Record<string, unknown> = {}) => ({
  name,
  description: `${name} 描述`,
  dimension: 1024,
  metric_type: 'COSINE',
  provider: 'milvus',
  db: 'default',
  created_at: '2026-10-01T00:00:00Z',
  ...over,
})
