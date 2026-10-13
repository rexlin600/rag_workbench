<template>
  <g class="rag-edge">
    <BaseEdge
      :id="id"
      :path="path"
      :style="edgePathStyle"
      :interaction-width="interactionWidth ?? 20"
    />
    <path
      class="rag-edge-arrow"
      :d="arrowPath"
      fill="none"
      :stroke="arrowColor"
      stroke-width="1.6"
      stroke-linejoin="round"
      stroke-linecap="round"
    />
  </g>
  <EdgeLabelRenderer>
    <div
      v-if="labelText"
      class="rag-edge-label nodrag nopan"
      :class="{ 'rag-edge-label--muted': muted }"
      :style="labelStyle"
      :title="`分支条件：${labelText}`"
    >
      {{ labelText }}
    </div>
  </EdgeLabelRenderer>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  BaseEdge,
  EdgeLabelRenderer,
  Position,
  getSmoothStepPath,
  getStraightPath,
  type EdgeProps,
} from '@vue-flow/core'

defineOptions({ inheritAttrs: false })

type EdgeRoute = 'h' | 'v' | 'ortho' | 'hook' | 'ell' | 'step'

type RagEdgeData = {
  nudgeX?: number
  nudgeY?: number
  condition?: string
  route?: EdgeRoute
  dashed?: boolean
}

type RagEdgeProps = EdgeProps & {
  style?: Record<string, string | number> | string
  data?: RagEdgeData
}

const ALIGN_EPS = 8
const ARROW_LEN = 9
const ARROW_HALF = 5.5
const TIP_GAP = 2
const MIN_LINE = 10
// Leave a visible corridor after each node before a line turns. This keeps
// branch edges from appearing to touch or pass through neighbouring blocks.
const TURN_CLEARANCE = 26

const props = defineProps<RagEdgeProps>()

function inferRoute(dx: number, dy: number): EdgeRoute {
  if (
    props.data?.route === 'h'
    || props.data?.route === 'v'
    || props.data?.route === 'ortho'
    || props.data?.route === 'hook'
    || props.data?.route === 'ell'
    || props.data?.route === 'step'
  ) {
    return props.data.route
  }
  if (Math.abs(dy) <= ALIGN_EPS) return 'h'
  if (Math.abs(dx) <= ALIGN_EPS) return 'v'
  return 'ortho'
}

function unitToward(dx: number, dy: number): [number, number] {
  const len = Math.hypot(dx, dy)
  if (len < 0.001) return [0, 0]
  return [dx / len, dy / len]
}

function incomingDir(route: EdgeRoute, dx: number, dy: number): [number, number] {
  if (route === 'h') return [Math.sign(dx) || 1, 0]
  if (route === 'v') return [0, Math.sign(dy) || 1]
  switch (props.targetPosition) {
    case Position.Top:
      return [0, 1]
    case Position.Bottom:
      return [0, -1]
    case Position.Left:
      return [1, 0]
    case Position.Right:
      return [-1, 0]
    default:
      return unitToward(dx, dy)
  }
}

function outgoingDir(route: EdgeRoute, dx: number, dy: number): [number, number] {
  if (route === 'h') return [Math.sign(dx) || 1, 0]
  if (route === 'v') return [0, Math.sign(dy) || 1]
  switch (props.sourcePosition) {
    case Position.Top:
      return [0, -1]
    case Position.Bottom:
      return [0, 1]
    case Position.Left:
      return [-1, 0]
    case Position.Right:
      return [1, 0]
    default:
      return unitToward(dx, dy)
  }
}

function endCuts(span: number): { startCut: number; endCut: number; arrowLen: number } {
  const maxReserve = Math.max(0, (span - MIN_LINE) / 2)
  const endCut = Math.min(ARROW_LEN + TIP_GAP, maxReserve)
  const startCut = Math.min(TIP_GAP, maxReserve)
  return {
    startCut,
    endCut,
    arrowLen: Math.max(6, Math.min(ARROW_LEN, Math.max(0, endCut - TIP_GAP))),
  }
}

