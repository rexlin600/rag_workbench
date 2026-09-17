<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="评测分析" subtitle="评测数据集的指标趋势图与多运行对比雷达图">
      <template #meta>
        <div class="flex items-center gap-4">

          <!-- 运行记录多选下拉 -->
          <div v-if="selectedSetId && doneRuns.length" class="flex items-center gap-2">
            <label class="text-sm font-medium text-gray-700 whitespace-nowrap">运行记录：</label>
            <div class="relative" ref="runDropdownRef">
              <!-- 触发按钮 -->
              <button
                type="button"
                @click="runDropdownOpen = !runDropdownOpen"
                class="flex items-center gap-2 px-3 py-1.5 border border-gray-300 rounded-lg bg-white shadow-sm text-sm transition-all hover:border-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-[160px] max-w-[260px]"
              >
                <span class="flex-1 text-left truncate" :class="selectedRunIds.size ? 'text-gray-900' : 'text-gray-400'">
                  {{ runTriggerLabel }}
                </span>
                <span v-if="selectedRunIds.size > 0" class="shrink-0 inline-flex items-center justify-center w-4 h-4 rounded-full bg-blue-100 text-blue-700 text-xs font-bold">
                  {{ selectedRunIds.size }}
                </span>
                <svg class="w-4 h-4 text-gray-400 shrink-0 transition-transform" :class="{ 'rotate-180': runDropdownOpen }" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                </svg>
              </button>

              <!-- 下拉面板 -->
              <div
                v-if="runDropdownOpen"
                class="absolute right-0 top-full mt-1 w-72 bg-white border border-gray-200 rounded-lg shadow-lg z-50 overflow-hidden"
              >
                <!-- 操作栏 -->
                <div class="flex items-center justify-between px-3 py-2 border-b border-gray-100 bg-gray-50/50">
                  <span class="text-xs text-gray-500">最多同时对比 {{ MAX_COMPARE }} 条</span>
                  <button
                    v-if="selectedRunIds.size > 0"
                    @click="selectedRunIds = new Set()"
                    class="text-xs text-blue-600 hover:text-blue-700"
                  >
                    清空
                  </button>
                </div>
                <!-- 运行列表 -->
                <ul class="max-h-60 overflow-y-auto py-1">
                  <li
                    v-for="run in doneRuns"
                    :key="run.id"
                    @click="toggleRun(run)"
                    class="flex items-center gap-3 px-3 py-2.5 cursor-pointer hover:bg-gray-50 transition-colors select-none"
                    :class="{ 'bg-blue-50/60 hover:bg-blue-50': selectedRunIds.has(run.id) }"
                  >
                    <div class="shrink-0 w-4 h-4 rounded border flex items-center justify-center transition-colors"
                      :class="selectedRunIds.has(run.id)
                        ? 'bg-blue-500 border-blue-500'
                        : canSelect(run.id) ? 'border-gray-300' : 'border-gray-200 bg-gray-50'">
                      <svg v-if="selectedRunIds.has(run.id)" class="w-3 h-3 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
                      </svg>
                    </div>
                    <div class="flex-1 min-w-0">
                      <div class="flex items-center gap-2">
                        <span class="text-sm font-medium text-gray-900 truncate">{{ run.name || `#${run.id}` }}</span>
                        <span v-if="run.id === primaryRunId" class="shrink-0 inline-flex items-center px-1.5 py-0.5 rounded text-xs font-semibold bg-blue-100 text-blue-700">主</span>
                      </div>
                      <div class="text-xs text-gray-400 mt-0.5">{{ run.finished_at ? fmtTime(run.finished_at) : '—' }}</div>
                    </div>
                    <div v-if="!canSelect(run.id) && !selectedRunIds.has(run.id)" class="shrink-0 text-xs text-gray-300">已满</div>
                  </li>
                </ul>
              </div>

              <!-- 点击外部关闭 -->
              <div v-if="runDropdownOpen" class="fixed inset-0 z-40" @click="runDropdownOpen = false" />
            </div>
          </div>

          <!-- 数据集选择 -->
          <div class="flex items-center gap-2">
            <label class="text-sm font-medium text-gray-700 whitespace-nowrap">数据集：</label>
            <select
              v-model="selectedSetId"
              @change="onSetChange"
              class="px-3 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 min-w-[160px] max-w-[320px]"
            >
              <option :value="0" disabled>请选择数据集</option>
              <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
          </div>

        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <div v-if="!selectedSetId" class="flex flex-col items-center justify-center h-64 bg-white border border-gray-200 rounded-lg text-gray-400 text-sm">
        请先选择一个评测数据集
      </div>

      <template v-else>
        <!-- Charts -->
        <div v-if="doneRuns.length >= 1" class="grid grid-cols-1 lg:grid-cols-5 gap-6 mb-6">
          <div class="lg:col-span-3 bg-white border border-gray-200 rounded-lg p-5 flex flex-col h-[400px] shadow-sm">
            <MetricLineChart
              title="5 项指标趋势（历次已完成运行，最近 20 条）"
              :labels="trendLabels"
              :datasets="trendDatasets"
              :y-max="1"
            />
          </div>
          <div class="lg:col-span-2 bg-white border border-gray-200 rounded-lg p-5 flex flex-col h-[400px] shadow-sm">
            <div class="mb-4 shrink-0 flex items-center gap-2">
              <span class="text-sm font-semibold text-gray-900">雷达图</span>
              <span v-if="selectedRunIds.size > 1" class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-700">
                {{ selectedRunIds.size }} 条对比
              </span>
            </div>
            <div class="flex-1 min-h-0">
              <MetricRadarChart :datasets="radarDatasets" />
            </div>
          </div>
        </div>
        <div v-else-if="!loadingRuns" class="bg-white border border-gray-200 rounded-lg p-8 text-center text-gray-500 text-sm mb-6 shadow-sm">
          该数据集暂无已完成的运行，图表将在首次运行完成后展示
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import MetricLineChart from '@/components/eval/MetricLineChart.vue'
import MetricRadarChart from '@/components/eval/MetricRadarChart.vue'
import type { RadarDataset } from '@/components/eval/MetricRadarChart.vue'
import { listEvalSets, listEvalRuns } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalSetRead } from '@/services/eval/evalApi'
import { METRIC_KEYS, METRIC_LABELS_CN, METRIC_COLORS, fmtTime } from '@/utils/evalUtils'

