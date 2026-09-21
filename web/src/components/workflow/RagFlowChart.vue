<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-slate-50/70">
    <div
      v-if="!loading && !error"
      class="flex shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white px-3 py-1.5"
    >
      <p class="min-w-0 truncate text-xs text-slate-500">
        召回主链自上而下；稠密∥稀疏∥图三路骨架始终展示（未启用灰显）。实线=必经主链，虚线=可选旁路（意图分流 / 稀疏 / 图）。后处理异步，不在请求图内。
      </p>
      <div class="flex shrink-0 items-center gap-2">
        <button class="zoom-btn" type="button" @click="handleZoomOut">-</button>
        <div class="min-w-14 text-center text-xs font-medium text-slate-600">{{ zoomPercent }}</div>
        <button class="zoom-btn" type="button" @click="handleZoomIn">+</button>
        <button class="zoom-btn wide" type="button" @click="handleFitView">居中适配</button>
        <button class="zoom-btn wide" type="button" @click="handleReset">原始比例</button>
      </div>
    </div>

    <div v-if="loading" class="flex flex-1 items-center justify-center text-sm text-gray-400">
      加载中...
    </div>
    <div v-else-if="error" class="flex flex-1 items-center justify-center text-sm text-red-400">
      {{ error }}
    </div>

    <VueFlow
      v-else
      :nodes="allNodes"
      :edges="typedEdges"
      :default-edge-options="defaultEdgeOptions"
      :fit-view-on-init="true"
      :fit-view-options="fitViewOptions"
      :min-zoom="0.3"
      :max-zoom="2.5"
      :nodes-draggable="false"
      :nodes-connectable="false"
      :elements-selectable="true"
      :elevate-edges-on-select="false"
      class="min-h-0 flex-1"
    >
      <template #node-ragNode="nodeProps">
        <RagFlowNode :data="nodeProps.data" />
      </template>
      <template #edge-ragEdge="edgeProps">
        <RagFlowEdge v-bind="(edgeProps as any)" />
      </template>
      <template #node-groupBg="nodeProps">
        <div
          class="rag-group"
          :style="{
            '--group-fill': nodeProps.data.fill,
            borderColor: nodeProps.data.stroke,
            color: nodeProps.data.color,
          }"
        >
          <div class="rag-group__label">{{ nodeProps.data.label }}</div>
        </div>
      </template>
      <Background :gap="20" :size="1" pattern-color="#e2e8f0" />
    </VueFlow>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { VueFlow, useVueFlow, type Edge } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'

import RagFlowNode from './RagFlowNode.vue'
import RagFlowEdge from './RagFlowEdge.vue'
import { getRagGraphFlow, type FlowData, type FlowNode } from '@/services/configuration/ragGraphApi'
import { getQAConfigDefaults } from '@/services/qa-config/chatConfigApi'

const props = defineProps<{ configId?: number | null }>()

const resolvedConfigId = ref<number | null>(props.configId ?? null)

const loading = ref(true)
const error = ref('')
const flowData = ref<FlowData>({ nodes: [], edges: [], groups: [] })

// 本地图结构类型与 vue-flow 的 Edge 泛型不完全一致（历史遗留的宽松定义），此处显式收窄
const typedEdges = computed(() => flowData.value.edges as unknown as Edge[])

const { fitView, zoomIn, zoomOut, setViewport, viewport } = useVueFlow()

const zoomPercent = computed(() => `${Math.round((viewport.value.zoom || 1) * 100)}%`)

const fitViewOptions = {
  padding: 0.1,
  minZoom: 0.35,
  maxZoom: 1,
}

const defaultEdgeOptions = {
  type: 'ragEdge',
  labelShowBg: false,
}

const allNodes = computed(() => {
  const groupNodes = flowData.value.groups.map(g => ({
    id: g.id,
    type: 'groupBg',
    position: g.position,
    data: {
      label: g.label,
      fill: g.style.fill,
      stroke: g.style.stroke,
      color: g.style.color,
    },
    style: {
      width: `${g.size.width}px`,
      height: `${g.size.height}px`,
      background: 'transparent',
      border: 'none',
    },
    zIndex: 0,
    selectable: false,
    draggable: false,
  }))
  const bizNodes: FlowNode[] = flowData.value.nodes
  return [...groupNodes, ...bizNodes]
})

function handleZoomIn() {
  zoomIn({ duration: 200 })
}
function handleZoomOut() {
  zoomOut({ duration: 200 })
}
function handleFitView() {
  fitView({ ...fitViewOptions, duration: 200 })
}

async function fitAfterRender() {
  await nextTick()
  window.setTimeout(() => {
    fitView({ ...fitViewOptions, duration: 180 })
  }, 80)
}

function handleReset() {
  setViewport({ x: 0, y: 0, zoom: 1 }, { duration: 200 })
}

async function renderChart() {
  try {
    loading.value = true
    error.value = ''

    if (resolvedConfigId.value == null) {
      try {
        const cfgRes = await getQAConfigDefaults()
        if (cfgRes.success && cfgRes.data?.id) {
          resolvedConfigId.value = Number(cfgRes.data.id)
        }
      } catch {
        // 获取失败时降级为静态图
      }
    }

    const res = await getRagGraphFlow(resolvedConfigId.value)
    if (!res.success || !res.data) {
      error.value = '加载失败'
      return
    }
    flowData.value = res.data
    loading.value = false
    await fitAfterRender()
  } catch (e: any) {
    error.value = e?.message || '流程图渲染失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void renderChart()
})

watch(
  () => props.configId,
  (next) => {
    if (next != null) {
      resolvedConfigId.value = Number(next)
    }
    void renderChart()
  },
)
</script>

<style scoped>
.zoom-btn {
  min-width: 28px;
  height: 28px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  color: #334155;
  font-size: var(--text-base);
  font-weight: 600;
  line-height: 1;
  cursor: pointer;
}

.zoom-btn.wide {
  min-width: 52px;
  padding: 0 10px;
}

.zoom-btn:hover {
  background: #f8fafc;
}

:deep(.vue-flow__node) {
  cursor: default;
}

:deep(.vue-flow__node-groupBg) {
  pointer-events: none;
  z-index: 0 !important;
  background: transparent !important;
}

:deep(.vue-flow__edge-labels) {
  z-index: 8;
}

:deep(.vue-flow__edge-text) {
  font-size: 13px;
  fill: #0f172a;
  font-family: ui-sans-serif, -apple-system, "PingFang SC", sans-serif;
  font-weight: 700;
}

:deep(.vue-flow__edge-textbg) {
  fill: #fff;
  stroke: #cbd5e1;
}

:deep(.vue-flow__edge-path) {
  stroke-width: 2.25px;
}

:deep(.vue-flow__edges) {
  z-index: 6;
}

:deep(.vue-flow__nodes) {
  z-index: 5;
}

:deep(.vue-flow__node-ragNode) {
  z-index: 7 !important;
}

.rag-group {
  width: 100%;
  height: 100%;
  border: 1.5px dashed;
  border-radius: 14px;
  padding: 8px 12px;
  display: flex;
  align-items: flex-start;
  justify-content: flex-start;
  background: color-mix(in srgb, var(--group-fill, #fff) 38%, transparent);
}

.rag-group__label {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.02em;
  opacity: 1;
}
</style>
