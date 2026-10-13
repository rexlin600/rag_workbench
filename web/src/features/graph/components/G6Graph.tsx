import { useEffect, useRef, useState } from 'react'
import { Graph } from '@antv/g6'
import type { GraphData, NodeData, EdgeData } from '@antv/g6'
import { graphTokens, hexToRgba, mixHex, sizeForDegree } from '@/features/graph/graphStyle'

/** G6 5 画布封装：props { nodes, edges, onNodeClick, onExpand }（附加选中/弱化/聚焦等视图态）。 */

export interface G6NodeDatum {
  id: string
  label: string
  type: string
  color: string
  shape: 'circle' | 'rect'
  degree: number
}

export interface G6EdgeDatum {
  id: string
  source: string
  target: string
  label?: string
}

export interface G6GraphApi {
  /** 定位并聚焦节点（居中）。 */
  focus: (id: string) => void
  /** 视口适配。 */
  fitView: () => void
  /** 重跑力导布局（丢弃旧坐标）。 */
  reLayout: () => void
  /** 导出 PNG dataURL（画布当前渲染）。 */
  exportPNG: () => Promise<string | null>
}

interface G6GraphProps {
  nodes: G6NodeDatum[]
  edges: G6EdgeDatum[]
  onNodeClick?: (id: string) => void
  onExpand?: (id: string) => void
  selectedId?: string | null
  dimmedNodeIds?: string[]
  dimmedEdgeIds?: string[]
  highlightEdgeIds?: string[]
  matchedNodeIds?: string[]
  focusId?: string | null
  onApiReady?: (api: G6GraphApi) => void
}

const noop = () => {}

function toG6Data(
  nodes: G6NodeDatum[],
  edges: G6EdgeDatum[],
  positions?: Map<string, { x: number; y: number }>,
): { data: GraphData; tokens: ReturnType<typeof graphTokens> } {
  const t = graphTokens()
  const data: GraphData = {
    nodes: nodes.map((n): NodeData => {
      const pos = positions?.get(n.id)
      return {
        id: n.id,
        type: n.shape === 'rect' ? 'rect' : 'circle',
        data: { ...n },
        style: {
          ...(pos ? { x: pos.x, y: pos.y } : {}),
          size: sizeForDegree(n.degree),
          fill: t.card,
          stroke: n.color,
          lineWidth: 1.5,
          radius: n.shape === 'rect' ? 5 : 0,
          cursor: 'pointer',
          labelText: n.label,
          labelPlacement: 'bottom',
          labelOffsetY: 4,
          labelFontSize: 10,
          labelFill: t.foreground,
        },
      }
    }),
    edges: edges.map((e): EdgeData => ({
      id: e.id,
      source: e.source,
      target: e.target,
      data: { label: e.label },
      style: { stroke: hexToRgba(t.mutedFg, 0.4), lineWidth: 1 },
    })),
  }
  return { data, tokens: t }
}

