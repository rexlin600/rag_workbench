<template>
  <div class="page-shell">
    <div class="page-head">
      <div class="t-page-title">指标分析</div>
      <div class="dataset-selector">
        <span class="t-eyebrow" style="white-space:nowrap">数据集</span>
        <select v-model="selectedSetId" class="input input-sm" @change="onSetChange">
          <option :value="0" disabled>请选择数据集</option>
          <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
      </div>
    </div>

    <div v-if="!selectedSetId" class="empty-hint">请先选择一个评测数据集</div>

    <template v-else>
      <!-- Charts -->
      <div v-if="doneRuns.length >= 1" class="charts-row">
        <div class="chart-card">
          <MetricLineChart
            title="5 项指标趋势（历次已完成运行，最近 20 条）"
            :labels="trendLabels"
            :datasets="trendDatasets"
            :y-max="1"
          />
        </div>
        <div class="chart-card">
          <div class="radar-header">
            <span class="section-label t-eyebrow" style="margin:0">雷达图对比</span>
            <span v-if="compareRunIds.size > 0" class="compare-tag">
              +{{ compareRunIds.size }} 项对比
            </span>
          </div>
          <div class="radar-body">
            <MetricRadarChart :datasets="radarDatasets" />
          </div>
        </div>
      </div>
      <div v-else-if="!loadingRuns" class="empty-hint" style="margin-bottom:20px">
        该数据集暂无已完成的运行，图表将在首次运行完成后展示
      </div>

      <!-- Per-category / difficulty breakdown -->
      <template v-if="primaryRun && (categoryBreakdown.length > 0 || difficultyBreakdown.length > 0)">
        <div class="section-header" style="margin-top:24px">
          <span class="t-eyebrow section-label">分组明细</span>
          <span class="t-caption hint-text">主运行「{{ primaryRun.name || `#${primaryRun.id}` }}」各分组平均分</span>
        </div>
        <div class="breakdown-grid">
          <div v-if="categoryBreakdown.length" class="breakdown-card">
            <div class="breakdown-title">按 Category</div>
            <table class="breakdown-table">
              <thead>
                <tr>
                  <th>Category</th>
                  <th>题数</th>
                  <th v-for="l in ITEM_METRIC_LABELS" :key="l">{{ l }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in categoryBreakdown" :key="row.group">
                  <td class="group-cell">{{ row.group }}</td>
                  <td>{{ row.count }}</td>
                  <td v-for="key in ITEM_METRIC_KEYS" :key="key">
                    <MetricScoreCell :value="row.scores[key]" />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="difficultyBreakdown.length" class="breakdown-card">
            <div class="breakdown-title">按 Difficulty</div>
            <table class="breakdown-table">
              <thead>
                <tr>
                  <th>Difficulty</th>
                  <th>题数</th>
                  <th v-for="l in ITEM_METRIC_LABELS" :key="l">{{ l }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in difficultyBreakdown" :key="row.group">
                  <td class="group-cell">
                    <span :class="['badge-diff', `diff-${row.group}`]">{{ row.group }}</span>
                  </td>
                  <td>{{ row.count }}</td>
                  <td v-for="key in ITEM_METRIC_KEYS" :key="key">
                    <MetricScoreCell :value="row.scores[key]" />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <!-- Runs list -->
      <div class="section-header" :style="primaryRun ? 'margin-top:24px' : ''">
        <span class="t-eyebrow section-label">运行记录</span>
        <span class="t-caption hint-text">点击行切换雷达图主数据；勾选添加对比（最多 3 项）</span>
      </div>

      <div v-if="loadingRuns" class="loading-hint">加载中...</div>
      <div v-else-if="!runs.length" class="empty-hint">该数据集暂无运行记录</div>
      <table v-else class="data-table">
        <thead>
          <tr>
            <th style="width:36px"></th>
            <th style="width:32px" title="添加到雷达图对比">对比</th>
            <th>名称</th>
            <th>状态</th>
            <th>进度</th>
            <th>Faithfulness</th>
            <th>Answer Relevancy</th>
            <th>Ctx Precision</th>
            <th>Ctx Recall</th>
            <th>Ans Correctness</th>
            <th>完成时间</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="run in runs"
            :key="run.id"
            :class="['run-row', run.id === primaryRun?.id ? 'is-primary' : '', run.status === 'done' ? 'is-done' : '']"
            @click="run.status === 'done' && setPrimary(run)"
          >
            <!-- primary indicator -->
            <td @click.stop>
              <span v-if="run.id === primaryRun?.id" class="dot-primary" title="当前主数据" />
              <span v-else-if="run.status === 'done'" class="dot-idle" />
            </td>
            <!-- compare checkbox -->
            <td @click.stop style="text-align:center">
              <input
                v-if="run.status === 'done' && run.id !== primaryRun?.id"
                type="checkbox"
                class="compare-cb"
                :checked="compareRunIds.has(run.id)"
                :disabled="!compareRunIds.has(run.id) && compareRunIds.size >= 3"
                @change="toggleCompare(run)"
              />
            </td>
            <td class="name-cell">{{ run.name || `运行 #${run.id}` }}</td>
            <td><span :class="['status-chip', `is-${run.status}`]">{{ statusLabel(run.status) }}</span></td>
            <td>{{ run.scored_items }} / {{ run.total_items }}</td>
            <td><MetricScoreCell :value="run.avg_faithfulness" /></td>
            <td><MetricScoreCell :value="run.avg_answer_relevancy" /></td>
            <td><MetricScoreCell :value="run.avg_context_precision" /></td>
            <td><MetricScoreCell :value="run.avg_context_recall" /></td>
            <td><MetricScoreCell :value="run.avg_answer_correctness" /></td>
            <td>{{ run.finished_at ? fmtTime(run.finished_at) : '—' }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import MetricLineChart from '@/components/eval/MetricLineChart.vue'
import MetricRadarChart from '@/components/eval/MetricRadarChart.vue'
import type { RadarDataset } from '@/components/eval/MetricRadarChart.vue'
import { listEvalSets, listEvalRuns, listEvalRunItems } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalRunItemRead, EvalSetRead } from '@/services/eval/evalApi'
import { METRIC_KEYS, METRIC_LABELS, METRIC_COLORS, fmtTime, statusLabel } from '@/utils/evalUtils'

const ITEM_METRIC_KEYS = [
  'faithfulness', 'answer_relevancy', 'context_precision', 'context_recall', 'answer_correctness',
] as const
type ItemMetricKey = typeof ITEM_METRIC_KEYS[number]

const ITEM_METRIC_LABELS = ['Faithfulness', 'Ans Relevancy', 'Ctx Precision', 'Ctx Recall', 'Ans Correctness']

const COMPARE_COLORS = ['#10b981', '#f59e0b', '#ef4444']

const evalSets = ref<EvalSetRead[]>([])
const selectedSetId = ref(0)
const runs = ref<EvalRunRead[]>([])
const loadingRuns = ref(false)
const primaryRun = ref<EvalRunRead | null>(null)
const compareRunIds = ref<Set<number>>(new Set())
const breakdownItems = ref<EvalRunItemRead[]>([])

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

type BreakdownRow = { group: string; count: number; scores: Record<ItemMetricKey, number | null> }

function groupBreakdown(items: EvalRunItemRead[], keyFn: (i: EvalRunItemRead) => string | null): BreakdownRow[] {
  const map = new Map<string, EvalRunItemRead[]>()
  for (const item of items) {
    const g = keyFn(item)
    if (!g) continue
    if (!map.has(g)) map.set(g, [])
    map.get(g)!.push(item)
  }
  return [...map.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([group, rows]) => {
    const scores = {} as Record<ItemMetricKey, number | null>
    for (const key of ITEM_METRIC_KEYS) {
      const vals = rows.map(r => r[key]).filter((v): v is number => v != null)
      scores[key] = vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length * 10000) / 10000 : null
    }
    return { group, count: rows.length, scores }
  })
}

const categoryBreakdown = computed<BreakdownRow[]>(() => groupBreakdown(breakdownItems.value, i => i.category))
const difficultyBreakdown = computed<BreakdownRow[]>(() => groupBreakdown(breakdownItems.value, i => i.difficulty))

// ─── Actions ──────────────────────────────────────────────────────────────
const loadBreakdownItems = async (run: EvalRunRead) => {
  breakdownItems.value = []
  try {
    const resp = await listEvalRunItems(run.id, { page: 1, page_size: 500 })
    breakdownItems.value = resp.items
  } catch {
    breakdownItems.value = []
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
  if (run) loadBreakdownItems(run)
  else breakdownItems.value = []
})

const onSetChange = () => {
  runs.value = []
  primaryRun.value = null
  compareRunIds.value = new Set()
  breakdownItems.value = []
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

onMounted(async () => {
  evalSets.value = await listEvalSets()
  if (evalSets.value.length) {
    selectedSetId.value = evalSets.value[0].id
    await loadRuns()
  }
})
</script>

<style scoped>
@import '@/assets/eval-shared.css';

.page-shell { padding: 24px; max-width: 1300px; }
.page-head  { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; gap: 16px; }

.dataset-selector { display: flex; align-items: center; gap: 8px; }
.input-sm { padding: 4px 10px; font-size: 13px; height: 34px; min-width: 180px; }

.charts-row {
  display: grid;
  grid-template-columns: 3fr 2fr;
  gap: 16px;
  margin-bottom: 24px;
}
.chart-card {
  padding: 16px;
  border: 1px solid var(--c-border, #e5e7eb);
  border-radius: 10px;
  height: 280px;
  display: flex;
  flex-direction: column;
}

.radar-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  flex-shrink: 0;
}
.compare-tag {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 999px;
  background: #eff6ff;
  color: #3b82f6;
}
.radar-body { flex: 1; min-height: 0; }

.section-header { display: flex; align-items: baseline; gap: 10px; margin-bottom: 8px; }
.section-label  { margin: 0; }
.hint-text      { font-size: 12px; color: var(--c-text-2, #6b7280); }

.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th, .data-table td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--c-border, #e5e7eb); white-space: nowrap; }
.data-table th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--c-text-2, #6b7280); }
.name-cell { font-weight: 600; max-width: 200px; overflow: hidden; text-overflow: ellipsis; }

.run-row { transition: background 0.1s; }
.run-row.is-done { cursor: pointer; }
.run-row.is-primary td { background: #eff6ff; }
.run-row.is-done:not(.is-primary):hover td { background: var(--c-surface-2, #f8f9fa); }

.dot-primary { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #3b82f6; }
.dot-idle    { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #d1d5db; }

.compare-cb { cursor: pointer; width: 14px; height: 14px; accent-color: #10b981; }

.loading-hint, .empty-hint { text-align: center; padding: 32px; color: #9ca3af; font-size: 13px; }

/* Breakdown section */
.breakdown-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(400px, 1fr)); gap: 16px; margin-bottom: 8px; }
.breakdown-card { border: 1px solid var(--c-border, #e5e7eb); border-radius: 10px; overflow: hidden; }
.breakdown-title { padding: 10px 14px; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: var(--c-text-2, #6b7280); background: var(--c-surface-2, #f8f9fa); border-bottom: 1px solid var(--c-border, #e5e7eb); }
.breakdown-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.breakdown-table th, .breakdown-table td { padding: 8px 12px; text-align: left; border-bottom: 1px solid var(--c-border, #e5e7eb); white-space: nowrap; }
.breakdown-table tr:last-child td { border-bottom: none; }
.breakdown-table th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--c-text-2, #6b7280); }
.group-cell { font-weight: 600; }

/* difficulty badges */
.badge-diff { display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.diff-easy   { background: #d1fae5; color: #065f46; }
.diff-medium { background: #fef3c7; color: #92400e; }
.diff-hard   { background: #fee2e2; color: #991b1b; }
</style>