function hollowTriangle(
  tipX: number,
  tipY: number,
  ux: number,
  uy: number,
  len: number,
): string {
  const half = ARROW_HALF * (len / ARROW_LEN)
  const baseX = tipX - ux * len
  const baseY = tipY - uy * len
  const px = -uy * half
  const py = ux * half
  return `M ${baseX + px} ${baseY + py} L ${tipX} ${tipY} L ${baseX - px} ${baseY - py} Z`
}

function pack(result: [string, number, number, number, number] | [string, number, number]) {
  return { path: result[0], labelX: result[1], labelY: result[2] }
}

const geometry = computed(() => {
  const dx = props.targetX - props.sourceX
  const dy = props.targetY - props.sourceY
  const route = inferRoute(dx, dy)
  const [inX, inY] = incomingDir(route, dx, dy)
  const [outX, outY] = outgoingDir(route, dx, dy)

  if (route === 'hook') {
    const arrowLen = ARROW_LEN
    const sourceY = props.sourceY + TIP_GAP
    const tipX = props.targetX
    const tipY = props.targetY - TIP_GAP
    const midY = tipY - TURN_CLEARANCE
    const lineTargetY = tipY - arrowLen
    const path = `M ${props.sourceX} ${sourceY} L ${props.sourceX} ${midY} L ${tipX} ${midY} L ${tipX} ${lineTargetY}`
    return {
      path,
      labelX: (props.sourceX + tipX) / 2,
      labelY: midY,
      arrowPath: hollowTriangle(tipX, tipY, 0, 1, arrowLen),
    }
  }

  if (route === 'ell') {
    const arrowLen = ARROW_LEN
    const sourceX = props.sourceX
    const sourceY = props.sourceY + TIP_GAP
    const tipY = props.targetY
    const fromRight = sourceX > props.targetX
    if (fromRight) {
      // 右侧召回 → 汇入 merge 右柄
      const tipX = props.targetX + TIP_GAP
      const lineTargetX = tipX + arrowLen
      const path = `M ${sourceX} ${sourceY} L ${sourceX} ${tipY} L ${lineTargetX} ${tipY}`
      return {
        path,
        labelX: (sourceX + tipX) / 2,
        labelY: tipY,
        arrowPath: hollowTriangle(tipX, tipY, -1, 0, arrowLen),
      }
    }
    // 左侧召回 → 汇入 merge 左柄
    const tipX = props.targetX - TIP_GAP
    const lineTargetX = tipX - arrowLen
    const path = `M ${sourceX} ${sourceY} L ${sourceX} ${tipY} L ${lineTargetX} ${tipY}`
    return {
      path,
      labelX: (sourceX + tipX) / 2,
      labelY: tipY,
      arrowPath: hollowTriangle(tipX, tipY, 1, 0, arrowLen),
    }
  }

  if (route === 'step') {
    const arrowLen = ARROW_LEN
    const sourceX = props.sourceX
    const sourceY = props.sourceY + TIP_GAP
    const tipX = props.targetX
    const tipY = props.targetY - TIP_GAP
    // 按水平跨度错开折点，避免多条 step（稀疏/图）叠在同一水平线上交叉
    const rank = Math.max(0, Math.round(Math.abs(dx) / 280))
    const turnY = sourceY + TURN_CLEARANCE + rank * 18
    const lineTargetY = tipY - arrowLen
    const path = `M ${sourceX} ${sourceY} L ${sourceX} ${turnY} L ${tipX} ${turnY} L ${tipX} ${lineTargetY}`
    return {
      path,
      labelX: (sourceX + tipX) / 2,
      labelY: turnY,
      arrowPath: hollowTriangle(tipX, tipY, 0, 1, arrowLen),
    }
  }

  if (route === 'h') {
    const y = props.sourceY
    const span = Math.abs(dx)
    const { startCut, endCut, arrowLen } = endCuts(span)
    const sourceX = props.sourceX + outX * startCut
    const tipX = props.targetX - inX * Math.min(TIP_GAP, endCut)
    const lineTargetX = tipX - inX * arrowLen
    return {
      ...pack(getStraightPath({
        sourceX,
        sourceY: y,
        targetX: lineTargetX,
        targetY: y,
      })),
      arrowPath: hollowTriangle(tipX, y, inX, 0, arrowLen),
    }
  }

  if (route === 'v') {
    const x = props.sourceX
    const span = Math.abs(dy)
    const { startCut, endCut, arrowLen } = endCuts(span)
    const sourceY = props.sourceY + outY * startCut
    const tipY = props.targetY - inY * Math.min(TIP_GAP, endCut)
    const lineTargetY = tipY - inY * arrowLen
    return {
      ...pack(getStraightPath({
        sourceX: x,
        sourceY,
        targetX: x,
        targetY: lineTargetY,
      })),
      arrowPath: hollowTriangle(x, tipY, 0, inY, arrowLen),
    }
  }

  const span = Math.hypot(dx, dy)
  const { startCut, endCut, arrowLen } = endCuts(span)
  const sourceX = props.sourceX + outX * startCut
  const sourceY = props.sourceY + outY * startCut
  const tipX = props.targetX - inX * Math.min(TIP_GAP, endCut)
  const tipY = props.targetY - inY * Math.min(TIP_GAP, endCut)
  const lineTargetX = tipX - inX * arrowLen
  const lineTargetY = tipY - inY * arrowLen
  return {
    ...pack(getSmoothStepPath({
      sourceX,
      sourceY,
      targetX: lineTargetX,
      targetY: lineTargetY,
      sourcePosition: props.sourcePosition ?? Position.Bottom,
      targetPosition: props.targetPosition ?? Position.Top,
      borderRadius: 8,
      offset: TURN_CLEARANCE,
    })),
    arrowPath: hollowTriangle(tipX, tipY, inX, inY, arrowLen),
  }
})

