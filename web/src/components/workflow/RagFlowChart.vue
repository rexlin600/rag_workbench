<template>
  <div class="flex flex-col items-center gap-2">
    <div v-if="loading" class="text-gray-400 text-sm py-8">加载中...</div>
    <div v-else-if="error" class="text-red-400 text-sm py-8">{{ error }}</div>
    <svg
      v-else
      :viewBox="`0 0 ${svgWidth} ${svgHeight}`"
      :width="svgWidth"
      :height="svgHeight"
      class="w-full max-w-3xl"
    >
      <defs>
        <marker id="arrowhead" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
          <polygon points="0 0, 8 3, 0 6" :fill="'#9ca3af'" />
        </marker>
        <marker id="arrowhead-fade" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
          <polygon points="0 0, 8 3, 0 6" :fill="'#d1d5db'" />
        </marker>
      </defs>

      <!-- Edges -->
      <template v-for="(edge, idx) in layout.edges" :key="'e' + idx">
        <!-- Normal edge -->
        <line
          v-if="!edge.label"
          :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2"
          stroke="#9ca3af" stroke-width="1.5" marker-end="url(#arrowhead)"
        />
        <!-- Conditional edge -->
        <path
          v-else
          :d="edge.path"
          fill="none"
          :stroke="edge.fade ? '#d1d5db' : '#9ca3af'"
          stroke-width="1.5"
          :stroke-dasharray="edge.fade ? '4 3' : 'none'"
          :marker-end="edge.fade ? 'url(#arrowhead-fade)' : 'url(#arrowhead)'"
        />
        <!-- Edge label -->
        <text
          v-if="edge.label"
          :x="edge.labelX" :y="edge.labelY"
          :text-anchor="edge.labelAnchor || 'middle'"
          :fill="edge.fade ? '#9ca3af' : '#6b7280'"
          font-size="11"
          font-weight="500"
        >{{ edge.label }}</text>
      </template>

      <!-- Nodes -->
      <g v-for="node in layout.nodes" :key="node.id">
        <rect
          :x="node.x" :y="node.y"
          :width="node.w" :height="node.h"
          rx="10" ry="10"
          :fill="node.bg" :stroke="node.border" stroke-width="1.5"
        />
        <!-- Icon circle -->
        <circle
          v-if="node.iconCircle"
          :cx="node.x + 22" :cy="node.y + node.h / 2"
          r="13" :fill="node.color" opacity="0.15"
        />
        <text
          v-if="node.iconText"
          :x="node.x + 22" :y="node.y + node.h / 2 + 1"
          text-anchor="middle" dominant-baseline="central"
          :fill="node.color" font-size="13" font-weight="700"
        >{{ node.iconText }}</text>
        <!-- Label -->
        <text
          :x="node.x + (node.iconText ? 44 : node.w / 2)"
          :y="node.y + (node.sub ? node.h / 2 - 6 : node.h / 2 + 1)"
          :text-anchor="node.iconText ? 'start' : 'middle'"
          dominant-baseline="central"
          :fill="node.textColor"
          font-size="13"
          font-weight="600"
        >{{ node.label }}</text>
        <!-- Sub label -->
        <text
          v-if="node.sub"
          :x="node.x + (node.iconText ? 44 : node.w / 2)"
          :y="node.y + node.h / 2 + 10"
          :text-anchor="node.iconText ? 'start' : 'middle'"
          dominant-baseline="central"
          :fill="node.subColor || '#9ca3af'"
          font-size="10"
        >{{ node.sub }}</text>
      </g>
    </svg>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getRagGraph, type GraphNode, type GraphEdge } from '@/services/configuration/ragGraphApi'

const loading = ref(true)
const error = ref('')
const nodes = ref<GraphNode[]>([])
const edges = ref<GraphEdge[]>([])

