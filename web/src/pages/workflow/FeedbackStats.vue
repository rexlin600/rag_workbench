<template>
  <div class="feedback-stats">
    <div class="page-header">
      <div>
        <h1 class="page-title">用户反馈分析</h1>
        <p class="page-sub">基于用户点赞/点踩的真实满意度统计，与自动化评估指标形成双轨对比</p>
      </div>
      <div class="filter-bar">
        <input v-model="startDate" type="date" class="input-sm" @change="loadStats" />
        <span class="sep">—</span>
        <input v-model="endDate" type="date" class="input-sm" @change="loadStats" />
        <button class="btn btn-sm btn-accent-soft" @click="clearFilter">重置</button>
      </div>
    </div>

    <!-- 概览卡片 -->
    <div class="stat-grid" v-if="stats">
      <div class="stat-card">
        <div class="stat-label">总回答数</div>
        <div class="stat-value">{{ stats.total_messages.toLocaleString() }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">已评分</div>
        <div class="stat-value">{{ stats.rated_messages.toLocaleString() }}</div>
        <div class="stat-sub">{{ ratedPct }}% 回答率</div>
      </div>
      <div class="stat-card positive">
        <div class="stat-label">👍 点赞</div>
        <div class="stat-value">{{ stats.thumb_up_count.toLocaleString() }}</div>
      </div>
      <div class="stat-card negative">
        <div class="stat-label">👎 点踩</div>
        <div class="stat-value">{{ stats.thumb_down_count.toLocaleString() }}</div>
      </div>
      <div class="stat-card highlight">
        <div class="stat-label">用户满意度</div>
        <div class="stat-value large">{{ satisfactionDisplay }}</div>
        <div class="stat-sub">点赞 / 已评分</div>
      </div>
    </div>

    <div v-if="loading" class="empty">加载中...</div>
    <div v-else-if="error" class="error-box">{{ error }}</div>

    <!-- 满意度进度条 -->
    <div v-if="stats && stats.rated_messages > 0" class="card">
      <div class="card-title">满意度分布</div>
      <div class="bar-wrap">
        <div class="bar-fill positive-bar" :style="{ width: upPct + '%' }">
          <span v-if="upPct > 8" class="bar-label">👍 {{ upPct }}%</span>
        </div>
        <div class="bar-fill negative-bar" :style="{ width: downPct + '%' }">
          <span v-if="downPct > 8" class="bar-label">👎 {{ downPct }}%</span>
        </div>
      </div>
      <div class="bar-legend">
        <span class="legend-dot positive-dot"></span> 点赞 {{ stats.thumb_up_count }} 条
        <span class="legend-dot negative-dot" style="margin-left: 16px;"></span> 点踩 {{ stats.thumb_down_count }} 条
        <span style="margin-left: 16px; color: #aaa;">未评分 {{ stats.total_messages - stats.rated_messages }} 条</span>
      </div>
    </div>

    <!-- 说明 -->
    <div class="card info-card">
      <div class="card-title">关于此指标</div>
      <ul class="info-list">
        <li>数据来源：用户在「知识问答」页面对每条 AI 回答的点赞/点踩操作（实时写入数据库）</li>
        <li>满意度 = 点赞数 ÷ 已评分数（仅统计有过评分的回答）</li>
        <li>可与「评估历史」中的自动化指标（关键词召回、答案相关性等）对比参考</li>
        <li>用户未评分的回答不参与计算，建议引导用户积极反馈以提高数据置信度</li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import api from '@/services/axios'

interface FeedbackStats {
  total_messages: number
  rated_messages: number
  thumb_up_count: number
  thumb_down_count: number
  satisfaction_rate: number | null
}

const stats = ref<FeedbackStats | null>(null)
const loading = ref(false)
const error = ref('')
const startDate = ref('')
const endDate = ref('')

async function loadStats() {
  loading.value = true
  error.value = ''
  try {
    const params: Record<string, string> = {}
    if (startDate.value) params.start_date = startDate.value
    if (endDate.value) params.end_date = endDate.value + 'T23:59:59'
    stats.value = await api.get('/api/v1/evaluations/feedback-stats', { params })
  } catch (e: any) {
    error.value = e?.response?.data?.detail || '加载失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

function clearFilter() {
  startDate.value = ''
  endDate.value = ''
  loadStats()
}

const ratedPct = computed(() => {
  if (!stats.value || stats.value.total_messages === 0) return '0.0'
  return ((stats.value.rated_messages / stats.value.total_messages) * 100).toFixed(1)
})

const satisfactionDisplay = computed(() => {
  if (!stats.value) return '-'
  if (stats.value.satisfaction_rate == null) return '暂无数据'
  return (stats.value.satisfaction_rate * 100).toFixed(1) + '%'
})

const upPct = computed(() => {
  if (!stats.value || stats.value.rated_messages === 0) return 0
  return Math.round((stats.value.thumb_up_count / stats.value.rated_messages) * 100)
})

const downPct = computed(() => {
  if (!stats.value || stats.value.rated_messages === 0) return 0
  return Math.round((stats.value.thumb_down_count / stats.value.rated_messages) * 100)
})

onMounted(loadStats)
</script>

<style scoped>
.feedback-stats {
  --surface: #ffffff;
  --surface-muted: #f7f7f5;
  --surface-soft: #fbfbfa;
  --border: #dfdfd8;
  --border-strong: #171717;
  --text: #111111;
  --text-muted: #5e5e56;
  --shadow: 0 18px 48px rgba(0, 0, 0, 0.06);
  max-width: 980px;
  margin: 0 auto;
  padding: 28px 24px 40px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 22px 24px;
  border: 1px solid var(--border-strong);
  border-radius: 24px;
  background:
    radial-gradient(circle at top right, rgba(0, 0, 0, 0.05), transparent 28%),
    linear-gradient(180deg, #ffffff 0%, #f7f7f5 100%);
  box-shadow: var(--shadow);
}
.page-title { font-size: 28px; font-weight: 700; letter-spacing: -0.03em; margin: 0 0 4px; color: var(--text); }
.page-sub { font-size: 14px; line-height: 1.6; color: var(--text-muted); margin: 0; }

.filter-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.input-sm { padding: 10px 12px; border: 1px solid var(--border); border-radius: 12px; font-size: 12px; background: var(--surface-soft); color: var(--text); }
.input-sm:focus { outline: none; border-color: var(--border-strong); background: var(--surface); box-shadow: 0 0 0 3px rgba(17, 17, 17, 0.08); }
.sep { color: var(--text-muted); }
.btn { padding: 10px 12px; border: 1px solid var(--border); border-radius: 12px; background: #fff; cursor: pointer; font-size: 12px; font-weight: 600; color: var(--text); }
.btn-sm { padding: 8px 10px; font-size: 12px; }
.btn:hover { border-color: var(--border-strong); }
.btn-accent-soft {
  min-height: 40px;
  padding: 10px 14px;
  border-color: #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.btn-accent-soft:hover {
  border-color: #93c5fd;
  background: #dbeafe;
  color: #1d4ed8;
}

.stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 14px; }
.stat-card { background: #fff; border: 1px solid var(--border); border-radius: 20px; padding: 18px; box-shadow: var(--shadow); }
.stat-card.positive { border-color: #bbf7d0; background: linear-gradient(180deg, #ffffff 0%, #f0fdf4 100%); }
.stat-card.negative { border-color: #fecaca; background: linear-gradient(180deg, #ffffff 0%, #fef2f2 100%); }
.stat-card.highlight { border-color: #bfdbfe; background: linear-gradient(180deg, #ffffff 0%, #eff6ff 100%); }
.stat-label { font-size: 12px; color: var(--text-muted); margin-bottom: 6px; }
.stat-value { font-size: 28px; font-weight: 700; color: var(--text); }
.stat-value.large { font-size: 36px; color: #1d4ed8; }
.stat-sub { font-size: 11px; color: #808078; margin-top: 4px; }

.card { background: #fff; border: 1px solid var(--border); border-radius: 22px; padding: 18px 20px; box-shadow: var(--shadow); }
.card-title { font-size: 15px; font-weight: 700; margin-bottom: 14px; color: var(--text); }

.bar-wrap { display: flex; height: 36px; border-radius: 999px; overflow: hidden; background: #f0f0ea; }
.bar-fill { display: flex; align-items: center; transition: width .4s ease; }
.positive-bar { background: linear-gradient(90deg, #22c55e 0%, #4ade80 100%); }
.negative-bar { background: linear-gradient(90deg, #f87171 0%, #ef4444 100%); }
.bar-label { font-size: 12px; font-weight: 700; color: #fff; padding: 0 10px; white-space: nowrap; }

.bar-legend { margin-top: 10px; font-size: 12px; color: #4f4f48; display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.legend-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 5px; }
.positive-dot { background: #22c55e; }
.negative-dot { background: #ef4444; }

.info-card { background: linear-gradient(180deg, #ffffff 0%, #fafaf8 100%); }
.info-list { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 8px; font-size: 13px; color: #4f4f48; line-height: 1.7; }

.empty { padding: 40px 20px; text-align: center; color: var(--text-muted); font-size: 13px; }
.error-box { padding: 12px 16px; background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; border-radius: 16px; font-size: 13px; }

@media (max-width: 760px) {
  .feedback-stats { padding: 22px 16px 32px; }
  .page-header,
  .card,
  .stat-card { border-radius: 18px; }
}
</style>
