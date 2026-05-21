<template>
  <div class="relative h-full w-full overflow-hidden bg-slate-50/70">
    <div
      v-if="!loading && !error"
      class="absolute right-4 top-4 z-10 flex items-center gap-2 rounded-xl border border-slate-200 bg-white/95 p-2 shadow-sm backdrop-blur"
    >
      <div class="mr-1 flex items-center gap-1 rounded-lg bg-slate-100 p-1">
        <button
          class="mode-btn"
          :class="{ active: viewMode === 'detail' }"
          type="button"
          @click="switchMode('detail')"
        >
          说明版
        </button>
        <button
          class="mode-btn"
          :class="{ active: viewMode === 'overview' }"
          type="button"
          @click="switchMode('overview')"
        >
          总览版
        </button>
      </div>
      <button class="zoom-btn" type="button" @click="zoomOut">-</button>
      <div class="min-w-16 text-center text-xs font-medium text-slate-600">{{ zoomPercent }}</div>
      <button class="zoom-btn" type="button" @click="zoomIn">+</button>
      <button class="zoom-btn wide" type="button" @click="fitToViewport">居中适配</button>
      <button class="zoom-btn wide" type="button" @click="resetZoom">原始比例</button>
    </div>

    <div v-if="loading" class="flex h-full items-center justify-center text-sm text-gray-400">
      加载中...
    </div>
    <div v-else-if="error" class="flex h-full items-center justify-center text-sm text-red-400">
      {{ error }}
    </div>
    <div
      v-else
      ref="viewportRef"
      class="drag-viewport h-full w-full overflow-hidden"
      @wheel="handleWheel"
      @pointerdown="startDrag"
      @pointermove="onDrag"
      @pointerup="endDrag"
      @pointerleave="endDrag"
      @pointercancel="endDrag"
    >
      <div class="relative h-full w-full overflow-hidden">
        <div
          ref="chartRef"
          class="mermaid-chart absolute rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          :style="chartStyle"
        ></div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

import { getRagGraphMermaid } from '@/services/configuration/ragGraphApi'

const VIEWPORT_PADDING = 48
const ZOOM_STEP = 0.1
const MIN_USER_SCALE = 0.4
const MAX_USER_SCALE = 2.5

type ViewMode = 'detail' | 'overview'

const loading = ref(true)
const error = ref('')
const chartRef = ref<HTMLElement | null>(null)
const viewportRef = ref<HTMLElement | null>(null)
const fitScale = ref(1)
const userScale = ref(1)
const baseWidth = ref(0)
const baseHeight = ref(0)
const viewportWidth = ref(0)
const viewportHeight = ref(0)
const isDragging = ref(false)
const panX = ref(0)
const panY = ref(0)
const rawMermaid = ref('')
const viewMode = ref<ViewMode>('overview')

let resizeObserver: ResizeObserver | null = null
let dragPointerId: number | null = null
let dragStartX = 0
let dragStartY = 0
let dragStartPanX = 0
let dragStartPanY = 0

const effectiveScale = computed(() => fitScale.value * userScale.value)
const zoomPercent = computed(() => `${Math.round(effectiveScale.value * 100)}%`)
const centerOffsetX = computed(() => {
  if (baseWidth.value <= 0 || viewportWidth.value <= 0) return 0
  return (viewportWidth.value - baseWidth.value * effectiveScale.value) / 2
})
const centerOffsetY = computed(() => {
  if (baseHeight.value <= 0 || viewportHeight.value <= 0) return 0
  return (viewportHeight.value - baseHeight.value * effectiveScale.value) / 2
})

const chartStyle = computed(() => ({
  width: baseWidth.value > 0 ? `${baseWidth.value}px` : 'auto',
  height: baseHeight.value > 0 ? `${baseHeight.value}px` : 'auto',
  left: '0',
  top: '0',
  transform: `translate(${centerOffsetX.value + panX.value}px, ${centerOffsetY.value + panY.value}px) scale(${effectiveScale.value})`,
  transformOrigin: 'top left',
}))

function clamp(value: number, min: number, max: number) {
  return Math.min(Math.max(value, min), max)
}

function updateBaseDimensions() {
  const chart = chartRef.value
  if (!chart) return

  const svg = chart.querySelector('svg')
  if (!svg) return

  const viewBox = svg.getAttribute('viewBox')?.split(/\s+/).map(Number)
  if (viewBox && viewBox.length === 4 && Number.isFinite(viewBox[2]) && Number.isFinite(viewBox[3])) {
    baseWidth.value = viewBox[2] + 32
    baseHeight.value = viewBox[3] + 32
    return
  }

  const bbox = svg.getBoundingClientRect()
  baseWidth.value = bbox.width + 32
  baseHeight.value = bbox.height + 32
}

function updateViewportDimensions() {
  const viewport = viewportRef.value
  if (!viewport) return
  viewportWidth.value = viewport.clientWidth
  viewportHeight.value = viewport.clientHeight
}

function fitToViewport() {
  const viewport = viewportRef.value
  if (!viewport || baseWidth.value <= 0 || baseHeight.value <= 0) return

  updateViewportDimensions()
  const toolbarAllowance = 72
  const availableWidth = Math.max(viewportWidth.value - VIEWPORT_PADDING, 320)
  const availableHeight = Math.max(viewportHeight.value - VIEWPORT_PADDING - toolbarAllowance, 180)
  fitScale.value = Math.min(availableWidth / baseWidth.value, availableHeight / baseHeight.value)
  userScale.value = 1
  panX.value = 0
  panY.value = 0
}