export function G6Graph(props: G6GraphProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const graphRef = useRef<Graph | null>(null)
  const renderedRef = useRef(false)
  const pendingDataRef = useRef(false)
  const lockIdRef = useRef<string | null>(null)
  const positionsRef = useRef<Map<string, { x: number; y: number }>>(new Map())
  const [themeKey, setThemeKey] = useState(0)

  // 最新 props / 回调存 ref，事件与状态应用不闭包过期
  const propsRef = useRef(props)
  propsRef.current = props
  const cbsRef = useRef({
    onNodeClick: props.onNodeClick,
    onExpand: props.onExpand,
    onApiReady: props.onApiReady,
  })
  cbsRef.current = {
    onNodeClick: props.onNodeClick,
    onExpand: props.onExpand,
    onApiReady: props.onApiReady,
  }

  const applyStates = () => {
    const graph = graphRef.current
    if (!graph || !renderedRef.current || graph.destroyed) return
    const p = propsRef.current
    const dimNodes = new Set(p.dimmedNodeIds ?? [])
    const matched = new Set(p.matchedNodeIds ?? [])
    const state: Record<string, string[]> = {}
    for (const n of p.nodes) {
      const s: string[] = []
      if (n.id === p.selectedId) s.push('selected')
      if (dimNodes.has(n.id)) s.push('dim')
      if (matched.has(n.id)) s.push('hit')
      if (n.id === lockIdRef.current) s.push('lock')
      state[n.id] = s
    }
    const dimEdges = new Set(p.dimmedEdgeIds ?? [])
    const hiEdges = new Set(p.highlightEdgeIds ?? [])
    for (const e of p.edges) {
      state[e.id] = hiEdges.has(e.id) ? ['highlight'] : dimEdges.has(e.id) ? ['dim'] : []
    }
    try {
      void graph.setElementState(state)
    } catch {
      /* 元素尚未渲染完成时忽略 */
    }
  }

  // 主题切换（html.dark class 变化）→ 重建画布以重解析语义色
  useEffect(() => {
    const mo = new MutationObserver((muts) => {
      if (muts.some((m) => m.attributeName === 'class')) setThemeKey((k) => k + 1)
    })
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => mo.disconnect()
  }, [])

  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const { data, tokens: t } = toG6Data(propsRef.current.nodes, propsRef.current.edges, positionsRef.current)
    const graph = new Graph({
      container: el,
      width: el.clientWidth || 800,
      height: el.clientHeight || 600,
      autoFit: 'view',
      padding: 40,
      animation: false,
      data,
      node: {
        state: {
          selected: { stroke: t.primary, lineWidth: 2.5, fill: mixHex(t.primary, t.card, 0.1) },
          dim: { stroke: t.border, labelFill: t.mutedFg },
          hit: { lineWidth: 3, labelFontWeight: 700 },
          lock: { stroke: t.warn, lineWidth: 3.5 },
        },
      },
      edge: {
        state: {
          highlight: { stroke: t.primary, lineWidth: 2 },
          dim: { stroke: hexToRgba(t.mutedFg, 0.12) },
        },
      },
      layout: {
        type: 'force',
        linkDistance: 110,
        nodeStrength: -60,
        collide: 26,
        preventOverlap: true,
      },
      behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element'],
    })
    graphRef.current = graph
    renderedRef.current = false

    graph.on('node:click', (e: unknown) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const id = (e as any)?.target?.id
      if (typeof id === 'string') cbsRef.current.onNodeClick?.(id)
    })
    graph.on('node:dblclick', (e: unknown) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const id = (e as any)?.target?.id
      if (typeof id === 'string') cbsRef.current.onExpand?.(id)
    })

    void graph
      .render()
      .then(() => {
        if (graphRef.current !== graph || graph.destroyed) return
        renderedRef.current = true
        applyStates()
        if (pendingDataRef.current) {
          pendingDataRef.current = false
          void graph.setData(toG6Data(propsRef.current.nodes, propsRef.current.edges, positionsRef.current).data)
          void graph.render().catch(noop)
        }
      })
      .catch(noop)

    const api: G6GraphApi = {
      focus: (id: string) => {
        void graphRef.current?.focusElement(id, true).catch(noop)
      },
      fitView: () => {
        void graphRef.current?.fitView().catch(noop)
      },
      reLayout: () => {
        const g = graphRef.current
        if (!g || g.destroyed) return
        positionsRef.current = new Map()
        void g.setData(toG6Data(propsRef.current.nodes, propsRef.current.edges).data)
        void g.render().catch(noop)
      },
      exportPNG: async () => {
        const g = graphRef.current
        if (!g || g.destroyed) return null
        try {
          return await g.toDataURL()
        } catch {
          return null
        }
      },
    }
    cbsRef.current.onApiReady?.(api)

    const ro = new ResizeObserver(() => {
      const g = graphRef.current
      if (!g || g.destroyed || !el) return
      g.setSize(el.clientWidth || 800, el.clientHeight || 600)
      void g.fitView().catch(noop)
    })
    ro.observe(el)

    return () => {
      ro.disconnect()
      // 记住当前坐标，供重建（主题切换）时沿用
      try {
        const next = new Map<string, { x: number; y: number }>()
        for (const nd of graph.getNodeData()) {
          const style = (nd as { style?: { x?: unknown; y?: unknown } }).style
          if (typeof style?.x === 'number' && typeof style?.y === 'number') {
            next.set(String(nd.id), { x: style.x, y: style.y })
          }
        }
        if (next.size) positionsRef.current = next
      } catch {
        /* 忽略 */
      }
      renderedRef.current = false
      if (!graph.destroyed) graph.destroy()
      if (graphRef.current === graph) graphRef.current = null
    }
  }, [themeKey])

  // 数据更新：增量合并后整图 setData（力导以旧坐标为初值，尽量稳定）
  useEffect(() => {
    const graph = graphRef.current
    if (!graph || graph.destroyed) return
    if (!renderedRef.current) {
      pendingDataRef.current = true
      return
    }
    void graph.setData(toG6Data(props.nodes, props.edges, positionsRef.current).data)
    void graph.render().catch(noop)
  }, [props.nodes, props.edges])

  // 视图态：选中 / 类型·度数弱化 / 搜索命中
  useEffect(() => {
    applyStates()
  }, [
    props.nodes,
    props.edges,
    props.selectedId,
    props.dimmedNodeIds,
    props.dimmedEdgeIds,
    props.highlightEdgeIds,
    props.matchedNodeIds,
  ])

  // 定位：Enter 搜索 → 聚焦 + lock 闪烁 2.6s
  useEffect(() => {
    const graph = graphRef.current
    const id = props.focusId
    if (!graph || graph.destroyed || !id) return
    if (!props.nodes.some((n) => n.id === id)) return
    void graph.focusElement(id, true).catch(noop)
    lockIdRef.current = id
    applyStates()
    const timer = setTimeout(() => {
      lockIdRef.current = null
      applyStates()
    }, 2600)
    return () => clearTimeout(timer)
  }, [props.focusId, props.nodes])

  return (
    <div
      ref={containerRef}
      className="h-full w-full"
      role="img"
      aria-label="知识图谱画布：以选中实体为中心的关系图"
    />
  )
}
