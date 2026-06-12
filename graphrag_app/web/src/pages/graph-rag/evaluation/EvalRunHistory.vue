<template>
  <div class="page-shell">
    <!-- Head -->
    <div class="page-head">
      <div class="t-page-title">RAGAS 离线评测</div>
      <div style="display:flex;gap:8px">
        <button class="btn btn-ghost btn-sm" @click="configOpen = true">评测配置</button>
        <button class="btn btn-primary btn-sm" @click="createOpen = true">+ 发起评测</button>
      </div>
    </div>

    <!-- Charts (only when ≥ 1 completed run) -->
    <div v-if="doneRuns.length" class="charts-row">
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
          :title="`最近运行：${latestRun?.name || `#${latestRun?.id}`}`"
          :values="radarValues"
        />
      </div>
    </div>

    <!-- Run table -->
    <div class="t-eyebrow section-title">运行记录</div>
    <div v-if="loading" class="loading-hint">加载中...</div>
    <div v-else-if="!runs.length" class="empty-hint">暂无运行记录，点击「发起评测」开始</div>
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
          <td><span :class="['status-chip', `is-${run.status}`]">{{ statusLabel(run.status) }}</span></td>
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
              <button class="btn btn-ghost btn-sm" @click="openDetail(run)">详情</button>
              <button class="btn btn-ghost btn-sm danger" @click="doDelete(run)">删除</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- Detail drawer -->
    <EvalRunDetailDrawer :open="detailOpen" :run="selectedRun" @close="detailOpen = false" />

    <!-- Create run modal -->
    <Teleport to="body">
      <div v-if="createOpen" class="modal-mask" @click.self="createOpen = false">
        <div class="modal-box">
          <div class="modal-head">
            <span class="t-section" style="margin:0">发起评测</span>
            <button class="btn btn-ghost btn-sm" @click="createOpen = false"><X :size="16" /></button>
          </div>
          <div class="stack-4" style="padding:16px">
            <label class="stack-3">
              <span class="t-eyebrow">评测数据集</span>
              <select v-model="createForm.eval_set_id" class="input">
                <option :value="0" disabled>请选择数据集</option>
                <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}（{{ s.item_count }} 题）</option>
              </select>
            </label>
            <label class="stack-3">
              <span class="t-eyebrow">运行名称（可选）</span>
              <input v-model="createForm.name" class="input" placeholder="留空自动生成" />
            </label>
            <div v-if="createError" class="profile-feedback is-error">{{ createError }}</div>
            <div style="display:flex;justify-content:flex-end;gap:8px">
              <button class="btn btn-ghost btn-sm" @click="createOpen = false">取消</button>
              <button class="btn btn-primary btn-sm" :disabled="creating" @click="doCreate">
                {{ creating ? '提交中...' : '发起' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Config modal -->
    <Teleport to="body">
      <div v-if="configOpen" class="modal-mask" @click.self="configOpen = false">
        <div class="modal-box">
          <div class="modal-head">
            <span class="t-section" style="margin:0">评测配置</span>
            <button class="btn btn-ghost btn-sm" @click="configOpen = false"><X :size="16" /></button>
          </div>
          <div class="stack-4" style="padding:16px">
            <label class="stack-3">
              <span class="t-eyebrow">Judge LLM</span>
              <select v-model="configForm.llm_config_id" class="input">
                <option :value="0" disabled>请选择 LLM</option>
                <option v-for="llm in llmList" :key="llm.id" :value="llm.id">
                  {{ llm.model_display_name || llm.model_name }}
                </option>
              </select>
            </label>
            <label class="stack-3">
              <span class="t-eyebrow">Embedding 模型（用于 Answer Relevancy）</span>
              <select v-model="configForm.embedding_config_id" class="input">
                <option :value="null">不使用</option>
                <option v-for="emb in embList" :key="emb.id" :value="emb.id">
                  {{ emb.model_display_name || emb.model_name }}
                </option>
              </select>
            </label>
            <label class="stack-3">
              <span class="t-eyebrow">Embedding 维度</span>
              <input v-model.number="configForm.embedding_dimension" class="input" type="number" min="64" max="4096" />
            </label>
            <div v-if="configError" class="profile-feedback is-error">{{ configError }}</div>
            <div v-else-if="configSuccess" class="profile-feedback is-success">{{ configSuccess }}</div>
            <div style="display:flex;justify-content:flex-end;gap:8px">
              <button class="btn btn-ghost btn-sm" @click="configOpen = false">关闭</button>
              <button class="btn btn-primary btn-sm" :disabled="savingConfig" @click="saveConfig">
                {{ savingConfig ? '保存中...' : '保存' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { X } from 'lucide-vue-next'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import MetricLineChart from '@/components/eval/MetricLineChart.vue'
import MetricRadarChart from '@/components/eval/MetricRadarChart.vue'
import EvalRunDetailDrawer from '@/components/eval/EvalRunDetailDrawer.vue'
import {
  listEvalRuns, createEvalRun, deleteEvalRun, getEvalRun,
  listEvalSets, getEvalConfig, upsertEvalConfig,
} from '@/services/eval/evalApi'
import type { EvalRunRead, EvalSetRead } from '@/services/eval/evalApi'
import { getLLMConfigs } from '@/services/configuration/llmConfigApi'
import { getEmbeddingModels } from '@/services/configuration/embeddingModelApi'
import type { LLMConfig } from '@/services/configuration/llmConfigApi'
import type { EmbeddingModel } from '@/services/configuration/embeddingModelApi'

const METRIC_KEYS = [
  'avg_faithfulness', 'avg_answer_relevancy',
  'avg_context_precision', 'avg_context_recall', 'avg_answer_correctness',
] as const
const METRIC_LABELS = ['Faithfulness', 'Answer Relevancy', 'Context Precision', 'Context Recall', 'Answer Correctness']
const METRIC_COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#3b82f6']

const loading = ref(false)
const runs = ref<EvalRunRead[]>([])
const detailOpen = ref(false)
const selectedRun = ref<EvalRunRead | null>(null)
let pollTimer: ReturnType<typeof setInterval> | null = null

// ─── Computed ─────────────────────────────────────────────────────────────
const doneRuns = computed(() =>
  [...runs.value].filter(r => r.status === 'done').sort((a, b) => a.id - b.id)
)
const latestRun = computed(() => doneRuns.value[doneRuns.value.length - 1] ?? null)

const trendLabels = computed(() => doneRuns.value.map(r => r.name || `#${r.id}`))
const trendDatasets = computed(() =>
  METRIC_KEYS.map((key, i) => ({
    label: METRIC_LABELS[i],
    data: doneRuns.value.map(r => r[key]),
    color: METRIC_COLORS[i],
  }))
)
const radarValues = computed(() =>
  METRIC_KEYS.map(k => latestRun.value?.[k] ?? null)
)

// ─── Helpers ──────────────────────────────────────────────────────────────
const fmtTime = (s: string) => s.replace('T', ' ').slice(0, 16)
const statusLabel = (s: string) =>
  ({ pending: '等待中', running: '运行中', done: '已完成', failed: '失败' }[s] ?? s)

// ─── Load & Poll ──────────────────────────────────────────────────────────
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

// ─── Run actions ──────────────────────────────────────────────────────────
const openDetail = (run: EvalRunRead) => { selectedRun.value = run; detailOpen.value = true }

const doDelete = async (run: EvalRunRead) => {
  if (!confirm(`确认删除运行「${run.name || `#${run.id}`}」？`)) return
  await deleteEvalRun(run.id)
  runs.value = runs.value.filter(r => r.id !== run.id)
}

// ─── Create run modal ─────────────────────────────────────────────────────
const createOpen = ref(false)
const creating = ref(false)
const createError = ref('')
const evalSets = ref<EvalSetRead[]>([])
const createForm = ref({ eval_set_id: 0, name: '' })

const doCreate = async () => {
  createError.value = ''
  if (!createForm.value.eval_set_id) { createError.value = '请选择数据集'; return }
  creating.value = true
  try {
    const run = await createEvalRun({
      eval_set_id: createForm.value.eval_set_id,
      name: createForm.value.name || null,
    })
    runs.value.unshift(run)
    createOpen.value = false
    createForm.value = { eval_set_id: 0, name: '' }
    schedulePolling()
  } catch (e: any) {
    createError.value = e?.response?.data?.detail || '创建失败'
  } finally {
    creating.value = false
  }
}

// ─── Config modal ─────────────────────────────────────────────────────────
const configOpen = ref(false)
const savingConfig = ref(false)
const configError = ref('')
const configSuccess = ref('')
const llmList = ref<LLMConfig[]>([])
const embList = ref<EmbeddingModel[]>([])
const configForm = ref({ llm_config_id: 0, embedding_config_id: null as number | null, embedding_dimension: 1024 })

const saveConfig = async () => {
  configError.value = ''
  configSuccess.value = ''
  if (!configForm.value.llm_config_id) { configError.value = '请选择 Judge LLM'; return }
  savingConfig.value = true
  try {
    await upsertEvalConfig(configForm.value)
    configSuccess.value = '保存成功'
  } catch (e: any) {
    configError.value = e?.response?.data?.detail || '保存失败'
  } finally {
    savingConfig.value = false
  }
}

onMounted(async () => {
  loadRuns()
  const [sets, llmResp, embResp, evalCfg] = await Promise.all([
    listEvalSets(),
    getLLMConfigs(1, 200),
    getEmbeddingModels(1, 200),
    getEvalConfig(),
  ])
  evalSets.value = sets
  llmList.value = llmResp.data.items
  embList.value = embResp.data.items
  if (evalCfg) {
    configForm.value = {
      llm_config_id: evalCfg.llm_config_id,
      embedding_config_id: evalCfg.embedding_config_id,
      embedding_dimension: evalCfg.embedding_dimension,
    }
  }
})

onBeforeUnmount(() => { if (pollTimer) clearInterval(pollTimer) })
</script>

<style scoped>
.page-shell { padding: 24px; max-width: 1300px; }
.page-head  { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }

.charts-row { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 24px; }
.chart-card { padding: 16px; border: 1px solid var(--c-border, #e5e7eb); border-radius: 10px; height: 260px; }

.section-title { margin-bottom: 8px; }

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

.modal-mask { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: flex; align-items: center; justify-content: center; z-index: 200; }
.modal-box  { background: var(--c-surface-1, #fff); border-radius: 12px; width: min(480px, 94vw); box-shadow: 0 20px 60px rgba(0,0,0,.15); }
.modal-head { display: flex; align-items: center; justify-content: space-between; padding: 16px 16px 0; }
</style>
