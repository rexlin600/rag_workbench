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

        <!-- Per-category / difficulty / query_kind breakdown -->
        <template v-if="primaryRun && breakdown && (breakdown.by_category.length > 0 || breakdown.by_difficulty.length > 0 || (breakdown.by_query_kind && breakdown.by_query_kind.length > 0))">
          <div class="mb-4 flex items-baseline gap-2">
            <h4 class="text-base font-semibold text-gray-900">分组明细</h4>
            <span class="text-xs text-gray-500">运行「{{ primaryRun.name || `#${primaryRun.id}` }}」各分组平均分</span>
          </div>
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div v-if="breakdown.by_category.length" class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm">
              <div class="px-4 py-3 bg-gray-50/50 border-b border-gray-200">
                <span class="text-xs font-semibold text-gray-700 uppercase tracking-wider">按 Category</span>
              </div>
              <div class="overflow-x-auto">
                <table class="w-full border-collapse">
                  <thead>
                    <tr class="border-b border-gray-200 bg-gray-50/20">
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">Category</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">题数</th>
                      <th v-for="l in BREAKDOWN_METRIC_LABELS" :key="l.en" class="px-4 text-left align-middle font-medium text-gray-700" style="height:44px">
                        <span class="block text-xs leading-tight">{{ l.cn }}</span>
                        <span class="block text-xs font-normal text-gray-400 leading-tight">{{ l.en }}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody class="[&_tr:last-child]:border-0">
                    <tr v-for="row in breakdown.by_category" :key="row.group" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                      <td class="h-10 px-4 align-middle text-sm font-medium text-gray-900">{{ row.group }}</td>
                      <td class="h-10 px-4 align-middle text-sm text-gray-600">{{ row.count }}</td>
                      <td v-for="key in BREAKDOWN_METRIC_KEYS" :key="String(key)" class="h-10 px-4 align-middle text-sm">
                        <MetricScoreCell :value="row[key] as number | null" />
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
            <div v-if="breakdown.by_difficulty.length" class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm">
              <div class="px-4 py-3 bg-gray-50/50 border-b border-gray-200">
                <span class="text-xs font-semibold text-gray-700 uppercase tracking-wider">按 Difficulty</span>
              </div>
              <div class="overflow-x-auto">
                <table class="w-full border-collapse">
                  <thead>
                    <tr class="border-b border-gray-200 bg-gray-50/20">
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">Difficulty</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">题数</th>
                      <th v-for="l in BREAKDOWN_METRIC_LABELS" :key="l.en" class="px-4 text-left align-middle font-medium text-gray-700" style="height:44px">
                        <span class="block text-xs leading-tight">{{ l.cn }}</span>
                        <span class="block text-xs font-normal text-gray-400 leading-tight">{{ l.en }}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody class="[&_tr:last-child]:border-0">
                    <tr v-for="row in breakdown.by_difficulty" :key="row.group" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                      <td class="h-10 px-4 align-middle text-sm font-medium">
                        <span :class="getDiffBadgeClass(row.group)" class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium">
                          {{ row.group }}
                        </span>
                      </td>
                      <td class="h-10 px-4 align-middle text-sm text-gray-600">{{ row.count }}</td>
                      <td v-for="key in BREAKDOWN_METRIC_KEYS" :key="String(key)" class="h-10 px-4 align-middle text-sm">
                        <MetricScoreCell :value="row[key] as number | null" />
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
            <div v-if="breakdown.by_query_kind && breakdown.by_query_kind.length" class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm">
              <div class="px-4 py-3 bg-gray-50/50 border-b border-gray-200">
                <span class="text-xs font-semibold text-gray-700 uppercase tracking-wider">按 Query Kind</span>
              </div>
              <div class="overflow-x-auto">
                <table class="w-full border-collapse">
                  <thead>
                    <tr class="border-b border-gray-200 bg-gray-50/20">
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">题型</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">题数</th>
                      <th v-for="l in BREAKDOWN_METRIC_LABELS" :key="l.en" class="px-4 text-left align-middle font-medium text-gray-700" style="height:44px">
                        <span class="block text-xs leading-tight">{{ l.cn }}</span>
                        <span class="block text-xs font-normal text-gray-400 leading-tight">{{ l.en }}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody class="[&_tr:last-child]:border-0">
                    <tr v-for="row in breakdown.by_query_kind" :key="row.group" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                      <td class="h-10 px-4 align-middle text-sm font-medium text-gray-900">{{ row.group || 'single' }}</td>
                      <td class="h-10 px-4 align-middle text-sm text-gray-600">{{ row.count }}</td>
                      <td v-for="key in BREAKDOWN_METRIC_KEYS" :key="String(key)" class="h-10 px-4 align-middle text-sm">
                        <MetricScoreCell :value="row[key] as number | null" />
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </template>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import MetricLineChart from '@/components/eval/MetricLineChart.vue'
import MetricRadarChart from '@/components/eval/MetricRadarChart.vue'
import type { RadarDataset } from '@/components/eval/MetricRadarChart.vue'
import { listEvalSets, listEvalRuns, getEvalRunBreakdown } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalRunBreakdown, EvalRunBreakdownRow, EvalSetRead } from '@/services/eval/evalApi'
import { METRIC_KEYS, METRIC_LABELS_CN, METRIC_COLORS, fmtTime } from '@/utils/evalUtils'