function resetZoom() {
  fitScale.value = 1
  userScale.value = 1
  panX.value = 0
  panY.value = 0
}

function zoomIn() {
  userScale.value = clamp(userScale.value + ZOOM_STEP, MIN_USER_SCALE, MAX_USER_SCALE)
}

function zoomOut() {
  userScale.value = clamp(userScale.value - ZOOM_STEP, MIN_USER_SCALE, MAX_USER_SCALE)
}

function handleWheel(event: WheelEvent) {
  if (!event.ctrlKey && !event.metaKey) return
  event.preventDefault()
  if (event.deltaY < 0) {
    zoomIn()
  } else {
    zoomOut()
  }
}

function startDrag(event: PointerEvent) {
  if (!viewportRef.value) return
  if (event.button !== 0) return

  event.preventDefault()
  isDragging.value = true
  dragPointerId = event.pointerId
  dragStartX = event.clientX
  dragStartY = event.clientY
  dragStartPanX = panX.value
  dragStartPanY = panY.value
  viewportRef.value.setPointerCapture(event.pointerId)
}

function onDrag(event: PointerEvent) {
  if (!isDragging.value || dragPointerId !== event.pointerId) return

  event.preventDefault()
  panX.value = dragStartPanX + (event.clientX - dragStartX)
  panY.value = dragStartPanY + (event.clientY - dragStartY)
}

function endDrag(event: PointerEvent) {
  if (!viewportRef.value) return
  if (dragPointerId !== null && dragPointerId !== event.pointerId) return

  if (dragPointerId !== null) {
    try {
      viewportRef.value.releasePointerCapture(dragPointerId)
    } catch {
      // Ignore release failures when capture is already lost.
    }
  }
  isDragging.value = false
  dragPointerId = null
}

function buildRenderableMermaid(source: string, mode: ViewMode) {
  if (mode === 'detail') return source

  return source
    .replace('graph TD;', 'graph LR;')
    .replace(
      /\(\["<p>([^<]+)<br\/><span style='font-size:\d+px;color:#64748b'>.*?<\/span><\/p>"\]\)/g,
      '(["$1"])',
    )
    .replace(
      /\{"<p>([^<]+)<br\/><span style='font-size:\d+px;color:#64748b'>.*?<\/span><\/p>"\}/g,
      '{"$1"}',
    )
    .replace(
      /\["<p>([^<]+)<br\/><span style='font-size:\d+px;color:#64748b'>.*?<\/span><\/p>"\]/g,
      '["$1"]',
    )
}

async function drawMermaid() {
  if (!chartRef.value || !rawMermaid.value) return

  const { default: mermaid } = await import('mermaid')
  const renderableMermaid = buildRenderableMermaid(rawMermaid.value, viewMode.value)
  const { svg } = await mermaid.render(`rag-flow-${viewMode.value}-${Date.now()}`, renderableMermaid)
  chartRef.value.innerHTML = svg

  await nextTick()
  updateBaseDimensions()
  fitToViewport()
}

async function switchMode(mode: ViewMode) {
  if (viewMode.value === mode) return
  viewMode.value = mode
  userScale.value = 1
  fitScale.value = 1
  await drawMermaid()
}

async function renderChart() {
  try {
    loading.value = true
    error.value = ''

    const { default: mermaid } = await import('mermaid')

    mermaid.initialize({
      startOnLoad: false,
      securityLevel: 'antiscript',
      theme: 'base',
      flowchart: {
        useMaxWidth: false,
        htmlLabels: true,
        curve: 'linear',
        nodeSpacing: 44,
        rankSpacing: 70,
        padding: 12,
      },
      themeVariables: {
        fontFamily: 'ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif',
        fontSize: '16px',
        primaryColor: '#eef2ff',
        primaryTextColor: '#312e81',
        primaryBorderColor: '#a5b4fc',
        lineColor: '#94a3b8',
        secondaryColor: '#f8fafc',
        tertiaryColor: '#ecfeff',
      },
    })

    const res = await getRagGraphMermaid()
    if (!res.success || !res.data?.mermaid) {
      error.value = '加载失败'
      return
    }
    rawMermaid.value = res.data.mermaid

    loading.value = false
    await nextTick()

    if (!chartRef.value) {
      error.value = '渲染容器不存在'
      return
    }

    await drawMermaid()
    if (viewportRef.value) {
      resizeObserver?.disconnect()
      resizeObserver?.observe(viewportRef.value)
    }
  } catch (e: any) {
    error.value = e?.message || '流程图渲染失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  resizeObserver = new ResizeObserver(() => {
    updateViewportDimensions()
    fitToViewport()
  })
  void renderChart()
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
})
</script>

<style scoped>
.zoom-btn {
  min-width: 28px;
  height: 28px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  color: #334155;
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
}

.zoom-btn.wide {
  min-width: 52px;
  padding: 0 10px;
}

.zoom-btn:hover {
  background: #f8fafc;
}

.mode-btn {
  min-width: 44px;
  height: 28px;
  border-radius: 8px;
  padding: 0 10px;
  color: #475569;
  font-size: 12px;
  font-weight: 600;
}

.mode-btn.active {
  background: #ffffff;
  color: #1e293b;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}

.drag-viewport {
  cursor: grab;
  touch-action: none;
}

.drag-viewport:active {
  cursor: grabbing;
}

:deep(.drag-viewport *) {
  user-select: none;
}

:deep(.mermaid-chart svg) {
  display: block;
  width: auto;
  height: auto;
  max-width: none;
  overflow: visible;
}

:deep(.mermaid-chart svg foreignObject) {
  overflow: visible;
}
</style>
