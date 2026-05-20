<template>
  <div class="w-full h-full">
    <div v-if="loading" class="flex items-center justify-center h-full text-gray-400 text-sm">加载中...</div>
    <div v-else-if="error" class="flex items-center justify-center h-full text-red-400 text-sm">{{ error }}</div>
    <svg
      v-else
      :viewBox="`0 0 ${svgWidth} ${svgHeight}`"
      width="100%"
      height="100%"
      preserveAspectRatio="xMidYMid meet"
      class="block"
    >
      <defs>
        <marker id="arr" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
          <polygon points="0 0, 8 3, 0 6" fill="#9ca3af" />
        </marker>
        <marker id="arr-cond" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
          <polygon points="0 0, 8 3, 0 6" fill="#f59e0b" />
        </marker>
      </defs>

      <!-- Edges -->
      <template v-for="(edge, idx) in layout.edges" :key="'e' + idx">
        <line
          :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2"
          :stroke="edge.cond ? '#f59e0b' : '#9ca3af'"
          stroke-width="1.5"
          :stroke-dasharray="edge.cond ? '5 3' : 'none'"
          :marker-end="edge.cond ? 'url(#arr-cond)' : 'url(#arr)'"
        />
        <text
          v-if="edge.label"
          :x="edge.labelX" :y="edge.labelY"
          :text-anchor="edge.labelAnchor || 'middle'"
          :fill="edge.cond ? '#d97706' : '#6b7280'"
          font-size="11"
          font-weight="500"
        >{{ edge.label }}</text>
      </template>

      <!-- Nodes -->
      <g v-for="node in layout.nodes" :key="node.id">
        <!-- Background -->
        <rect
          :x="node.x" :y="node.y" :width="node.w" :height="node.h"
          rx="10" ry="10"
          :fill="node.bg" :stroke="node.border" stroke-width="1.5"
        />
        <!-- Icon circle -->
        <circle
          :cx="node.x + 20" :cy="node.y + node.h / 2"
          r="12" :fill="node.color" opacity="0.15"
        />
        <!-- Icon text -->
        <text
          :x="node.x + 20" :y="node.y + node.h / 2"
          text-anchor="middle" dominant-baseline="central"
          :fill="node.color" font-size="11" font-weight="700"
        >{{ node.iconText }}</text>
        <!-- Main label -->
        <text
          :x="node.x + 38"
          :y="node.labelY"
          text-anchor="start" dominant-baseline="central"
          :fill="node.textColor"
          font-size="12" font-weight="600"
        >{{ node.label }}</text>
        <!-- Description lines -->
        <text
          v-if="node.subLines.length > 0"
          text-anchor="start"
          fill="#6b7280"
          font-size="10"
        >
          <tspan
            v-for="(line, i) in node.subLines"
            :key="i"
            :x="node.x + 38"
            :y="node.subStartY + i * 14"
            dominant-baseline="central"
          >{{ line }}</tspan>
        </text>
      </g>
    </svg>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getRagGraph, type GraphEdge, type GraphNode } from '@/services/configuration/ragGraphApi'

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

// ── Constants ──

const NODE_W = 175
const NODE_H_PLAIN = 46       // __start__ / __end__ (no description)
const NODE_H_1LINE = 64       // 1 description line
const NODE_H_2LINE = 80       // 2 description lines
const GAP_X = 44
const PAD_X = 20
const PAD_Y = 24
const LINE_H = 14

// All main nodes share the same vertical center
const MAX_NODE_H = NODE_H_2LINE
const CENTER_Y = PAD_Y + MAX_NODE_H / 2

// Branch node sits below the main row
const BRANCH_GAP = 70
const BRANCH_TOP = PAD_Y + MAX_NODE_H + BRANCH_GAP

const MAIN_IDS = [
  '__start__', 'resolve_config', 'classify_intent',
  'build_memory', 'rewrite_query', 'retrieve', '__end__',
]

const STEP_LABELS: Record<string, string> = {
  resolve_config: '0',
  classify_intent: '½',
  build_memory: '1',
  rewrite_query: '2',
  retrieve: '3',
}

// ── Text wrapping ──

// Estimated display width: CJK = 9px, ASCII = 5.5px at the rendering font size
function displayW(s: string): number {
  return [...s].reduce((w, c) => w + (c.charCodeAt(0) > 127 ? 9 : 5.5), 0)
}

// Split text into at most 2 lines, each fitting within maxW px.
// Prefers natural split points (→, /, （ ) closest to the midpoint.
function wrapDesc(text: string, maxW = NODE_W - 38 - 8): string[] {
  if (!text) return []
  if (displayW(text) <= maxW) return [text]

  const total = displayW(text)
  const target = total / 2

  // Candidate split separators, checked in priority order
  const separators = ['→ ', ' → ', '/ ', ' /', '（', '(', '，', ' ']

  let bestPos = -1
  let bestDist = Infinity

  for (const sep of separators) {
    let from = 0
    while (true) {
      const idx = text.indexOf(sep, from)
      if (idx < 0) break
      const splitAt = idx + sep.length
      const leftW = displayW(text.substring(0, splitAt))
      // Reject splits that leave either side too short or too long
      if (leftW > 12 && leftW < total - 12) {
        const dist = Math.abs(leftW - target)
        if (dist < bestDist) {
          bestDist = dist
          bestPos = splitAt
        }
      }
      from = idx + 1
    }
  }

  if (bestPos < 0) {
    // Hard split at first char that would exceed maxW
    let w = 0
    let i = 0
    for (; i < text.length; i++) {
      const cw = text.charCodeAt(i) > 127 ? 9 : 5.5
      if (w + cw > maxW) break
      w += cw
    }
    return [text.substring(0, i), text.substring(i)]
  }

  const l1 = text.substring(0, bestPos).trimEnd()
  const l2 = text.substring(bestPos).trimStart()
  return [l1, l2]
}