const MAX_COMPARE = 4

const BREAKDOWN_METRIC_KEYS: (keyof EvalRunBreakdownRow)[] = [
  'avg_faithfulness', 'avg_answer_relevancy', 'avg_context_precision', 'avg_context_recall', 'avg_answer_correctness',
]
const BREAKDOWN_METRIC_LABELS = [
  { cn: '忠实度', en: 'Faithfulness' },
  { cn: '答案相关性', en: 'Ans Relevancy' },
  { cn: '上下文精确率', en: 'Ctx Precision' },
  { cn: '上下文召回率', en: 'Ctx Recall' },
  { cn: '答案正确性', en: 'Ans Correctness' },
]

const RADAR_COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6']

const evalSets = ref<EvalSetRead[]>([])
const selectedSetId = ref(0)
const runs = ref<EvalRunRead[]>([])
const loadingRuns = ref(false)
// 选中的运行 ID 集合（有序：按选入顺序，用数组维护顺序）
const selectedRunIds = ref<Set<number>>(new Set())
const selectedRunOrder = ref<number[]>([])   // 维护选入顺序，决定颜色与分组主运行
const runDropdownOpen = ref(false)
const breakdown = ref<EvalRunBreakdown | null>(null)

// ─── Derived ──────────────────────────────────────────────────────────────
const doneRuns = computed(() =>
  [...runs.value].filter(r => r.status === 'done').sort((a, b) => a.id - b.id)
)

// 第一条选中的运行作为分组明细主运行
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
        values: METRIC_KEYS.map(k => run[k] ?? null),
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

const loadBreakdown = async (run: EvalRunRead) => {
  breakdown.value = null
  try {
    breakdown.value = await getEvalRunBreakdown(run.id)
  } catch {
    breakdown.value = null
  }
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

watch(primaryRun, (run) => {
  if (run) loadBreakdown(run)
  else breakdown.value = null
})

const onSetChange = () => {
  runs.value = []
  selectedRunIds.value = new Set()
  selectedRunOrder.value = []
  breakdown.value = null
  loadRuns()
}

const getDiffBadgeClass = (diff: string) => {
  switch (diff) {
    case '简单': return 'bg-green-50 text-green-700 border border-green-100'
    case '中等': return 'bg-amber-50 text-amber-700 border border-amber-100'
    case '困难': return 'bg-red-50 text-red-700 border border-red-100'
    default: return 'bg-gray-50 text-gray-700 border border-gray-100'
  }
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