onMounted(async () => {
  try {
    const res = await getRagGraph()
    if (res.success && res.data) {
      nodes.value = res.data.nodes
      edges.value = res.data.edges
    } else {
      error.value = '加载失败'
    }
  } catch (e: any) {
    error.value = e.message || '网络错误'
  } finally {
    loading.value = false
  }
})

// ── Layout computation ──

const NODE_W = 160
const NODE_H = 48
const GAP_Y = 56

interface LayoutNode {
  id: string
  x: number
  y: number
  w: number
  h: number
  label: string
  sub?: string
  subColor?: string
  color: string
  bg: string
  border: string
  textColor: string
  iconText?: string
  iconCircle?: boolean
}

interface LayoutEdge {
  x1: number
  y1: number
  x2: number
  y2: number
  path?: string
  label?: string
  labelX: number
  labelY: number
  labelAnchor?: string
  fade?: boolean
}

const layout = computed(() => {
  // Define the main flow layout (happy path)
  // Main flow: __start__ → resolve_config → classify_intent → build_memory → rewrite_query → retrieve → __end__
  // Branch: classify_intent → __end__ (early_return)

  const mainIds = ['__start__', 'resolve_config', 'classify_intent', 'build_memory', 'rewrite_query', 'retrieve', '__end__']
  const nodeMap = new Map(nodes.value.map(n => [n.id, n]))

  // Layout: vertical flow, 2 columns for branching
  // Column positions:
  //   Col 0 (x=60): __end__ (early return from classify_intent)
  //   Col 1 (x=240): main flow nodes

  const positions: Record<string, { row: number; col: number }> = {
    '__start__': { row: 0, col: 1 },
    'resolve_config': { row: 1, col: 1 },
    'classify_intent': { row: 2, col: 1 },
    'build_memory': { row: 3, col: 1 },
    'rewrite_query': { row: 4, col: 1 },
    'retrieve': { row: 5, col: 1 },
    '__end__': { row: 6, col: 1 },
    '__end__classify__': { row: 3, col: 0 },  // virtual position for the early return end
  }

  const colX = [80, 280]
  const startY = 10
  const rowGap = GAP_Y + NODE_H

  // Step number mapping
  const stepNumbers: Record<string, string> = {
    'resolve_config': '0',
    'classify_intent': '½',
    'build_memory': '1',
    'rewrite_query': '2',
    'retrieve': '3',
  }

  const layoutNodes: LayoutNode[] = []

  // Place main flow nodes
  for (const id of mainIds) {
    const meta = nodeMap.get(id)
    if (!meta) continue
    const pos = positions[id]
    const x = colX[pos.col] - NODE_W / 2
    const y = startY + pos.row * rowGap

    const isSpecial = id === '__start__' || id === '__end__'
    const bgColor = isSpecial ? '#f9fafb' : meta.color + '10'
    const borderColor = isSpecial ? '#e5e7eb' : meta.color + '40'
    const textColor = isSpecial ? '#374151' : meta.color

    let sub: string | undefined
    let subColor: string | undefined
    if (!isSpecial) {
      // Truncate description to fit
      const desc = meta.description
      sub = desc.length > 22 ? desc.substring(0, 20) + '…' : desc
      subColor = '#9ca3af'
    }

    layoutNodes.push({
      id,
      x, y,
      w: NODE_W,
      h: sub ? NODE_H + 14 : NODE_H,
      label: meta.label,
      sub,
      subColor,
      color: meta.color,
      bg: bgColor,
      border: borderColor,
      textColor,
      iconText: stepNumbers[id] || (id === '__start__' ? '▶' : '✓'),
      iconCircle: true,
    })
  }

  // Place the branch END node (classify_intent early return)
  const branchEndPos = positions['__end__classify__']
  const branchEndMeta = nodeMap.get('__end__')
  if (branchEndMeta) {
    const x = colX[branchEndPos.col] - NODE_W / 2
    const y = startY + branchEndPos.row * rowGap
    layoutNodes.push({
      id: '__end__classify__',
      x, y,
      w: NODE_W,
      h: NODE_H,
      label: '提前返回',
      sub: '闲聊 / 超范围',
      subColor: '#f59e0b',
      color: '#f59e0b',
      bg: '#fffbeb',
      border: '#fde68a',
      textColor: '#b45309',
      iconText: '⏎',
      iconCircle: true,
    })
  }

  // Build edges
  const layoutEdges: LayoutEdge[] = []

  // Helper to find a layout node by id (handling virtual __end__)
  const findNode = (id: string) => {
    if (id === '__end__') return layoutNodes.find(n => n.id === '__end__')
    return layoutNodes.find(n => n.id === id)
  }

  // Main flow edges (straight vertical)
  const mainEdgeIds: [string, string][] = [
    ['__start__', 'resolve_config'],
    ['resolve_config', 'classify_intent'],
    ['classify_intent', 'build_memory'],
    ['build_memory', 'rewrite_query'],
    ['rewrite_query', 'retrieve'],
    ['retrieve', '__end__'],
  ]

  for (const [fromId, toId] of mainEdgeIds) {
    const from = findNode(fromId)
    const to = findNode(toId)
    if (!from || !to) continue
    layoutEdges.push({
      x1: from.x + from.w / 2,
      y1: from.y + from.h,
      x2: to.x + to.w / 2,
      y2: to.y,
      labelX: 0,
      labelY: 0,
    })
  }

  // Branch edge: classify_intent → early_return (left side)
  const classifyNode = findNode('classify_intent')
  const branchEndNode = layoutNodes.find(n => n.id === '__end__classify__')
  if (classifyNode && branchEndNode) {
    const x1 = classifyNode.x
    const y1 = classifyNode.y + classifyNode.h / 2
    const x2 = branchEndNode.x + branchEndNode.w
    const y2 = branchEndNode.y + branchEndNode.h / 2
    layoutEdges.push({
      x1, y1, x2, y2,
      path: `M ${x1} ${y1} C ${x1 - 30} ${y1}, ${x2 + 30} ${y2}, ${x2} ${y2}`,
      label: '闲聊 / 超范围',
      labelX: (x1 + x2) / 2 - 10,
      labelY: (y1 + y2) / 2 - 8,
      labelAnchor: 'end',
      fade: false,
    })
  }

  // Edge label for main path: classify_intent → build_memory
  const mainClassifyEdge = layoutEdges.find(e => {
    const from = findNode('classify_intent')
    const to = findNode('build_memory')
    return from && to && e.x1 === from.x + from.w / 2 && e.y1 === from.y + from.h
  })
  if (mainClassifyEdge) {
    mainClassifyEdge.label = '知识库问答'
    mainClassifyEdge.labelX = mainClassifyEdge.x1 + 55
    mainClassifyEdge.labelY = (mainClassifyEdge.y1 + mainClassifyEdge.y2) / 2
    mainClassifyEdge.labelAnchor = 'start'
  }

  // Edge label for retrieve → __end__
  const retrieveNode = findNode('retrieve')
  const endNode = findNode('__end__')
  const retrieveEdge = layoutEdges.find(e => {
    if (!retrieveNode || !endNode) return false
    return e.x1 === retrieveNode.x + retrieveNode.w / 2 && e.y1 === retrieveNode.y + retrieveNode.h
  })
  if (retrieveEdge) {
    retrieveEdge.label = '生成回答 / 无结果'
    retrieveEdge.labelX = retrieveEdge.x1 + 55
    retrieveEdge.labelY = (retrieveEdge.y1 + retrieveEdge.y2) / 2
    retrieveEdge.labelAnchor = 'start'
  }

  const maxX = Math.max(...layoutNodes.map(n => n.x + n.w)) + 30
  const maxY = Math.max(...layoutNodes.map(n => n.y + n.h)) + 20

  return { nodes: layoutNodes, edges: layoutEdges, width: maxX, height: maxY }
})

const svgWidth = computed(() => layout.value.width || 440)
const svgHeight = computed(() => layout.value.height || 500)
</script>
