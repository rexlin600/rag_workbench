<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="评测分析" subtitle="评测数据集的指标趋势、双运行雷达对比与指标差值">
      <template #meta>
        <div class="flex items-center gap-4">

          <!-- 数据集选择 -->
          <div class="flex items-center gap-2">
            <label class="text-sm font-medium text-gray-700 whitespace-nowrap">数据集：</label>
            <select
              v-model="selectedSetId"
              @change="onSetChange"
              class="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400 min-w-[220px] max-w-[380px]"
            >
              <option :value="0" disabled>请选择数据集</option>
              <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
          </div>

          <!-- 运行记录多选下拉 -->
          <div v-if="selectedSetId && doneRuns.length" class="flex items-center gap-2">
            <label class="text-sm font-medium text-gray-700 whitespace-nowrap">运行记录：</label>
            <div class="relative" ref="runDropdownRef">
              <!-- 触发按钮 -->
              <button
                type="button"
                @click="toggleRunDropdown"
                class="flex items-center gap-2 px-3 py-2 border border-gray-300 rounded-lg bg-white text-sm transition-colors hover:border-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-[220px] max-w-[320px]"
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
                class="absolute right-0 top-full mt-1 w-80 bg-white border border-gray-200 rounded-lg shadow-lg z-50 overflow-hidden"
              >
                <!-- 名称搜索 -->
                <div class="px-3 pt-2 pb-1.5 border-b border-gray-100">
                  <input
                    v-model="runSearch"
                    type="text"
                    placeholder="搜索运行名称..."
                    class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500"
                  />
                </div>                <!-- 模式筛选（跨模式指标不可直接对比） -->
                <div class="px-3 pt-2 pb-1.5 border-b border-gray-100 flex items-center gap-2">
                  <span class="text-xs text-gray-500 shrink-0">模式</span>
                  <select
                    v-model="modeFilter"
                    class="flex-1 px-2 py-1 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500"
                  >
                    <option value="">全部</option>
                    <option v-for="m in modeOptions" :key="m" :value="m">{{ m }}</option>
                    <option value="__none__">未标注</option>
                  </select>
                </div>
                <!-- 操作栏 -->
                <div class="flex items-center justify-between px-3 py-2 border-b border-gray-100 bg-gray-50/50">
                  <span class="text-xs text-gray-500">最多同时对比 {{ MAX_COMPARE }} 条</span>
                  <button
                    v-if="selectedRunIds.size > 0"
                    @click="clearRunSelection"
                    class="text-xs text-blue-600 hover:text-blue-700"
                  >
                    清空
                  </button>
                </div>
                <!-- 运行列表：默认 10 条，下滑加载下一页 -->
                <ul class="max-h-60 overflow-y-auto py-1" @scroll="onRunListScroll">
                  <li
                    v-for="run in visibleRuns"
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
                        <span v-if="runMode(run)" class="shrink-0 inline-flex items-center px-1.5 py-0.5 rounded text-xs font-semibold border" :class="runModeClass(runMode(run))">{{ runMode(run) }}</span>
                      </div>
                      <div class="text-xs text-gray-400 mt-0.5">{{ run.finished_at ? fmtTime(run.finished_at) : '—' }}</div>
                    </div>
                    <div v-if="!canSelect(run.id) && !selectedRunIds.has(run.id)" class="shrink-0 text-xs text-gray-300">已满</div>
                  </li>
                  <li v-if="!filteredRuns.length" class="px-3 py-6 text-center text-xs text-gray-400">
                    无匹配的运行记录
                  </li>
                  <li v-else-if="runVisibleCount < filteredRuns.length" class="px-3 py-1.5 text-center text-xs text-gray-300 select-none">
                    下滑加载更多…
                  </li>
                </ul>
              </div>

              <!-- 点击外部关闭 -->
              <div v-if="runDropdownOpen" class="fixed inset-0 z-40" @click="runDropdownOpen = false" />
            </div>
          </div>

          <!-- 刷新 -->
          <button
            type="button"
            @click="refreshRuns"
            :disabled="refreshing || !selectedSetId"
            class="btn flex items-center gap-1.5"
          >
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': refreshing }" />
            <span>{{ refreshing ? '刷新中...' : '刷新' }}</span>
          </button>

        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto">
      <div class="h-full flex flex-col px-6 py-4">
        <div v-if="!selectedSetId" class="flex-1 flex flex-col items-center justify-center bg-white border border-gray-200 rounded-lg text-gray-400 text-sm">
          请先选择一个评测数据集
        </div>

        <template v-else>
          <div v-if="doneRuns.length >= 1" class="flex-1 min-h-0 flex flex-col gap-6">
            <!-- 第一行：指标趋势（整行，占 40% 高度） -->
            <div class="bg-white border border-gray-200 rounded-lg p-5 flex-[2] min-h-0 shadow-sm">
              <MetricLineChart
                :title="`5 项指标趋势（最近 ${TREND_COUNT} 次已完成运行）`"
                :labels="trendLabels"
                :datasets="trendDatasets"
              />
            </div>

            <!-- 第二行：雷达图 + 指标差值（各占一半，占 60% 高度） -->
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 flex-[3] min-h-0">
              <div class="bg-white border border-gray-200 rounded-lg p-5 flex flex-col min-h-0 shadow-sm">
                <div class="mb-4 shrink-0 flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">雷达图</span>
                  <span v-if="selectedRunIds.size === 2" class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-700">
                    2 条对比
                  </span>
                </div>
                <div class="flex-1 min-h-0">
                  <MetricRadarChart :datasets="radarDatasets" />
                </div>
              </div>

              <div class="bg-white border border-gray-200 rounded-lg p-5 flex flex-col min-h-0 shadow-sm">
                <div class="mb-4 shrink-0 flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">指标差值</span>
                  <span v-if="comparePair" class="text-xs text-gray-400 truncate">
                    {{ comparePair.current.name || `#${comparePair.current.id}` }}
                    vs
                    {{ comparePair.baseline.name || `#${comparePair.baseline.id}` }}
                  </span>
                </div>
                <div class="flex-1 min-h-0">
                  <MetricDeltaChart
                    v-if="comparePair"
                    :labels="deltaLabels"
                    :baseline-label="comparePair.baseline.name || `#${comparePair.baseline.id}`"
                    :current-label="comparePair.current.name || `#${comparePair.current.id}`"
                    :baseline-values="deltaBaselineValues"
                    :current-values="deltaCurrentValues"
                  />
                  <div v-else class="h-full flex items-center justify-center text-sm text-gray-400">
                    选择两次已完成运行后展示指标差值（绿升红降）
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div v-else-if="!loadingRuns" class="flex-1 flex items-center justify-center bg-white border border-gray-200 rounded-lg p-8 text-center text-gray-500 text-sm shadow-sm">
            该数据集暂无已完成的运行，图表将在首次运行完成后展示
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import MetricLineChart from '@/components/eval/MetricLineChart.vue'
import MetricRadarChart from '@/components/eval/MetricRadarChart.vue'
import MetricDeltaChart from '@/components/eval/MetricDeltaChart.vue'
import type { RadarDataset } from '@/components/eval/MetricRadarChart.vue'
import { listEvalSets, listEvalRuns } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalSetRead } from '@/services/eval/evalApi'
import { METRIC_KEYS, METRIC_LABELS_CN, METRIC_COLORS, fmtTime } from '@/utils/evalUtils'

