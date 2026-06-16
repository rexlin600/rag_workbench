<template>
  <div class="relative h-full w-full overflow-hidden bg-slate-50/70">
    <div
      v-if="!loading && !error"
      class="absolute right-4 top-4 z-10 flex items-center gap-2 rounded-xl border border-slate-200 bg-white/95 p-2 shadow-sm backdrop-blur"
    >
      <button class="zoom-btn" type="button" @click="handleZoomOut">-</button>
      <div class="min-w-14 text-center text-xs font-medium text-slate-600">{{ zoomPercent }}</div>
      <button class="zoom-btn" type="button" @click="handleZoomIn">+</button>
      <button class="zoom-btn wide" type="button" @click="handleFitView">居中适配</button>
      <button class="zoom-btn wide" type="button" @click="handleReset">原始比例</button>
    </div>

    <div v-if="loading" class="flex h-full items-center justify-center text-sm text-gray-400">
      加载中...
    </div>
    <div v-else-if="error" class="flex h-full items-center justify-center text-sm text-red-400">
      {{ error }}
    </div>

    <VueFlow
      v-else
      :nodes="allNodes"
      :edges="flowData.edges"
      :default-edge-options="defaultEdgeOptions"
      :fit-view-on-init="true"
      :fit-view-options="{ padding: 0.1, maxZoom: 1.2 }"
      :min-zoom="0.2"
      :max-zoom="2.5"
      :nodes-draggable="false"
      :nodes-connectable="false"
      :elements-selectable="true"
      :elevate-edges-on-select="false"
      class="h-full w-full"
    >
      <template #node-ragNode="nodeProps">
        <RagFlowNode :data="nodeProps.data" />
      </template>
      <template #node-groupBg="nodeProps">
        <div
          class="rag-group"
          :style="{
            background: nodeProps.data.fill,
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
import { computed, onMounted, ref } from 'vue'
import { VueFlow, useVueFlow, MarkerType } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'

import RagFlowNode from './RagFlowNode.vue'
import { getRagGraphFlow, type FlowData, type FlowNode } from '@/services/configuration/ragGraphApi'
import { getQAConfigDefaults } from '@/services/configuration/qaConfigApi'

const props = defineProps<{ configId?: number | null }>()

const resolvedConfigId = ref<number | null>(props.configId ?? null)

const loading = ref(true)
const error = ref('')
const flowData = ref<FlowData>({ nodes: [], edges: [], groups: [] })

const { fitView, zoomIn, zoomOut, setViewport, viewport } = useVueFlow()

const zoomPercent = computed(() => `${Math.round((viewport.value.zoom || 1) * 100)}%`)

const defaultEdgeOptions = {
  type: 'default',
  markerEnd: {
    type: MarkerType.ArrowClosed,
    width: 24,
    height: 24,
    color: '#475569',
  },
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
    style: { width: `${g.size.width}px`, height: `${g.size.height}px` },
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
  fitView({ padding: 0.12, maxZoom: 1.2, duration: 200 })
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
  } catch (e: any) {
    error.value = e?.message || '流程图渲染失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void renderChart()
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
}

:deep(.vue-flow__edge-text) {
  font-size: 11px;
  fill: #475569;
  font-family: ui-sans-serif, -apple-system, sans-serif;
  font-weight: 500;
}

:deep(.vue-flow__edge-textbg) {
  fill: #f8fafc;
}

:deep(.vue-flow__edge-path) {
  stroke: #64748b;
  stroke-width: 2px;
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
  opacity: 0.55;
}

.rag-group__label {
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
}
</style>