const MAX_COMPARE = 4

/** 雷达图仅展示四核心指标（综合分单独在趋势/表格展示） */
const RADAR_METRIC_KEYS = [
  'avg_faithfulness', 'avg_answer_relevancy', 'avg_context_precision', 'avg_context_recall',
] as const

const RADAR_COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6']

const evalSets = ref<EvalSetRead[]>([])
const selectedSetId = ref(0)
const runs = ref<EvalRunRead[]>([])
const loadingRuns = ref(false)
// 选中的运行 ID 集合（有序：按选入顺序，用数组维护顺序）
const selectedRunIds = ref<Set<number>>(new Set())
const selectedRunOrder = ref<number[]>([])   // 维护选入顺序，决定颜色与分组主运行
const runDropdownOpen = ref(false)

// ─── Derived ──────────────────────────────────────────────────────────────
const doneRuns = computed(() =>
  [...runs.value].filter(r => r.status === 'done').sort((a, b) => a.id - b.id)
)

// 第一条选中的运行作为主运行
const primaryRun = computed<EvalRunRead | null>(() =>
  selectedRunOrder.value.length
    ? (runs.value.find(r => r.id === selectedRunOrder.value[0]) ?? null)
    : null
)

// 主运行 ID（用于面板内"主"标签）
const primaryRunId = computed(() => primaryRun.value?.id ?? 0)

// 触发按钮文本
const runTriggerLabel = computed(() => {
  if (!selectedRunOrder.value.length) return '请选择运行记录'
  const first = runs.value.find(r => r.id === selectedRunOrder.value[0])
  const name = first?.name || `#${first?.id}`
  return selectedRunOrder.value.length === 1
    ? name
    : `${name} +${selectedRunOrder.value.length - 1}`
})

// 是否还能继续勾选（已满 MAX_COMPARE 且该 ID 未被选中时禁止）
const canSelect = (id: number) =>
  selectedRunIds.value.has(id) || selectedRunIds.value.size < MAX_COMPARE

const trendLabels = computed(() => doneRuns.value.map(r => `#${r.id}`))
const trendDatasets = computed(() =>
  METRIC_KEYS.map((key, i) => ({
    label: METRIC_LABELS_CN[i],
    data: doneRuns.value.map(r => r[key] ?? null),
    color: METRIC_COLORS[i],
  }))
)

// 雷达图：按选入顺序展示所有选中运行
const radarDatasets = computed<RadarDataset[]>(() =>
  selectedRunOrder.value
    .map((id, i) => {
      const run = runs.value.find(r => r.id === id)
      if (!run) return null
      return {
        label: run.name || `#${run.id}`,
        values: RADAR_METRIC_KEYS.map(k => run[k] ?? null),
        color: RADAR_COLORS[i % RADAR_COLORS.length],
      }
    })
    .filter(Boolean) as RadarDataset[]
)

// ─── Actions ──────────────────────────────────────────────────────────────
const toggleRun = (run: EvalRunRead) => {
  const ids = new Set(selectedRunIds.value)
  const order = [...selectedRunOrder.value]
  if (ids.has(run.id)) {
    ids.delete(run.id)
    const idx = order.indexOf(run.id)
    if (idx !== -1) order.splice(idx, 1)
  } else if (ids.size < MAX_COMPARE) {
    ids.add(run.id)
    order.push(run.id)
  }
  selectedRunIds.value = ids
  selectedRunOrder.value = order
}

const loadRuns = async () => {
  if (!selectedSetId.value) return
  loadingRuns.value = true
  try {
    runs.value = await listEvalRuns({ eval_set_id: selectedSetId.value })
    // 默认选中最新一次已完成运行
    const latest = doneRuns.value[doneRuns.value.length - 1]
    if (latest) {
      selectedRunIds.value = new Set([latest.id])
      selectedRunOrder.value = [latest.id]
    } else {
      selectedRunIds.value = new Set()
      selectedRunOrder.value = []
    }
  } finally {
    loadingRuns.value = false
  }
}

const onSetChange = () => {
  runs.value = []
  selectedRunIds.value = new Set()
  selectedRunOrder.value = []
  loadRuns()
}

onMounted(async () => {
  evalSets.value = await listEvalSets()
  if (evalSets.value.length) {
    selectedSetId.value = evalSets.value[0].id
    await loadRuns()
  }
})
</script>

<style scoped>
/* 移除多余的复杂原生 css 规则，依靠 tailwind 类控制布局与美化 */
</style>