const path = computed(() => geometry.value.path)
const arrowPath = computed(() => geometry.value.arrowPath)

const styleBag = computed(() => (
  typeof props.style === 'object' && props.style ? props.style : {}
))

const isDashed = computed(() => {
  if (props.data?.dashed) return true
  return Boolean(styleBag.value.strokeDasharray)
})

const arrowColor = computed(() => String(styleBag.value.stroke || '#4f46e5'))

const edgePathStyle = computed(() => {
  const next: Record<string, string | number> = { ...styleBag.value }
  if (isDashed.value) {
    next.strokeDasharray = next.strokeDasharray || '8 6'
  }
  return next
})

const labelText = computed(() => (typeof props.label === 'string' ? props.label : ''))

const muted = computed(() => {
  const stroke = String(styleBag.value.stroke || '')
  return stroke === '#94a3b8' || stroke === '#cbd5e1'
})

const labelStyle = computed(() => {
  const { labelX, labelY } = geometry.value
  const x = labelX + (props.data?.nudgeX ?? 0)
  const y = labelY + (props.data?.nudgeY ?? 0)
  return {
    transform: `translate(-50%, -50%) translate(${x}px, ${y}px)`,
  }
})
</script>

<style>
/* 非 scoped：EdgeLabelRenderer 会传送到画布层。纯文字，不当成块。 */
.rag-edge-label {
  position: absolute;
  left: 0;
  top: 0;
  z-index: 8;
  pointer-events: none;
  max-width: 160px;
  padding: 0;
  border: none;
  background: transparent;
  color: #4338ca;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.02em;
  line-height: 1.25;
  text-align: center;
  white-space: nowrap;
  text-shadow:
    0 0 4px #fff,
    0 0 4px #fff,
    1px 0 0 #fff,
    -1px 0 0 #fff,
    0 1px 0 #fff,
    0 -1px 0 #fff,
    1px 1px 0 #fff,
    -1px -1px 0 #fff;
  -webkit-font-smoothing: antialiased;
}

.rag-edge-label--muted {
  color: #64748b;
}

.rag-edge-arrow {
  pointer-events: none;
}
</style>
