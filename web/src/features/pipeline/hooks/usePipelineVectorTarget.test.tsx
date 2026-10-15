import { renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { usePipelineVectorTarget } from '@/features/pipeline/hooks/usePipelineVectorTarget'

const { useListVectorStoresMock } = vi.hoisted(() => ({ useListVectorStoresMock: vi.fn() }))

vi.mock('@/api/generated/model-management/model-management', () => ({
  useListVectorStores: useListVectorStoresMock,
}))

const store = (over: Record<string, unknown> = {}) => ({
  provider: 'milvus',
  vector_db_name: 'Milvus',
  enable: true,
  is_local: true,
  ...over,
})

const mockStores = (items: Record<string, unknown>[]) =>
  useListVectorStoresMock.mockReturnValue({
    data: { data: { items, total: items.length, page: 1, size: 20 } },
  })

describe('usePipelineVectorTarget', () => {
  it('优先取首个启用的本地实例（远程云实例排后，凭据缺失不拖空首屏）', () => {
    mockStores([
      store({ provider: 'Alibaba', vector_db_name: 'DashVector', is_local: false }),
      store(),
      store({ provider: 'PostgreSQL', vector_db_name: 'PostgreSQL' }),
    ])
    expect(renderHook(() => usePipelineVectorTarget()).result.current).toEqual({
      provider: 'milvus',
      db: 'Milvus',
      resolved: true,
    })
  })

  it('无本地实例 → 取首个启用实例（远程可用也可）', () => {
    mockStores([
      store({ provider: 'Alibaba', vector_db_name: 'DashVector', is_local: false }),
      store({ enable: false }),
    ])
    expect(renderHook(() => usePipelineVectorTarget()).result.current).toEqual({
      provider: 'Alibaba',
      db: 'DashVector',
      resolved: true,
    })
  })

  it('全部禁用 → 仍取首个实例（原行为保留）', () => {
    mockStores([store({ enable: false, vector_db_name: 'Milvus 备库' })])
    expect(renderHook(() => usePipelineVectorTarget()).result.current).toEqual({
      provider: 'milvus',
      db: 'Milvus 备库',
      resolved: true,
    })
  })

  it('列表为空 → 兜底常量 milvus/Milvus（对齐种子默认实例）', () => {
    mockStores([])
    expect(renderHook(() => usePipelineVectorTarget()).result.current).toEqual({
      provider: 'milvus',
      db: 'Milvus',
      resolved: false,
    })
  })
})