/** 雷达/差值对比固定只能选两次运行 */
const MAX_COMPARE = 2
/** 指标趋势默认展示最近 N 次已完成运行 */
const TREND_COUNT = 6
/** 运行记录下拉每页条数 */
const RUN_PAGE_SIZE = 10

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

// 下拉列表：名称、ID 倒序
const runSearch = ref('')
const runVisibleCount = ref(RUN_PAGE_SIZE)

const sortedRuns = computed(() =>
  [...doneRuns.value].sort((a, b) => {
    const an = (a.name ?? `#${a.id}`).toLowerCase()
    const bn = (b.name ?? `#${b.id}`).toLowerCase()
    return bn.localeCompare(an) || b.id - a.id
  })
)

// 名称模糊搜索（大小写不敏感的包含匹配）
const modeFilter = ref('')

const runMode = (run: { collection_config?: { retrieval_mode?: string | null } | null }) =>
  (run.collection_config?.retrieval_mode || '').trim()

const RUN_MODE_CLASSES: Record<string, string> = {
  vector: 'bg-gray-100 text-gray-600 border-gray-200',
  hybrid: 'bg-blue-50 text-blue-700 border-blue-200',
  local: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  global: 'bg-violet-50 text-violet-700 border-violet-200',
  graph: 'bg-teal-50 text-teal-700 border-teal-200',
  mix: 'bg-amber-50 text-amber-700 border-amber-200',
}
const runModeClass = (mode: string) => RUN_MODE_CLASSES[mode] || 'bg-gray-100 text-gray-500 border-gray-200'

