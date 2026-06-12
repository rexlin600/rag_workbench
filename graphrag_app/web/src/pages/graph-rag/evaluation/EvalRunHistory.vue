<template>
  <div class="page-shell">
    <div class="page-head">
      <div class="t-page-title">评测历史</div>
      <button class="btn btn-ghost btn-sm" :disabled="loading" @click="loadRuns">刷新</button>
    </div>

    <div v-if="loading" class="loading-hint">加载中...</div>
    <div v-else-if="!runs.length" class="empty-hint">暂无评测运行记录</div>
    <table v-else class="data-table">
      <thead>
        <tr>
          <th>名称</th>
          <th>状态</th>
          <th>进度</th>
          <th>Faithfulness</th>
          <th>Answer Relevancy</th>
          <th>Context Precision</th>
          <th>Context Recall</th>
          <th>Answer Correctness</th>
          <th>Token 用量</th>
          <th>完成时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="run in runs" :key="run.id">
          <td class="name-cell">{{ run.name || `运行 #${run.id}` }}</td>
          <td>
            <span :class="['status-chip', `is-${run.status}`]">{{ statusLabel(run.status) }}</span>
          </td>
          <td>{{ run.scored_items }} / {{ run.total_items }}</td>
          <td><MetricScoreCell :value="run.avg_faithfulness" /></td>
          <td><MetricScoreCell :value="run.avg_answer_relevancy" /></td>
          <td><MetricScoreCell :value="run.avg_context_precision" /></td>
          <td><MetricScoreCell :value="run.avg_context_recall" /></td>
          <td><MetricScoreCell :value="run.avg_answer_correctness" /></td>
          <td>{{ run.eval_tokens_used.toLocaleString() }}</td>
          <td>{{ run.finished_at ? fmtTime(run.finished_at) : '—' }}</td>
          <td>
            <div class="row-actions">
              <button class="btn btn-ghost btn-sm" @click="openDetail(run)">查看详情</button>
              <button class="btn btn-ghost btn-sm danger" @click="doDelete(run)">删除</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <EvalRunDetailDrawer :open="detailOpen" :run="selectedRun" @close="detailOpen = false" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import EvalRunDetailDrawer from '@/components/eval/EvalRunDetailDrawer.vue'
import { listEvalRuns, deleteEvalRun, getEvalRun } from '@/services/eval/evalApi'
import type { EvalRunRead } from '@/services/eval/evalApi'

const loading = ref(false)
const runs = ref<EvalRunRead[]>([])
const detailOpen = ref(false)
const selectedRun = ref<EvalRunRead | null>(null)
let pollTimer: ReturnType<typeof setInterval> | null = null

const fmtTime = (s: string) => s.replace('T', ' ').slice(0, 16)
const statusLabel = (s: string) =>
  ({ pending: '等待中', running: '运行中', done: '已完成', failed: '失败' }[s] ?? s)

const loadRuns = async () => {
  loading.value = true
  try { runs.value = await listEvalRuns() } finally { loading.value = false }
  schedulePolling()
}

const schedulePolling = () => {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
  if (runs.value.some(r => r.status === 'running' || r.status === 'pending')) {
    pollTimer = setInterval(pollRunning, 3000)
  }
}

const pollRunning = async () => {
  const active = runs.value.filter(r => r.status === 'running' || r.status === 'pending')
  if (!active.length) { clearInterval(pollTimer!); pollTimer = null; return }
  const updated = await Promise.all(active.map(r => getEvalRun(r.id)))
  updated.forEach(u => {
    const idx = runs.value.findIndex(r => r.id === u.id)
    if (idx !== -1) runs.value[idx] = u
    if (selectedRun.value?.id === u.id) selectedRun.value = u
  })
  if (!runs.value.some(r => r.status === 'running' || r.status === 'pending')) {
    clearInterval(pollTimer!); pollTimer = null
  }
}

const openDetail = (run: EvalRunRead) => {
  selectedRun.value = run
  detailOpen.value = true
}

const doDelete = async (run: EvalRunRead) => {
  if (!confirm(`确认删除运行「${run.name || `#${run.id}`}」？`)) return
  await deleteEvalRun(run.id)
  runs.value = runs.value.filter(r => r.id !== run.id)
}

onMounted(loadRuns)
onBeforeUnmount(() => { if (pollTimer) clearInterval(pollTimer) })
</script>

<style scoped>
.page-shell { padding: 24px; max-width: 1200px; }
.page-head  { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }

.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th, .data-table td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--c-border, #e5e7eb); white-space: nowrap; }
.data-table th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--c-text-2, #6b7280); }
.name-cell { font-weight: 600; max-width: 180px; overflow: hidden; text-overflow: ellipsis; }
.row-actions { display: flex; gap: 4px; }
.btn.danger { color: #dc2626; }

.status-chip { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.is-pending { background: #f3f4f6; color: #6b7280; }
.is-running { background: #dbeafe; color: #1d4ed8; }
.is-done    { background: #dcfce7; color: #16a34a; }
.is-failed  { background: #fee2e2; color: #dc2626; }

.loading-hint, .empty-hint { text-align: center; padding: 32px; color: #9ca3af; font-size: 13px; }
</style>
