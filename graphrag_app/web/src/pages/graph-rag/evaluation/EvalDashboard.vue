<template>
  <div class="page-shell">
    <div class="page-head">
      <div class="t-page-title">评测仪表盘</div>
      <div style="display:flex;align-items:center;gap:10px">
        <select v-model="days" class="input" style="width:110px" @change="reload">
          <option :value="7">近 7 天</option>
          <option :value="14">近 14 天</option>
          <option :value="30">近 30 天</option>
        </select>
        <button class="btn btn-ghost btn-sm" :disabled="loading" @click="reload">刷新</button>
      </div>
    </div>

    <!-- Tabs -->
    <div class="tabs">
      <button
        v-for="t in tabs"
        :key="t.key"
        :class="['tab', activeTab === t.key ? 'is-active' : '']"
        @click="activeTab = t.key"
      >{{ t.label }}</button>
    </div>

    <!-- Tab: 运营指标 -->
    <div v-show="activeTab === 'ops'" class="tab-body">
      <div v-if="loadingOps" class="loading-hint">加载中...</div>
      <template v-else>
        <!-- KPI cards -->
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">P50 延迟</div>
            <div class="kpi-value">{{ fmt(opsSummary?.p50_latency_ms, 0, 'ms') }}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">P95 延迟</div>
            <div class="kpi-value">{{ fmt(opsSummary?.p95_latency_ms, 0, 'ms') }}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">总消息数</div>
            <div class="kpi-value">{{ opsSummary?.total_messages ?? '—' }}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">平均 Token 用量</div>
            <div class="kpi-value">{{ fmt(opsSummary?.avg_tokens_used, 0) }}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Fallback 率</div>
            <div class="kpi-value">{{ fmtPct(opsSummary?.fallback_rate) }}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">正向反馈率</div>
            <div class="kpi-value">{{ fmtPct(opsSummary?.positive_feedback_rate) }}</div>
          </div>
        </div>

        <!-- Charts -->
        <div class="chart-row">
          <div class="chart-card">
            <MetricLineChart
              title="每日延迟趋势（ms）"
              :labels="trendLabels"
              :datasets="latencyDatasets"
              :y-max="maxLatency"
            />
          </div>
          <div class="chart-card">
            <MetricLineChart
              title="每日消息量"
              :labels="trendLabels"
              :datasets="msgDatasets"
              :y-max="maxMsg"
            />
          </div>
        </div>
      </template>
    </div>

    <!-- Tab: 在线评测 -->
    <div v-show="activeTab === 'online'" class="tab-body">
      <div v-if="loadingOnline" class="loading-hint">加载中...</div>
      <template v-else>
        <!-- Summary cards -->
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">平均 Faithfulness</div>
            <div class="kpi-value"><MetricScoreCell :value="onlineSummary?.avg_faithfulness" /></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">平均 Answer Relevancy</div>
            <div class="kpi-value"><MetricScoreCell :value="onlineSummary?.avg_answer_relevancy" /></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">平均 Context Precision</div>
            <div class="kpi-value"><MetricScoreCell :value="onlineSummary?.avg_context_precision_wo_ref" /></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">已打分条数</div>
            <div class="kpi-value">{{ onlineSummary?.scored_count ?? '—' }}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">打分失败数</div>
            <div class="kpi-value">{{ onlineSummary?.error_count ?? '—' }}</div>
          </div>
        </div>

        <!-- RAGAS trend chart -->
        <div class="chart-card" style="margin-top:16px">
          <MetricLineChart
            title="RAGAS 指标趋势"
            :labels="trendLabels"
            :datasets="ragasDatasets"
            :y-max="1"
          />
        </div>

        <!-- Recent records -->
        <div class="t-eyebrow" style="margin-top:20px;margin-bottom:8px">最近打分记录</div>
        <div v-if="loadingRecent" class="loading-hint">加载中...</div>
        <table v-else-if="recentItems.length" class="data-table">
          <thead>
            <tr>
              <th>时间</th>
              <th>消息 ID</th>
              <th>Faithfulness</th>
              <th>Answer Relevancy</th>
              <th>Context Precision</th>
              <th>耗时(ms)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in recentItems" :key="item.id">
              <td>{{ fmtTime(item.created_at) }}</td>
              <td>{{ item.message_id }}</td>
              <td><MetricScoreCell :value="item.faithfulness" /></td>
              <td><MetricScoreCell :value="item.answer_relevancy" /></td>
              <td><MetricScoreCell :value="item.context_precision_wo_ref" /></td>
              <td>{{ item.eval_latency_ms ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty-hint">暂无打分记录</div>
      </template>
    </div>

    <!-- Tab: 评测配置 -->
    <div v-show="activeTab === 'config'" class="tab-body">
      <div class="config-form">
        <div class="t-section">评估引擎配置</div>
        <div class="stack-4">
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
            <span class="t-eyebrow">Embedding 模型（用于 AnswerRelevancy）</span>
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
          <label class="stack-3">
            <span class="t-eyebrow">在线采样率（0.0 ~ 1.0）</span>
            <div style="display:flex;align-items:center;gap:10px">
              <input v-model.number="configForm.sampling_rate" type="range" min="0" max="1" step="0.05" style="flex:1" />
              <span class="t-body" style="min-width:40px">{{ (configForm.sampling_rate * 100).toFixed(0) }}%</span>
            </div>
          </label>
          <label class="stack-3">
            <span class="t-eyebrow">日 Token 预算（0 = 不限）</span>
            <input v-model.number="configForm.daily_token_budget" class="input" type="number" min="0" />
          </label>
          <label class="stack-3">
            <span class="t-eyebrow">启用在线评测</span>
            <label class="toggle-label">
              <input v-model="configForm.is_active" type="checkbox" />
              <span>{{ configForm.is_active ? '已启用' : '已停用' }}</span>
            </label>
          </label>
          <div v-if="configError" class="profile-feedback is-error">{{ configError }}</div>
          <div v-else-if="configSuccess" class="profile-feedback is-success">{{ configSuccess }}</div>
          <div style="display:flex;gap:8px">
            <button class="btn btn-primary" :disabled="savingConfig" @click="saveConfig">
              {{ savingConfig ? '保存中...' : '保存配置' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import MetricLineChart from '@/components/eval/MetricLineChart.vue'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import {
  getOperationalSummary,
  getOperationalTrends,
  getOnlineMetricsSummary,
  getOnlineMetrics,
  getEvalConfig,
  upsertEvalConfig,
} from '@/services/eval/evalApi'
import type { OperationalSummary, DailyTrendItem, OnlineMetricsSummary, OnlineEvalMetricRead } from '@/services/eval/evalApi'
import { getLLMConfigs } from '@/services/configuration/llmConfigApi'
import { getEmbeddingModels } from '@/services/configuration/embeddingModelApi'
import type { LLMConfig } from '@/services/configuration/llmConfigApi'
import type { EmbeddingModel } from '@/services/configuration/embeddingModelApi'

const tabs = [
  { key: 'ops', label: '运营指标' },
  { key: 'online', label: '在线评测' },
  { key: 'config', label: '评测配置' },
]
const activeTab = ref('ops')
const days = ref(7)
const loading = computed(() => loadingOps.value || loadingOnline.value)

// ─── Operational ─────────────────────────────────────────────────────────────
const loadingOps = ref(false)
const opsSummary = ref<OperationalSummary | null>(null)
const trends = ref<DailyTrendItem[]>([])

const trendLabels = computed(() => trends.value.map(d => d.date.slice(5)))
const latencyDatasets = computed(() => [
  { label: 'P50 延迟(ms)', data: trends.value.map(d => d.avg_latency_ms), color: '#6366f1' },
])
const msgDatasets = computed(() => [
  { label: '消息量', data: trends.value.map(d => d.message_count), color: '#10b981' },
])
const maxLatency = computed(() => {
  const vals = trends.value.map(d => d.avg_latency_ms).filter(v => v !== null) as number[]
  return vals.length ? Math.ceil(Math.max(...vals) * 1.2) : 10000
})
const maxMsg = computed(() => {
  const vals = trends.value.map(d => d.message_count)
  return vals.length ? Math.ceil(Math.max(...vals) * 1.2) : 10
})

// ─── Online eval ─────────────────────────────────────────────────────────────
const loadingOnline = ref(false)
const loadingRecent = ref(false)
const onlineSummary = ref<OnlineMetricsSummary | null>(null)
const recentItems = ref<OnlineEvalMetricRead[]>([])

const ragasDatasets = computed(() => [
  { label: 'Faithfulness', data: trends.value.map(d => d.avg_faithfulness), color: '#6366f1' },
  { label: 'Answer Relevancy', data: trends.value.map(d => d.avg_answer_relevancy), color: '#10b981' },
  { label: 'Context Precision', data: trends.value.map(d => d.avg_context_precision), color: '#f59e0b' },
])

// ─── Config tab ──────────────────────────────────────────────────────────────
const llmList = ref<LLMConfig[]>([])
const embList = ref<EmbeddingModel[]>([])
const configForm = ref({
  llm_config_id: 0,
  embedding_config_id: null as number | null,
  embedding_dimension: 1024,
  sampling_rate: 1.0,
  daily_token_budget: 0,
  is_active: true,
})
const savingConfig = ref(false)
const configError = ref('')
const configSuccess = ref('')

const fmt = (v: number | null | undefined, decimals = 0, unit = '') => {
  if (v === null || v === undefined) return '—'
  const n = v.toFixed(decimals)
  return unit ? `${n} ${unit}` : n
}
const fmtPct = (v: number | null | undefined) => {
  if (v === null || v === undefined) return '—'
  return `${(v * 100).toFixed(1)}%`
}
const fmtTime = (s: string) => s.replace('T', ' ').slice(0, 16)

const reload = async () => {
  loadingOps.value = true
  loadingOnline.value = true
  loadingRecent.value = true
  try {
    const [opsSum, trendData, onlineSum, recent] = await Promise.all([
      getOperationalSummary(days.value),
      getOperationalTrends(days.value),
      getOnlineMetricsSummary(days.value),
      getOnlineMetrics({ page: 1, page_size: 20 }),
    ])
    opsSummary.value = opsSum
    trends.value = trendData
    onlineSummary.value = onlineSum
    recentItems.value = recent.items
  } finally {
    loadingOps.value = false
    loadingOnline.value = false
    loadingRecent.value = false
  }
}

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
  reload()
  const [llmResp, embResp, evalCfg] = await Promise.all([
    getLLMConfigs(1, 200),
    getEmbeddingModels(1, 200),
    getEvalConfig(),
  ])
  llmList.value = llmResp.data.items
  embList.value = embResp.data.items
  if (evalCfg) {
    configForm.value = {
      llm_config_id: evalCfg.llm_config_id,
      embedding_config_id: evalCfg.embedding_config_id,
      embedding_dimension: evalCfg.embedding_dimension,
      sampling_rate: evalCfg.sampling_rate,
      daily_token_budget: evalCfg.daily_token_budget,
      is_active: evalCfg.is_active,
    }
  }
})
</script>

<style scoped>
.page-shell { padding: 24px; max-width: 1100px; }
.page-head  { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
.tabs       { display: flex; gap: 2px; border-bottom: 1px solid var(--c-border, #e5e7eb); margin-bottom: 20px; }
.tab        { padding: 8px 16px; font-size: 13px; font-weight: 500; color: var(--c-text-2, #6b7280); border-bottom: 2px solid transparent; cursor: pointer; background: none; border-top: none; border-left: none; border-right: none; }
.tab:hover  { color: var(--c-text-1, #111); }
.tab.is-active { color: var(--c-accent, #6366f1); border-bottom-color: var(--c-accent, #6366f1); }

.kpi-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; margin-bottom: 20px; }
.kpi-card { padding: 14px; border: 1px solid var(--c-border, #e5e7eb); border-radius: 10px; }
.kpi-label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: var(--c-text-2, #6b7280); margin-bottom: 6px; }
.kpi-value { font-size: 20px; font-weight: 700; }

.chart-row  { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.chart-card { padding: 16px; border: 1px solid var(--c-border, #e5e7eb); border-radius: 10px; height: 260px; }

.config-form { max-width: 520px; }
.toggle-label { display: flex; align-items: center; gap: 8px; cursor: pointer; }

.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th, .data-table td { padding: 8px 12px; text-align: left; border-bottom: 1px solid var(--c-border, #e5e7eb); }
.data-table th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--c-text-2, #6b7280); }

.loading-hint, .empty-hint { text-align: center; padding: 32px; color: #9ca3af; font-size: 13px; }
</style>