const modeOptions = computed(() => {
  const set = new Set<string>()
  for (const r of sortedRuns.value) {
    const m = runMode(r)
    if (m) set.add(m)
  }
  return Array.from(set).sort()
})

const filteredRuns = computed(() => {
  let list = sortedRuns.value
  if (modeFilter.value === '__none__') {
    list = list.filter(r => !runMode(r))
  } else if (modeFilter.value) {
    list = list.filter(r => runMode(r) === modeFilter.value)
  }
  const q = runSearch.value.trim().toLowerCase()
  if (!q) return list
  return list.filter(r => (r.name ?? `#${r.id}`).toLowerCase().includes(q))
})

const visibleRuns = computed(() => filteredRuns.value.slice(0, runVisibleCount.value))

// 列表滚动到底部时加载下一页
const onRunListScroll = (e: Event) => {
  const el = e.target as HTMLElement
  if (el.scrollTop + el.clientHeight < el.scrollHeight - 24) return
  if (runVisibleCount.value < filteredRuns.value.length) {
    runVisibleCount.value = Math.min(runVisibleCount.value + RUN_PAGE_SIZE, filteredRuns.value.length)
  }
}

const toggleRunDropdown = () => {
  runDropdownOpen.value = !runDropdownOpen.value
  // 每次展开回到首页并清空搜索
  if (runDropdownOpen.value) {
    runSearch.value = ''
    runVisibleCount.value = RUN_PAGE_SIZE
  }
}

const clearRunSelection = () => {
  selectedRunIds.value = new Set()
  selectedRunOrder.value = []
}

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

// 趋势图仅取最近 TREND_COUNT 次已完成运行
const trendRuns = computed(() => doneRuns.value.slice(-TREND_COUNT))

// 横坐标展示运行批次名称（无名称时回退 #ID）
const trendLabels = computed(() => trendRuns.value.map(r => r.name || `#${r.id}`))
const trendDatasets = computed(() =>
  METRIC_KEYS.map((key, i) => ({
    label: METRIC_LABELS_CN[i],
    data: trendRuns.value.map(r => r[key] ?? null),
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

// 差值图：恰好选中两次运行时可用，较早一次为基准、较新一次为当前
const comparePair = computed<{ baseline: EvalRunRead; current: EvalRunRead } | null>(() => {
  if (selectedRunOrder.value.length !== 2) return null
  const found = selectedRunOrder.value
    .map(id => runs.value.find(r => r.id === id))
    .filter((r): r is EvalRunRead => !!r)
  if (found.length !== 2) return null
  const [a, b] = [...found].sort((x, y) => x.id - y.id)
  return { baseline: a, current: b }
})

const deltaLabels = [...METRIC_LABELS_CN]
const deltaBaselineValues = computed(() =>
  comparePair.value ? METRIC_KEYS.map(k => comparePair.value!.baseline[k] ?? null) : []
)
const deltaCurrentValues = computed(() =>
  comparePair.value ? METRIC_KEYS.map(k => comparePair.value!.current[k] ?? null) : []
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
    // 默认选中最近两次已完成运行（最新一次在前，作为主运行）
    const latestTwo = doneRuns.value.slice(-2).reverse()
    if (latestTwo.length) {
      selectedRunIds.value = new Set(latestTwo.map(r => r.id))
      selectedRunOrder.value = latestTwo.map(r => r.id)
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

// 手动刷新：重新拉取运行记录，并回到默认的最新两条对比，
// 保证新完成的运行立即反映到雷达图与指标差值图上
const refreshing = ref(false)
const refreshRuns = async () => {
  if (!selectedSetId.value || refreshing.value) return
  refreshing.value = true
  try {
    runs.value = await listEvalRuns({ eval_set_id: selectedSetId.value })
    const latestTwo = doneRuns.value.slice(-2).reverse()
    selectedRunIds.value = new Set(latestTwo.map(r => r.id))
    selectedRunOrder.value = latestTwo.map(r => r.id)
  } finally {
    refreshing.value = false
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