// ── Types ──

interface LayoutNode {
  id: string; x: number; y: number; w: number; h: number
  label: string; subLines: string[]
  color: string; bg: string; border: string; textColor: string
  iconText: string
  labelY: number      // center Y for main label text
  subStartY: number   // center Y for first sub line
}

interface LayoutEdge {
  x1: number; y1: number; x2: number; y2: number
  label?: string; labelX: number; labelY: number; labelAnchor?: string
  cond?: boolean
}

// ── Layout computation ──

const layout = computed(() => {
  const nodeMap = new Map(nodes.value.map(n => [n.id, n]))

  const edgeLabelMap = new Map<string, { label: string; cond: boolean }>()
  edges.value.forEach(e => {
    if (e.label) {
      edgeLabelMap.set(`${e.from}→${e.to}`, { label: e.label, cond: e.condition === 'early_return' })
    }
  })

  const colX = (col: number) => PAD_X + col * (NODE_W + GAP_X)

  // ── Nodes ──
  const layoutNodes: LayoutNode[] = []

  MAIN_IDS.forEach((id, col) => {
    const meta = nodeMap.get(id)
    if (!meta) return

    const isSpecial = id === '__start__' || id === '__end__'
    const subLines = isSpecial ? [] : wrapDesc(meta.description)
    const nodeH = isSpecial
      ? NODE_H_PLAIN
      : subLines.length >= 2 ? NODE_H_2LINE : NODE_H_1LINE

    const x = colX(col)
    const y = CENTER_Y - nodeH / 2
    const nodeCenterY = y + nodeH / 2

    // Vertical positions: center label+desc block in the node
    // Content block = 14px (label) + gap + subLines*LINE_H
    const contentH = 14 + (subLines.length > 0 ? 6 + subLines.length * LINE_H : 0)
    const contentStartY = nodeCenterY - contentH / 2
    const labelY = contentStartY + 7          // center of label text (dominant-baseline central)
    const subStartY = contentStartY + 14 + 6 + LINE_H / 2  // center of first sub line

    layoutNodes.push({
      id, x, y, w: NODE_W, h: nodeH,
      label: meta.label, subLines,
      color: meta.color,
      bg: isSpecial ? '#f9fafb' : meta.color + '12',
      border: isSpecial ? '#e5e7eb' : meta.color + '50',
      textColor: isSpecial ? '#374151' : meta.color,
      iconText: STEP_LABELS[id] ?? (id === '__start__' ? '▶' : '✓'),
      labelY, subStartY,
    })
  })

  // Branch node (early return) below classify_intent
  const classifyCol = MAIN_IDS.indexOf('classify_intent')
  if (nodeMap.has('__end__')) {
    const x = colX(classifyCol)
    const y = BRANCH_TOP
    const subLines = ['闲聊 / 超范围']
    const nodeH = NODE_H_1LINE
    const nodeCenterY = y + nodeH / 2
    const contentH = 14 + 6 + LINE_H
    const contentStartY = nodeCenterY - contentH / 2
    layoutNodes.push({
      id: '__end__early__', x, y, w: NODE_W, h: nodeH,
      label: '提前返回', subLines,
      color: '#f59e0b', bg: '#fffbeb', border: '#fde68a', textColor: '#b45309',
      iconText: '⏎',
      labelY: contentStartY + 7,
      subStartY: contentStartY + 14 + 6 + LINE_H / 2,
    })
  }

  const findNode = (id: string) => layoutNodes.find(n => n.id === id)

  // ── Edges ──
  const layoutEdges: LayoutEdge[] = []

  // Main horizontal edges
  for (let i = 0; i < MAIN_IDS.length - 1; i++) {
    const fromId = MAIN_IDS[i]
    const toId = MAIN_IDS[i + 1]
    const from = findNode(fromId)
    const to = findNode(toId)
    if (!from || !to) continue

    const info = edgeLabelMap.get(`${fromId}→${toId}`)
    const x1 = from.x + from.w
    const x2 = to.x
    const midX = (x1 + x2) / 2

    layoutEdges.push({
      x1, y1: CENTER_Y, x2, y2: CENTER_Y,
      label: info?.label,
      labelX: midX, labelY: CENTER_Y - 8,
      labelAnchor: 'middle',
      cond: info?.cond,
    })
  }

  // Branch vertical edge
  const classifyNode = findNode('classify_intent')
  const branchNode = findNode('__end__early__')
  if (classifyNode && branchNode) {
    const cx = colX(classifyCol) + NODE_W / 2
    const y1 = classifyNode.y + classifyNode.h
    const y2 = branchNode.y
    const branchEdgeInfo = edges.value.find(e => e.from === 'classify_intent' && e.condition === 'early_return')
    layoutEdges.push({
      x1: cx, y1, x2: cx, y2,
      label: branchEdgeInfo?.label ?? '闲聊 / 超范围',
      labelX: cx + 8,
      labelY: (y1 + y2) / 2,
      labelAnchor: 'start',
      cond: true,
    })
  }

  const maxX = Math.max(...layoutNodes.map(n => n.x + n.w)) + PAD_X
  const maxY = Math.max(...layoutNodes.map(n => n.y + n.h)) + PAD_Y

  return { nodes: layoutNodes, edges: layoutEdges, width: maxX, height: maxY }
})

const svgWidth = computed(() => layout.value.width || 1100)
const svgHeight = computed(() => layout.value.height || 260)
</script>
