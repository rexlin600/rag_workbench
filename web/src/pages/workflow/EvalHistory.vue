<template>
  <div class="eval-history">
    <div class="eval-header">
      <h1 class="eval-title">评估历史</h1>
      <p class="eval-subtitle">追踪每次迭代后的质量指标变化，支持批次对比（选中两个批次可见雷达图）</p>
    </div>

    <!-- 工具栏 -->
    <div class="eval-toolbar">
      <input
        v-model="filterCollection"
        class="filter-input"
        placeholder="按知识库名称筛选..."
        @input="onFilterChange"
      />
      <button class="btn-refresh" @click="loadData">刷新</button>
      <span v-if="selected.size === 2" class="compare-hint">
        已选 2 个批次 → 查看下方雷达图对比
      </span>
      <span v-else-if="selected.size === 1" class="compare-hint muted">
        再选 1 个批次可进行对比
      </span>
    </div>

    <!-- 趋势折线图 -->
    <div class="card trend-card">
      <div class="card-header">
        <span class="card-title">指标趋势</span>
        <div class="metric-tabs">
          <button
            v-for="m in metricOptions"
            :key="m.key"
            :class="['metric-tab', activeMetric === m.key ? 'active' : '']"
            @click="activeMetric = m.key"
          >{{ m.label }}</button>
        </div>
      </div>
      <div class="chart-area">
        <svg v-if="trendPoints.length >= 2" :viewBox="`0 0 ${CHART_W} ${CHART_H}`" class="trend-svg">
          <!-- Y 轴刻度线 -->
          <line v-for="y in yGridLines" :key="y.val"
            :x1="PADDING_L" :y1="y.py" :x2="CHART_W - PADDING_R" :y2="y.py"
            class="grid-line"
          />
          <text v-for="y in yGridLines" :key="`t${y.val}`"
            :x="PADDING_L - 6" :y="y.py + 4"
            class="axis-label" text-anchor="end"
          >{{ y.val.toFixed(2) }}</text>
          <!-- 折线 -->
          <polyline :points="linePoints" class="trend-line" fill="none" />
          <!-- 数据点 -->
          <circle
            v-for="(p, i) in trendDots"
            :key="i"
            :cx="p.x" :cy="p.y" r="4"
            class="trend-dot"
            @mouseenter="hoveredPoint = p"
            @mouseleave="hoveredPoint = null"
          />
          <!-- X 轴标签 -->
          <text
            v-for="(p, i) in trendDots"
            :key="`xl${i}`"
            :x="p.x" :y="CHART_H - PADDING_B + 16"
            class="axis-label" text-anchor="middle"
          >{{ p.label }}</text>
          <!-- Tooltip -->
          <g v-if="hoveredPoint">
            <rect
              :x="hoveredPoint.x + 8" :y="hoveredPoint.y - 22"
              width="100" height="20" rx="3"
              class="tooltip-bg"
            />
            <text :x="hoveredPoint.x + 12" :y="hoveredPoint.y - 8" class="tooltip-text">
              {{ hoveredPoint.name }}: {{ hoveredPoint.val?.toFixed(3) ?? 'N/A' }}
            </text>
          </g>
        </svg>
        <div v-else class="chart-empty">
          数据不足（至少需要 2 次评估），请先运行 eval_runner --persist 将结果写入数据库
        </div>
      </div>
    </div>

    <!-- 批次列表 -->
    <div class="card">
      <div class="card-header">
        <span class="card-title">评估批次（共 {{ total }} 条）</span>
      </div>
      <div v-if="loading" class="loading">加载中...</div>
      <div v-else-if="runs.length === 0" class="empty">暂无评估记录</div>
      <table v-else class="eval-table">
        <thead>
          <tr>
            <th class="col-check"></th>
            <th>批次名称</th>
            <th>知识库</th>
            <th>LLM</th>
            <th>关键词召回</th>
            <th>命中率</th>
            <th>答案相关性</th>
            <th>忠实度</th>
            <th>延迟(s)</th>
            <th>题数</th>
            <th>时间</th>
            <th class="col-action"></th>
          </tr>
        </thead>
        <tbody>
          <template v-for="run in runs" :key="run.id">
            <tr
              :class="['run-row', selected.has(run.id) ? 'selected' : '']"
              @click="toggleSelect(run.id)"
            >
              <td class="col-check">
                <input type="checkbox" :checked="selected.has(run.id)" @click.stop="toggleSelect(run.id)" />
              </td>
              <td>
                <div class="run-name">{{ run.name }}</div>
                <div v-if="run.notes" class="run-notes">{{ run.notes }}</div>
              </td>
              <td class="mono">{{ run.collection_name }}</td>
              <td class="mono">{{ run.llm_provider }}/{{ run.llm_model }}</td>
              <td>{{ fmt(run.avg_keyword_recall) }}</td>
              <td>{{ fmt(run.avg_context_hit_rate) }}</td>
              <td>{{ fmt(run.avg_answer_relevance) }}</td>
              <td>{{ fmt(run.avg_faithfulness) }}</td>
              <td>{{ run.avg_latency_s.toFixed(2) }}</td>
              <td>{{ run.success_count }}/{{ run.total_questions }}</td>
              <td class="mono date-col">{{ fmtDate(run.created_at) }}</td>
              <td class="col-action">
                <button class="btn-expand" @click.stop="toggleExpand(run.id)">
                  {{ expanded.has(run.id) ? '▲' : '▼' }}
                </button>
                <button class="btn-delete" @click.stop="deleteRun(run.id)">删除</button>
              </td>
            </tr>
            <!-- 展开：逐题结果 -->
            <tr v-if="expanded.has(run.id)" class="detail-row">
              <td colspan="12">
                <div class="detail-panel">
                  <div v-if="!resultMap[run.id]" class="loading">加载题目结果...</div>
                  <table v-else class="result-table">
                    <thead>
                      <tr>
                        <th>题目</th>
                        <th>分类</th>
                        <th>关键词召回</th>
                        <th>命中率</th>
                        <th>答案相关性</th>
                        <th>忠实度</th>
                        <th>上下文精度</th>
                        <th>延迟</th>
                        <th>错误</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="r in resultMap[run.id]" :key="r.id">
                        <td class="q-cell" :title="r.question">{{ truncate(r.question, 40) }}</td>
                        <td>{{ r.category }}</td>
                        <td>{{ fmt(r.keyword_recall) }}</td>
                        <td>{{ fmt(r.context_hit_rate) }}</td>
                        <td>{{ fmt(r.answer_relevance) }}</td>
                        <td>{{ fmt(r.faithfulness) }}</td>
                        <td>{{ fmt(r.context_precision) }}</td>
                        <td>{{ r.latency_s?.toFixed(2) ?? '-' }}s</td>
                        <td class="error-cell">{{ r.error ?? '-' }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
      <!-- 分页 -->
      <div v-if="total > pageSize" class="pagination">
        <button :disabled="page <= 1" @click="page--; loadRuns()">上一页</button>
        <span>第 {{ page }} 页 / 共 {{ Math.ceil(total / pageSize) }} 页</span>
        <button :disabled="page >= Math.ceil(total / pageSize)" @click="page++; loadRuns()">下一页</button>
      </div>
    </div>

    <!-- 雷达图对比（选中两个批次时展示） -->
    <div v-if="compareRuns.length === 2" class="card radar-card">
      <div class="card-header">
        <span class="card-title">批次对比 — 雷达图（五芒星）</span>
      </div>
      <div class="radar-container">
        <svg :viewBox="`0 0 ${RADAR_SIZE} ${RADAR_SIZE}`" class="radar-svg">
          <!-- 网格圈 -->
          <polygon
            v-for="level in [0.2, 0.4, 0.6, 0.8, 1.0]"
            :key="level"
            :points="radarPolygon(level)"
            class="radar-grid"
          />
          <!-- 轴线 -->
          <line
            v-for="(axis, i) in radarAxes"
            :key="i"
            :x1="RADAR_CX" :y1="RADAR_CY"
            :x2="axis.x" :y2="axis.y"
            class="radar-axis"
          />
          <!-- 轴标签 -->
          <text
            v-for="(axis, i) in radarAxes"
            :key="`l${i}`"
            :x="axis.lx" :y="axis.ly"
            class="radar-label"
            text-anchor="middle"
          >{{ axis.label }}</text>
          <!-- 批次 A -->
          <polygon
            :points="radarDataPolygon(compareRuns[0])"
            class="radar-data radar-a"
          />
          <!-- 批次 B -->
          <polygon
            :points="radarDataPolygon(compareRuns[1])"
            class="radar-data radar-b"
          />
          <!-- 图例 -->
          <rect x="10" y="10" width="12" height="12" class="legend-a" />
          <text x="26" y="20" class="legend-text">{{ compareRuns[0].name }}</text>
          <rect x="10" y="28" width="12" height="12" class="legend-b" />
          <text x="26" y="38" class="legend-text">{{ compareRuns[1].name }}</text>
        </svg>

        <!-- 数值 Diff 表格 -->
        <div class="diff-table">
          <table>
            <thead>
              <tr>
                <th>指标</th>
                <th>{{ compareRuns[0].name }}</th>
                <th>{{ compareRuns[1].name }}</th>
                <th>变化 Δ</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in radarMetrics" :key="m.key">
                <td>{{ m.label }}</td>
                <td>{{ fmt(getMetricVal(compareRuns[0], m.key)) }}</td>
                <td>{{ fmt(getMetricVal(compareRuns[1], m.key)) }}</td>
                <td :class="diffClass(getMetricVal(compareRuns[0], m.key), getMetricVal(compareRuns[1], m.key))">
                  {{ diffStr(getMetricVal(compareRuns[0], m.key), getMetricVal(compareRuns[1], m.key)) }}
                </td>
              </tr>
              <tr>
                <td>延迟(s)</td>
                <td>{{ compareRuns[0].avg_latency_s.toFixed(2) }}</td>
                <td>{{ compareRuns[1].avg_latency_s.toFixed(2) }}</td>
                <td :class="diffClass(compareRuns[1].avg_latency_s, compareRuns[0].avg_latency_s)">
                  {{ diffStr(compareRuns[0].avg_latency_s, compareRuns[1].avg_latency_s, true) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { evaluationApi, type EvaluationRunInfo, type EvaluationResultInfo, type EvaluationTrendPoint } from '@/services/evaluationApi'

// ── 常量 ────────────────────────────────────────────────────────────────────
const CHART_W = 800
const CHART_H = 220
const PADDING_L = 50
const PADDING_R = 20
const PADDING_T = 20
const PADDING_B = 30

const RADAR_SIZE = 300
const RADAR_CX = RADAR_SIZE / 2
const RADAR_CY = RADAR_SIZE / 2
const RADAR_R = 110

const metricOptions = [
  { key: 'avg_keyword_recall', label: '关键词召回' },
  { key: 'avg_context_hit_rate', label: '命中率' },
  { key: 'avg_answer_relevance', label: '答案相关性' },
  { key: 'avg_faithfulness', label: '忠实度' },
  { key: 'avg_context_precision', label: '上下文精度' },
  { key: 'avg_latency_s', label: '延迟(s)' },
]

const radarMetrics = [
  { key: 'avg_keyword_recall', label: '关键词召回' },
  { key: 'avg_context_hit_rate', label: '命中率' },
  { key: 'avg_answer_relevance', label: '答案相关性' },
  { key: 'avg_faithfulness', label: '忠实度' },
  { key: 'avg_context_precision', label: '上下文精度' },
]

// ── 状态 ────────────────────────────────────────────────────────────────────
const runs = ref<EvaluationRunInfo[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const filterCollection = ref('')
const filterTimer = ref<ReturnType<typeof setTimeout> | null>(null)

const selected = ref<Set<number>>(new Set())
const expanded = ref<Set<number>>(new Set())
const resultMap = ref<Record<number, EvaluationResultInfo[]>>({})

const trendPoints = ref<EvaluationTrendPoint[]>([])
const activeMetric = ref('avg_keyword_recall')
const hoveredPoint = ref<{ x: number; y: number; val: number | null; name: string; label: string } | null>(null)

// ── 数据加载 ─────────────────────────────────────────────────────────────────
async function loadRuns() {
  loading.value = true
  try {
    const res = await evaluationApi.listRuns({
      page: page.value,
      page_size: pageSize,
      collection_name: filterCollection.value || undefined,
    })
    runs.value = res.data.items
    total.value = res.data.total
  } catch (e) {
    console.error('加载评估批次失败', e)
  } finally {
    loading.value = false
  }
}

async function loadTrend() {
  try {
    const res = await evaluationApi.getTrend({
      collection_name: filterCollection.value || undefined,
      limit: 50,
    })
    trendPoints.value = res.data.points
  } catch (e) {
    console.error('加载趋势数据失败', e)
  }
}

async function loadData() {
  await Promise.all([loadRuns(), loadTrend()])
}

function onFilterChange() {
  if (filterTimer.value) clearTimeout(filterTimer.value)
  filterTimer.value = setTimeout(() => {
    page.value = 1
    loadData()
  }, 400)
}

async function loadResults(runId: number) {
  if (resultMap.value[runId]) return
  try {
    const res = await evaluationApi.getResults(runId, { page_size: 200 })
    resultMap.value[runId] = res.data.items
  } catch (e) {
    console.error('加载逐题结果失败', e)
  }
}

async function deleteRun(id: number) {
  if (!confirm('确认删除该评估批次？')) return
  try {
    await evaluationApi.deleteRun(id)
    selected.value.delete(id)
    expanded.value.delete(id)
    await loadData()
  } catch (e) {
    console.error('删除失败', e)
  }
}

// ── 交互 ─────────────────────────────────────────────────────────────────────
function toggleSelect(id: number) {
  if (selected.value.has(id)) {
    selected.value.delete(id)
  } else {
    if (selected.value.size >= 2) {
      // 替换掉最早选的
      const first = selected.value.values().next().value
      selected.value.delete(first)
    }
    selected.value.add(id)
  }
  selected.value = new Set(selected.value)
}

function toggleExpand(id: number) {
  if (expanded.value.has(id)) {
    expanded.value.delete(id)
  } else {
    expanded.value.add(id)
    loadResults(id)
  }
  expanded.value = new Set(expanded.value)
}

// ── 计算属性：趋势图 ──────────────────────────────────────────────────────────
const trendDots = computed(() => {
  if (trendPoints.value.length === 0) return []
  const vals = trendPoints.value.map(p => (p as any)[activeMetric.value] as number | null)
  const validVals = vals.filter(v => v != null) as number[]
  if (validVals.length === 0) return []

  const minV = Math.min(...validVals)
  const maxV = Math.max(...validVals)
  const range = maxV - minV || 1

  const innerW = CHART_W - PADDING_L - PADDING_R
  const innerH = CHART_H - PADDING_T - PADDING_B
  const n = trendPoints.value.length

  return trendPoints.value.map((p, i) => {
    const val = (p as any)[activeMetric.value] as number | null
    const x = PADDING_L + (i / Math.max(n - 1, 1)) * innerW
    const y = val != null
      ? PADDING_T + innerH - ((val - minV) / range) * innerH
      : PADDING_T + innerH / 2
    const label = p.created_at ? p.created_at.slice(5, 10) : `#${p.id}`
    return { x, y, val, name: p.name, label }
  })
})

const linePoints = computed(() =>
  trendDots.value
    .filter(d => d.val != null)
    .map(d => `${d.x},${d.y}`)
    .join(' ')
)

const yGridLines = computed(() => {
  if (trendDots.value.length === 0) return []
  const vals = trendDots.value.map(d => d.val).filter(v => v != null) as number[]
  if (vals.length === 0) return []
  const minV = Math.min(...vals)
  const maxV = Math.max(...vals)
  const range = maxV - minV || 1
  const innerH = CHART_H - PADDING_T - PADDING_B
  return [0, 0.25, 0.5, 0.75, 1].map(t => {
    const val = minV + t * range
    const py = PADDING_T + innerH - t * innerH
    return { val, py }
  })
})

// ── 计算属性：雷达图 ──────────────────────────────────────────────────────────
const radarAxes = computed(() =>
  radarMetrics.map((m, i) => {
    const angle = (i / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
    const x = RADAR_CX + RADAR_R * Math.cos(angle)
    const y = RADAR_CY + RADAR_R * Math.sin(angle)
    const lx = RADAR_CX + (RADAR_R + 22) * Math.cos(angle)
    const ly = RADAR_CY + (RADAR_R + 22) * Math.sin(angle)
    return { x, y, lx, ly, label: m.label }
  })
)

function radarPolygon(level: number): string {
  return radarMetrics
    .map((_, i) => {
      const angle = (i / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
      const r = RADAR_R * level
      return `${RADAR_CX + r * Math.cos(angle)},${RADAR_CY + r * Math.sin(angle)}`
    })
    .join(' ')
}

function getMetricVal(run: EvaluationRunInfo, key: string): number | null {
  return (run as any)[key] ?? null
}

function radarDataPolygon(run: EvaluationRunInfo): string {
  return radarMetrics
    .map((m, i) => {
      const val = getMetricVal(run, m.key) ?? 0
      const clamped = Math.min(Math.max(val, 0), 1)
      const angle = (i / radarMetrics.length) * 2 * Math.PI - Math.PI / 2
      const r = RADAR_R * clamped
      return `${RADAR_CX + r * Math.cos(angle)},${RADAR_CY + r * Math.sin(angle)}`
    })
    .join(' ')
}

const compareRuns = computed(() => {
  const ids = Array.from(selected.value)
  return runs.value.filter(r => ids.includes(r.id)).slice(0, 2)
})

// ── 格式化工具 ────────────────────────────────────────────────────────────────
function fmt(v: number | null | undefined): string {
  if (v == null) return 'N/A'
  return v.toFixed(3)
}

function fmtDate(d?: string | null): string {
  if (!d) return '-'
  return d.slice(0, 16).replace('T', ' ')
}

function truncate(s: string, n: number): string {
  return s.length > n ? s.slice(0, n) + '…' : s
}

function diffStr(a: number | null, b: number | null, lowerBetter = false): string {
  if (a == null || b == null) return 'N/A'
  const delta = b - a
  const sign = delta >= 0 ? '+' : ''
  return `${sign}${delta.toFixed(3)}`
}

function diffClass(a: number | null, b: number | null, lowerBetter = false): string {
  if (a == null || b == null) return ''
  const delta = b - a
  const positive = lowerBetter ? delta < 0 : delta > 0
  if (Math.abs(delta) < 0.001) return ''
  return positive ? 'diff-pos' : 'diff-neg'
}

onMounted(loadData)
</script>

<style scoped>
.eval-history {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.eval-header { }
.eval-title { font-size: 22px; font-weight: 600; margin: 0 0 4px; }
.eval-subtitle { font-size: 13px; color: #888; margin: 0; }

.eval-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
}
.filter-input {
  padding: 6px 10px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 13px;
  width: 220px;
}
.btn-refresh {
  padding: 6px 14px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font-size: 13px;
}
.btn-refresh:hover { background: #f5f5f5; }
.compare-hint { font-size: 13px; color: #4a90e2; }
.compare-hint.muted { color: #aaa; }

.card {
  background: #fff;
  border: 1px solid #eee;
  border-radius: 10px;
  padding: 16px 20px;
}
.card-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
}
.card-title { font-size: 15px; font-weight: 600; }

/* Trend chart */
.trend-card { }
.metric-tabs { display: flex; gap: 6px; flex-wrap: wrap; }
.metric-tab {
  padding: 3px 10px;
  border: 1px solid #ddd;
  border-radius: 12px;
  background: #fafafa;
  cursor: pointer;
  font-size: 12px;
}
.metric-tab.active {
  background: #4a90e2;
  color: #fff;
  border-color: #4a90e2;
}
.chart-area { width: 100%; }
.trend-svg { width: 100%; height: auto; }
.grid-line { stroke: #f0f0f0; stroke-width: 1; }
.axis-label { font-size: 11px; fill: #aaa; }
.trend-line { stroke: #4a90e2; stroke-width: 2; }
.trend-dot { fill: #4a90e2; cursor: pointer; }
.trend-dot:hover { fill: #2171c7; r: 6; }
.tooltip-bg { fill: #333; opacity: 0.85; }
.tooltip-text { font-size: 11px; fill: #fff; }
.chart-empty {
  text-align: center;
  padding: 40px;
  color: #aaa;
  font-size: 13px;
}

/* Table */
.eval-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.eval-table th {
  text-align: left;
  padding: 8px 10px;
  border-bottom: 2px solid #eee;
  color: #666;
  font-weight: 500;
  white-space: nowrap;
}
.eval-table td {
  padding: 8px 10px;
  border-bottom: 1px solid #f5f5f5;
  vertical-align: middle;
}
.run-row { cursor: pointer; }
.run-row:hover { background: #f9f9f9; }
.run-row.selected { background: #eef5ff; }
.col-check { width: 36px; }
.col-action { width: 100px; white-space: nowrap; }
.run-name { font-weight: 500; }
.run-notes { font-size: 11px; color: #aaa; margin-top: 2px; }
.mono { font-family: monospace; font-size: 12px; }
.date-col { font-size: 12px; color: #888; }
.btn-expand {
  padding: 2px 8px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: #fff;
  cursor: pointer;
  font-size: 11px;
  margin-right: 6px;
}
.btn-delete {
  padding: 2px 8px;
  border: 1px solid #fca5a5;
  border-radius: 4px;
  background: #fff5f5;
  color: #dc2626;
  cursor: pointer;
  font-size: 11px;
}
.btn-delete:hover { background: #fee2e2; }

/* Detail panel */
.detail-row > td { padding: 0; background: #fafafa; }
.detail-panel { padding: 12px 20px; }
.result-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.result-table th {
  padding: 6px 8px;
  border-bottom: 1px solid #eee;
  color: #888;
  text-align: left;
}
.result-table td {
  padding: 5px 8px;
  border-bottom: 1px solid #f5f5f5;
}
.q-cell { max-width: 200px; }
.error-cell { color: #dc2626; font-size: 11px; }

.loading { padding: 20px; text-align: center; color: #aaa; }
.empty { padding: 40px; text-align: center; color: #aaa; }

/* Pagination */
.pagination {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 0 0;
  justify-content: flex-end;
  font-size: 13px;
}
.pagination button {
  padding: 4px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}
.pagination button:disabled { opacity: 0.4; cursor: not-allowed; }

/* Radar */
.radar-card { }
.radar-container {
  display: flex;
  align-items: flex-start;
  gap: 32px;
  flex-wrap: wrap;
}
.radar-svg { width: 300px; height: 300px; flex-shrink: 0; }
.radar-grid {
  fill: none;
  stroke: #e5e7eb;
  stroke-width: 1;
}
.radar-axis { stroke: #d1d5db; stroke-width: 1; }
.radar-label { font-size: 11px; fill: #555; }
.radar-data { stroke-width: 2; opacity: 0.7; }
.radar-a { fill: rgba(74, 144, 226, 0.25); stroke: #4a90e2; }
.radar-b { fill: rgba(16, 185, 129, 0.25); stroke: #10b981; }
.legend-a { fill: rgba(74, 144, 226, 0.7); }
.legend-b { fill: rgba(16, 185, 129, 0.7); }
.legend-text { font-size: 11px; fill: #555; }

/* Diff table */
.diff-table { flex: 1; }
.diff-table table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.diff-table th {
  padding: 8px 12px;
  border-bottom: 2px solid #eee;
  text-align: left;
  color: #666;
  font-weight: 500;
}
.diff-table td {
  padding: 7px 12px;
  border-bottom: 1px solid #f5f5f5;
}
.diff-pos { color: #16a34a; font-weight: 600; }
.diff-neg { color: #dc2626; font-weight: 600; }
</style>
