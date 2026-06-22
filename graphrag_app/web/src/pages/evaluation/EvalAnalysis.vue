<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="指标分析" subtitle="评测数据集的指标趋势趋势图与多运行对比雷达图">
      <template #meta>
        <div class="flex items-center gap-3">
          <label class="text-sm font-medium text-gray-700 whitespace-nowrap">数据集：</label>
          <select
            v-model="selectedSetId"
            @change="onSetChange"
            class="px-3 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 w-60"
          >
            <option :value="0" disabled>请选择数据集</option>
            <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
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
          <div class="lg:col-span-3 bg-white border border-gray-200 rounded-lg p-5 flex flex-col h-[320px] shadow-sm">
            <MetricLineChart
              title="5 项指标趋势（历次已完成运行，最近 20 条）"
              :labels="trendLabels"
              :datasets="trendDatasets"
              :y-max="1"
            />
          </div>
          <div class="lg:col-span-2 bg-white border border-gray-200 rounded-lg p-5 flex flex-col h-[320px] shadow-sm">
            <div class="flex items-center justify-between mb-4 shrink-0">
              <span class="text-sm font-semibold text-gray-900">雷达图对比</span>
              <span v-if="compareRunIds.size > 0" class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-700">
                +{{ compareRunIds.size }} 项对比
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

        <!-- Per-category / difficulty breakdown -->
        <template v-if="primaryRun && breakdown && (breakdown.by_category.length > 0 || breakdown.by_difficulty.length > 0)">
          <div class="mb-4 flex items-center justify-between">
            <div class="flex items-baseline gap-2">
              <h4 class="text-base font-semibold text-gray-900">分组明细</h4>
              <span class="text-xs text-gray-500">主运行「{{ primaryRun.name || `#${primaryRun.id}` }}」各分组平均分</span>
            </div>
          </div>
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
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
                      <th v-for="l in BREAKDOWN_METRIC_LABELS" :key="l" class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">{{ l }}</th>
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
                      <th v-for="l in BREAKDOWN_METRIC_LABELS" :key="l" class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">{{ l }}</th>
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
          </div>
        </template>

        <!-- Runs list -->
        <div class="mb-4 flex items-center justify-between">
          <div class="flex items-baseline gap-2">
            <h4 class="text-base font-semibold text-gray-900">运行记录</h4>
            <span class="text-xs text-gray-500">点击行切换雷达图主数据；勾选添加对比（最多 3 项）</span>
          </div>
        </div>

        <div v-if="loadingRuns" class="bg-white border border-gray-200 rounded-lg p-8 flex items-center justify-center text-gray-500 text-sm shadow-sm">
          <div class="flex items-center justify-center gap-2">
            <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
            <span>加载中...</span>
          </div>
        </div>
        <div v-else-if="!runs.length" class="bg-white border border-gray-200 rounded-lg p-8 text-center text-gray-500 text-sm shadow-sm">
          该数据集暂无运行记录
        </div>
        <div v-else class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm mb-6">
          <div class="overflow-x-auto">
            <table class="w-full border-collapse">
              <thead>
                <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                  <th class="h-12 px-4 text-center align-middle font-medium text-gray-700 text-sm w-9"></th>
                  <th class="h-12 px-4 text-center align-middle font-medium text-gray-700 text-sm w-12" title="添加到雷达图对比">对比</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">名称</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">进度</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Faithfulness</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Answer Relevancy</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Ctx Precision</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Ctx Recall</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Ans Correctness</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">完成时间</th>
                </tr>
              </thead>
              <tbody class="[&_tr:last-child]:border-0">
                <tr
                  v-for="run in runs"
                  :key="run.id"
                  class="border-b border-gray-200 transition-colors hover:bg-gray-50/50"
                  :class="{
                    'bg-blue-50/40 hover:bg-blue-50/60': run.id === primaryRun?.id,
                    'cursor-pointer': run.status === 'done'
                  }"
                  @click="run.status === 'done' && setPrimary(run)"
                >
                  <!-- primary indicator -->
                  <td class="h-12 px-4 align-middle text-center" @click.stop>
                    <span v-if="run.id === primaryRun?.id" class="inline-block w-2 h-2 rounded-full bg-blue-500 animate-pulse" title="当前主数据" />
                    <span v-else-if="run.status === 'done'" class="inline-block w-2 h-2 rounded-full bg-gray-300" />
                  </td>
                  <!-- compare checkbox -->
                  <td class="h-12 px-4 align-middle text-center" @click.stop>
                    <input
                      v-if="run.status === 'done' && run.id !== primaryRun?.id"
                      type="checkbox"
                      class="cursor-pointer w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                      :checked="compareRunIds.has(run.id)"
                      :disabled="!compareRunIds.has(run.id) && compareRunIds.size >= 3"
                      @change="toggleCompare(run)"
                    />
                  </td>
                  <td class="h-12 px-4 align-middle text-sm font-semibold text-gray-900 max-w-[200px] truncate" :title="run.name || `运行 #${run.id}`">
                    {{ run.name || `运行 #${run.id}` }}
                  </td>
                  <td class="h-12 px-4 align-middle text-sm">
                    <span :class="getStatusBadgeClass(run.status)" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium">
                      {{ statusLabel(run.status) }}
                    </span>
                  </td>
                  <td class="h-12 px-4 align-middle text-sm text-gray-600">
                    {{ run.scored_items }} / {{ run.total_items }}
                  </td>
                  <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_faithfulness" /></td>
                  <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_answer_relevancy" /></td>
                  <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_context_precision" /></td>
                  <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_context_recall" /></td>
                  <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_answer_correctness" /></td>
                  <td class="h-12 px-4 align-middle text-sm text-gray-500">
                    {{ run.finished_at ? fmtTime(run.finished_at) : '—' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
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
import { METRIC_KEYS, METRIC_LABELS, METRIC_COLORS, fmtTime, statusLabel } from '@/utils/evalUtils'

const BREAKDOWN_METRIC_KEYS: (keyof EvalRunBreakdownRow)[] = [
  'avg_faithfulness', 'avg_answer_relevancy', 'avg_context_precision', 'avg_context_recall', 'avg_answer_correctness',
]
const BREAKDOWN_METRIC_LABELS = ['Faithfulness', 'Ans Relevancy', 'Ctx Precision', 'Ctx Recall', 'Ans Correctness']

const COMPARE_COLORS = ['#10b981', '#f59e0b', '#ef4444']

const evalSets = ref<EvalSetRead[]>([])
const selectedSetId = ref(0)
const runs = ref<EvalRunRead[]>([])
const loadingRuns = ref(false)
const primaryRun = ref<EvalRunRead | null>(null)
const compareRunIds = ref<Set<number>>(new Set())
const breakdown = ref<EvalRunBreakdown | null>(null)

// ─── Derived ──────────────────────────────────────────────────────────────
const doneRuns = computed(() =>
  [...runs.value].filter(r => r.status === 'done').sort((a, b) => a.id - b.id)
)

// 趋势图：x 轴用短标签（#id），tooltip 中通过 datasets 回调可扩展
const trendLabels = computed(() => doneRuns.value.map(r => `#${r.id}`))
const trendDatasets = computed(() =>
  METRIC_KEYS.map((key, i) => ({
    label: METRIC_LABELS[i],
    data: doneRuns.value.map(r => r[key] ?? null),
    color: METRIC_COLORS[i],
  }))
)

// 雷达图：主数据 + 最多 3 条对比
const radarDatasets = computed<RadarDataset[]>(() => {
  const result: RadarDataset[] = []
  if (primaryRun.value) {
    result.push({
      label: primaryRun.value.name || `#${primaryRun.value.id}`,
      values: METRIC_KEYS.map(k => primaryRun.value![k] ?? null),
      color: '#6366f1',
    })
  }
  const compareList = runs.value.filter(r => compareRunIds.value.has(r.id))
  compareList.forEach((run, i) => {
    result.push({
      label: run.name || `#${run.id}`,
      values: METRIC_KEYS.map(k => run[k] ?? null),
      color: COMPARE_COLORS[i % COMPARE_COLORS.length],
    })
  })
  return result
})

// ─── Actions ──────────────────────────────────────────────────────────────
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
    primaryRun.value = doneRuns.value[doneRuns.value.length - 1] ?? null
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
  primaryRun.value = null
  compareRunIds.value = new Set()
  breakdown.value = null
  loadRuns()
}

const setPrimary = (run: EvalRunRead) => {
  if (compareRunIds.value.has(run.id)) {
    const next = new Set(compareRunIds.value)
    next.delete(run.id)
    compareRunIds.value = next
  }
  primaryRun.value = run
}

const toggleCompare = (run: EvalRunRead) => {
  const next = new Set(compareRunIds.value)
  if (next.has(run.id)) {
    next.delete(run.id)
  } else if (next.size < 3) {
    next.add(run.id)
  }
  compareRunIds.value = next
}

const getStatusBadgeClass = (status: string) => {
  switch (status) {
    case 'pending': return 'bg-gray-100 text-gray-800 border border-gray-200'
    case 'running': return 'bg-blue-50 text-blue-700 border border-blue-100'
    case 'done': return 'bg-green-50 text-green-700 border border-green-100'
    case 'failed': return 'bg-red-50 text-red-700 border border-red-100'
    default: return 'bg-gray-50 text-gray-700 border border-gray-100'
  }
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
