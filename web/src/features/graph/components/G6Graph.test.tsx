import { render } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'

/* ---- G6 画布引擎 mock：记录构造参数与事件回调 ---- */
const graphInstances: { [k: string]: unknown }[] = []
vi.mock('@antv/g6', () => {
  const Graph = vi.fn().mockImplementation(() => {
    const inst = {
      on: vi.fn(),
      render: vi.fn().mockResolvedValue(undefined),
      setData: vi.fn(),
      destroy: vi.fn(),
      setElementState: vi.fn().mockResolvedValue(undefined),
      focusElement: vi.fn().mockResolvedValue(undefined),
      fitView: vi.fn().mockResolvedValue(undefined),
      setSize: vi.fn(),
      toDataURL: vi.fn().mockResolvedValue('data:image/png;base64,xxx'),
      getNodeData: vi.fn(() => []),
      destroyed: false,
    }
    graphInstances.push(inst)
    return inst
  })
  return { Graph }
})

import { G6Graph } from './G6Graph'

describe('G6Graph', () => {
  beforeEach(() => {
    graphInstances.length = 0
    vi.clearAllMocks()
    // jsdom 无 ResizeObserver
    globalThis.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('用 nodes/edges 构造画布并注册节点点击/双击事件', async () => {
    const onNodeClick = vi.fn()
    const onExpand = vi.fn()
    const nodes = [
      { id: 'n1', label: 'GraphRAG', type: '技术', color: '#2f7de1', shape: 'circle' as const, degree: 9 },
      { id: 'n2', label: 'Milvus', type: '产品', color: '#c76542', shape: 'rect' as const, degree: 2 },
    ]
    const edges = [{ id: 'e1', source: 'n1', target: 'n2', label: '存储于' }]

    render(<G6Graph nodes={nodes} edges={edges} onNodeClick={onNodeClick} onExpand={onExpand} />)
    await Promise.resolve()

    const { Graph } = await import('@antv/g6')
    expect(Graph).toHaveBeenCalledTimes(1)
    const options = vi.mocked(Graph).mock.calls[0][0] as { data: { nodes: unknown[]; edges: unknown[] } }
    expect(options.data.nodes).toHaveLength(2)
    expect(options.data.edges).toHaveLength(1)
    // 方形节点映射为 rect 类型
    const nodeModels = options.data.nodes as { id: string; type: string; style: Record<string, unknown> }[]
    expect(nodeModels.find((n) => n.id === 'n2')?.type).toBe('rect')
    expect(nodeModels.find((n) => n.id === 'n1')?.type).toBe('circle')

    const inst = graphInstances[0] as { on: ReturnType<typeof vi.fn>; render: ReturnType<typeof vi.fn> }
    expect(inst.render).toHaveBeenCalled()
    const clickHandler = inst.on.mock.calls.find((c) => c[0] === 'node:click')?.[1] as (e: unknown) => void
    clickHandler({ target: { id: 'n1' } })
    expect(onNodeClick).toHaveBeenCalledWith('n1')
    const dblHandler = inst.on.mock.calls.find((c) => c[0] === 'node:dblclick')?.[1] as (e: unknown) => void
    dblHandler({ target: { id: 'n2' } })
    expect(onExpand).toHaveBeenCalledWith('n2')
  })
})
