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
            title="5 项指标趋势（历次已完成运行）"
            :labels="trendLabels"
            :datasets="trendDatasets"
            :y-max="1"
          />
        </div>
        <div class="chart-card">
          <MetricRadarChart
            :title="highlightRun ? (highlightRun.name || `#${highlightRun.id}`) : '最近运行'"
            :values="radarValues"
          />
        </div>
      </div>
      <div v-else-if="!loadingRuns" class="empty-hint" style="margin-bottom:20px">
        该数据集暂无已完成的运行，图表将在首次运行完成后展示
      </div>

      <!-- Runs list for selection -->
      <div class="t-eyebrow section-label">运行记录（点击行可切换雷达图）</div>
      <div v-if="loadingRuns" class="loading-hint">加载中...</div>
      <div v-else-if="!runs.length" class="empty-hint">该数据集暂无运行记录</div>
      <table v-else class="data-table">
        <thead>
          <tr>
            <th></th>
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
            :class="['run-row', run.id === highlightRun?.id ? 'is-selected' : '']"
            @click="run.status === 'done' && selectRun(run)"
          >
            <td>
              <span v-if="run.id === highlightRun?.id" class="dot-active" />
              <span v-else-if="run.status === 'done'" class="dot-idle" />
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
import { ref, computed, onMounted } from 'vue'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import MetricLineChart from '@/components/eval/MetricLineChart.vue'
import MetricRadarChart from '@/components/eval/MetricRadarChart.vue'
import { listEvalSets, listEvalRuns } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalSetRead } from '@/services/eval/evalApi'

const METRIC_KEYS = [
  'avg_faithfulness', 'avg_answer_relevancy',
  'avg_context_precision', 'avg_context_recall', 'avg_answer_correctness',
] as const
const METRIC_LABELS = ['Faithfulness', 'Answer Relevancy', 'Context Precision', 'Context Recall', 'Answer Correctness']
const METRIC_COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#3b82f6']

const evalSets = ref<EvalSetRead[]>([])
const selectedSetId = ref(0)
const runs = ref<EvalRunRead[]>([])
const loadingRuns = ref(false)
const highlightRun = ref<EvalRunRead | null>(null)

const fmtTime = (s: string) => s.replace('T', ' ').slice(0, 16)
const statusLabel = (s: string) =>
  ({ pending: '等待中', running: '运行中', done: '已完成', failed: '失败' }[s] ?? s)

// ─── Derived ──────────────────────────────────────────────────────────────
const doneRuns = computed(() =>
  [...runs.value].filter(r => r.status === 'done').sort((a, b) => a.id - b.id)
)

const trendLabels = computed(() => doneRuns.value.map(r => r.name || `#${r.id}`))
const trendDatasets = computed(() =>
  METRIC_KEYS.map((key, i) => ({
    label: METRIC_LABELS[i],
    data: doneRuns.value.map(r => r[key]),
    color: METRIC_COLORS[i],
  }))
)
const radarValues = computed(() =>
  METRIC_KEYS.map(k => highlightRun.value?.[k] ?? null)
)

// ─── Actions ──────────────────────────────────────────────────────────────
const loadRuns = async () => {
  if (!selectedSetId.value) return
  loadingRuns.value = true
  try {
    runs.value = await listEvalRuns({ eval_set_id: selectedSetId.value })
    const latest = doneRuns.value[doneRuns.value.length - 1] ?? null
    highlightRun.value = latest
  } finally {
    loadingRuns.value = false
  }
}

const onSetChange = () => {
  runs.value = []
  highlightRun.value = null
  loadRuns()
}

const selectRun = (run: EvalRunRead) => {
  highlightRun.value = run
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
.page-shell { padding: 24px; max-width: 1300px; }
.page-head  { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; gap: 16px; }

.dataset-selector { display: flex; align-items: center; gap: 8px; }
.input-sm { padding: 4px 10px; font-size: 13px; height: 34px; min-width: 180px; }

.charts-row { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 24px; }
.chart-card { padding: 16px; border: 1px solid var(--c-border, #e5e7eb); border-radius: 10px; height: 260px; }

.section-label { margin-bottom: 8px; }

.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th, .data-table td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--c-border, #e5e7eb); white-space: nowrap; }
.data-table th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--c-text-2, #6b7280); }
.name-cell { font-weight: 600; }

.run-row { transition: background 0.1s; }
.run-row[style*="cursor"] { cursor: pointer; }
.run-row.is-selected td { background: #eff6ff; }
.run-row:has(.dot-idle):hover td { background: var(--c-surface-2, #f8f9fa); cursor: pointer; }

.dot-active { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #3b82f6; }
.dot-idle   { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #d1d5db; }

.status-chip { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.is-pending { background: #f3f4f6; color: #6b7280; }
.is-running { background: #dbeafe; color: #1d4ed8; }
.is-done    { background: #dcfce7; color: #16a34a; }
.is-failed  { background: #fee2e2; color: #dc2626; }

.loading-hint, .empty-hint { text-align: center; padding: 32px; color: #9ca3af; font-size: 13px; }
</style>
