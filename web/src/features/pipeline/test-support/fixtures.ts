/** 管道域测试夹具：vi.mock 生成的 hooks 模块时使用。
 * 仅测试环境使用（不在页面 import 图内，不进产物）。
 * 阶段 3（产物登记退役）：DocumentStatus / PipelineJobView / PipelineRecord
 * 旧链视图随 /pipeline/{documents,jobs,records} 端点下线，对应工厂已删。 */
import { vi } from 'vitest'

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
