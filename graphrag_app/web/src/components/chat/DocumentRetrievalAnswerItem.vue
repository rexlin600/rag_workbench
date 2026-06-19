<template>
  <div class="flex justify-start">
    <div class="max-w-[85%] w-full">
      <!-- 检索结果（如果有） -->
      <div v-if="item.searchResults" class="mb-3">
        <button
          @click="onToggleHistoryResults(item)"
          class="mb-2 group flex items-center gap-2 text-xs transition-colors select-none"
        >
          <div class="flex items-center gap-1.5 px-2 py-1 bg-indigo-50 text-indigo-600 rounded-lg group-hover:bg-indigo-100 transition-colors">
            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18 18.247 18.477 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
            </svg>
            <span class="font-bold tracking-wider text-xs">知识来源</span>
          </div>

          <span class="font-medium text-gray-500 text-xs">找到 {{ item.searchResults?.results?.length || 0 }} 条检索依据</span>
          <span
            v-if="item.qaStats?.crag_correction_rounds"
            class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-orange-50 text-orange-600 border border-orange-200"
            :title="`触发 CRAG 纠错，共执行 ${item.qaStats.crag_correction_rounds} 轮重检索`"
          >CRAG ×{{ item.qaStats.crag_correction_rounds }}</span>

          <svg
            :class="item.showResults ? 'rotate-180' : ''"
            class="w-3 h-3 transition-transform text-gray-400 group-hover:text-indigo-500"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
          </svg>

          <div v-if="item.qaStats" class="ml-auto text-[11px] text-gray-500 font-medium bg-gray-100 px-1.5 py-0.5 rounded">
            耗时 {{ (((item.qaStats.search_time || 0) + (item.qaStats.rerank_time || 0)) * 1000).toFixed(0) }}ms
          </div>
        </button>

        <div v-if="item.loadingResults" class="text-xs text-gray-400 mb-2">
          正在加载详情...
        </div>
        <div v-if="item.loadingResults" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 mb-4">
          <div v-for="i in 4" :key="i" class="p-2.5 rounded-xl border border-gray-200 bg-white h-28">
            <div class="skeleton-line w-[40%]"></div>
            <div class="skeleton-line w-[90%]"></div>
            <div class="skeleton-line w-[70%]"></div>
          </div>
        </div>

        <!-- 检索结果内容 - Grid 布局 -->
        <div v-if="item.showResults && (item.searchResults?.results?.length || 0) > 0" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 mb-4">
          <div
            v-for="(result, idx) in item.searchResults?.results || []"
            :key="result.id"
            :class="['p-2.5 rounded-xl border transition-all cursor-pointer group flex flex-col h-28 overflow-hidden relative', highlightedDocIndex === idx + 1 ? 'border-indigo-500 ring-2 ring-indigo-200 bg-indigo-50 shadow-md transform scale-[1.02] z-10' : 'bg-white border-gray-200 hover:border-indigo-300 hover:shadow-sm']"
            :title="getResultContent(result)"
            @click="onResultClick(idx, item)"
          >
            <!-- 顶部：ID 和 序号 -->
            <div class="flex items-center justify-between mb-1.5">
              <div class="flex items-center gap-1.5">
                <!-- 序号徽章 -->
                <span class="flex items-center justify-center min-w-[18px] h-[18px] bg-indigo-100 text-indigo-700 text-[10px] font-bold rounded-md shadow-sm border border-indigo-200">
                  {{ idx + 1 }}
                </span>
                <!-- 数据库ID -->
                <span class="text-[10px] font-mono text-gray-400 truncate opacity-75">#{{ result.id }}</span>
                <!-- Sentence-Window 注入标识 -->
                <span
                  v-if="result.custom_fields?.parent_injected"
                  class="text-[9px] font-bold px-1 py-0.5 rounded bg-cyan-50 text-cyan-700 border border-cyan-100 shrink-0"
                  :title="`Sentence-Window：以命中子块为中心截取父块上下文窗口${result.custom_fields?.child_count > 1 ? `（${result.custom_fields.child_count} 个子块命中同一父块）` : ''}`"
                >窗口截取</span>
                <!-- 文档分级标签 -->
                <span
                  v-if="result.custom_fields?.grading_label"
                  class="text-[9px] font-bold px-1 py-0.5 rounded shrink-0"
                  :class="{
                    'bg-green-50 text-green-700 border border-green-100': result.custom_fields.grading_label === 'relevant',
                    'bg-yellow-50 text-yellow-700 border border-yellow-100': result.custom_fields.grading_label === 'partially_relevant',
                    'bg-red-50 text-red-700 border border-red-100': result.custom_fields.grading_label === 'irrelevant',
                  }"
                  :title="result.custom_fields.grading_score != null ? `分级置信度: ${result.custom_fields.grading_score.toFixed(2)}` : undefined"
                >{{ gradingLabelText(result.custom_fields.grading_label) }}</span>
              </div>
              <!-- 分数 -->
              <span
                class="text-[9px] font-bold px-1.5 py-0.5 rounded-md"
                :class="isRerankResult(item.searchResults) ? 'bg-green-50 text-green-700 border border-green-100' : 'bg-indigo-50 text-indigo-700 border border-indigo-100'"
              >
                {{ isRerankResult(item.searchResults) && 'rerank_score' in result ? formatFloat(result.rerank_score) : formatFloat(result.score) }}
              </span>
            </div>

            <!-- 简略内容：Sentence-Window 时优先展示命中子块片段（hover 查看窗口内容） -->
            <p class="text-xs text-gray-600 leading-relaxed line-clamp-3 group-hover:text-gray-900 transition-colors">
              {{ (result.custom_fields?.parent_injected && result.custom_fields?.child_content) || getResultContent(result) || '暂无内容' }}
            </p>
            <!-- 底部渐变遮罩 -->
            <div class="absolute bottom-0 left-0 right-0 h-6 bg-gradient-to-t from-white via-white/80 to-transparent"></div>
          </div>
        </div>
      </div>

      <!-- 思考过程（DeepSeek 风格） -->
      <div v-if="item.reasoningContent" class="mb-4">
        <div class="pl-4 border-l-2 border-gray-200 hover:border-gray-300 transition-colors">
          <button
            type="button"
            class="flex items-center gap-2 transition-colors mb-1 select-none text-left"
            @click="onToggleReasoning(item)"
          >
            <div class="flex items-center gap-1.5 text-purple-600 font-bold text-xs">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
              </svg>
              <span>深度思考</span>
            </div>
            <span v-if="item.qaStats?.reasoning_time" class="text-[11px] text-gray-500 font-medium bg-gray-100 px-1.5 py-0.5 rounded">
               耗时 {{ formatNumber((item.qaStats.reasoning_time * 1000).toFixed(0)) }}ms
            </span>
            <svg
              class="w-3 h-3 text-gray-400 transition-transform"
              :class="item.showReasoning ? 'rotate-180' : ''"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </button>

          <div
            class="text-[12px] text-gray-400 italic whitespace-pre-wrap"
            :class="item.showReasoning ? '' : 'line-clamp-3'"
          >
            {{ item.reasoningContent }}
          </div>
        </div>
      </div>

      <!-- 回答内容 -->
      <div class="relative">
        <div class="bg-white/90 backdrop-blur-sm text-gray-800 px-4 py-3 rounded-xl border border-gray-200/60 shadow-sm">
          <div
            v-if="answerHtml"
            class="prose prose-sm max-w-none"
            v-html="answerHtml"
            @click="onCitationClick($event, item)"
          ></div>
          <div v-else class="text-sm leading-relaxed whitespace-pre-wrap text-slate-700">
            {{ item.content }}
          </div>
          <div v-if="item.status === 'failed'" class="mt-2 text-xs text-red-500 flex items-center gap-2">
            <span>保存失败</span>
            <button class="underline" @click="onRetry(item)">重试</button>
          </div>
        </div>
        <div class="answer-meta-row">
          <div v-if="item.qaStats" class="answer-meta-stats">
            <div v-if="timeParts.length" class="stats-group stats-time">
              <span class="stats-group-title">耗时</span>
              <span v-for="part in timeParts" :key="`t-${part.key}`" class="stat-item">
                <span class="stat-label">{{ part.label }}</span>
                <span class="stat-value">{{ part.value }}</span>
              </span>
            </div>
            <span v-if="timeParts.length && tokenParts.length" class="stats-divider"></span>
            <div v-if="tokenParts.length" class="stats-group stats-token">
              <span class="stats-group-title">Tokens</span>
              <span v-for="part in tokenParts" :key="`k-${part.key}`" class="stat-item">
                <span class="stat-label">{{ part.label }}</span>
                <span class="stat-value">{{ part.value }}</span>
              </span>
            </div>
          </div>
          <div class="answer-meta-actions">
            <button
              class="icon-action"
              :class="item.feedback === 'up' ? 'icon-action-active-up' : ''"
              title="喜欢"
              @click="onToggleFeedback(item._listIndex, 'up')"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" d="M7 11v8M7 11l3.4-6.3A1.8 1.8 0 0 1 12 3.8h.2c.7 0 1.3.6 1.3 1.3V8h4.4c1.3 0 2.2 1.2 1.9 2.4l-1.2 6.2a2 2 0 0 1-2 1.6H7Zm-3 0h3v8H5a1.5 1.5 0 0 1-1.5-1.5v-5A1.5 1.5 0 0 1 5 11Z"/>
              </svg>
            </button>
            <button
              class="icon-action"
              :class="item.feedback === 'down' ? 'icon-action-active-down' : ''"
              title="不喜欢"
              @click="onToggleFeedback(item._listIndex, 'down')"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" d="M17 13V5m0 8-3.4 6.3a1.8 1.8 0 0 1-1.6.9h-.2c-.7 0-1.3-.6-1.3-1.3V16H6.1c-1.3 0-2.2-1.2-1.9-2.4l1.2-6.2a2 2 0 0 1 2-1.6H17Zm3 0h-3V5h2a1.5 1.5 0 0 1 1.5 1.5v5A1.5 1.5 0 0 1 19 13Z"/>
              </svg>
            </button>
            <button
              class="icon-action"
              title="复制"
              @click="onCopy(item.content)"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <rect x="9" y="9" width="10" height="10" rx="2.5" stroke-width="1.7"/>
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" d="M15 9V7.5A2.5 2.5 0 0 0 12.5 5H7.5A2.5 2.5 0 0 0 5 7.5v5A2.5 2.5 0 0 0 7.5 15H9"/>
              </svg>
            </button>
            <button
              class="icon-action"
              title="重新生成"
              @click="onRegenerate(item._listIndex)"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" d="M20 5v5h-5M4 19v-5h5M6.8 9.2A7 7 0 0 1 18 7l2 3M17.2 14.8A7 7 0 0 1 6 17l-2-3" />
              </svg>
            </button>
          </div>
        </div>
        <div v-if="processSummary" class="answer-process-block">
          <button class="process-summary-button" type="button" @click="toggleProcessDetails">
            <span class="process-summary-label">本次处理说明</span>
            <span class="process-summary-text">{{ processSummary }}</span>
            <svg
              class="process-summary-arrow"
              :class="processDetailsOpen ? 'rotate-180' : ''"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </button>
          <div v-if="processDetailsOpen" class="process-details-panel">
            <div class="process-section">
              <div class="process-section-title">问题理解</div>
              <div class="process-detail-row">
                <span class="process-detail-label">原问题</span>
                <span class="process-detail-value">{{ item.qaStats?.original_query || item.question || '未记录' }}</span>
              </div>
              <div class="process-detail-row">
                <span class="process-detail-label">检索问题</span>
                <span class="process-detail-value">{{ item.qaStats?.retrieval_query || item.qaStats?.original_query || item.question || '未记录' }}</span>
              </div>
              <div class="process-detail-row">
                <span class="process-detail-label">说明</span>
                <span class="process-detail-value">{{ rewriteDescription }}</span>
              </div>
            </div>
            <div class="process-section">
              <div class="process-section-title">历史对话参考</div>
              <div class="process-detail-row">
                <span class="process-detail-label">是否引用</span>
                <span class="process-detail-value">{{ memoryUsedLabel }}</span>
              </div>
              <div class="process-detail-row">
                <span class="process-detail-label">说明</span>
                <span class="process-detail-value">{{ memoryReason }}</span>
              </div>
              <div v-if="item.qaStats?.memory_summary_preview" class="process-preview-card">
                <div class="process-preview-title">会话摘要</div>
                <div class="process-preview-text">{{ item.qaStats.memory_summary_preview }}</div>
              </div>
              <div v-if="memoryPreviewTurns.length" class="process-preview-card">
                <div class="process-preview-title">引用的历史对话</div>
                <div v-for="(turn, idx) in memoryPreviewTurns" :key="`memory-${idx}`" class="process-turn-row">
                  <div class="process-turn-q">Q: {{ turn.q_preview || '未记录' }}</div>
                  <div class="process-turn-a">A: {{ turn.a_preview || '未记录' }}</div>
                </div>
              </div>
            </div>
            <div class="process-section">
              <div class="process-section-title">检索与生成</div>
              <div class="process-detail-row">
                <span class="process-detail-label">知识依据</span>
                <span class="process-detail-value">找到 {{ item.searchResults?.results?.length || 0 }} 条检索依据</span>
              </div>
              <div class="process-detail-row" v-if="item.qaStats?.grading_stats">
                <span class="process-detail-label">文档分级</span>
                <span class="process-detail-value">{{ gradingStatsText }}</span>
              </div>
              <div class="process-detail-row" v-if="item.qaStats?.crag_correction_rounds">
                <span class="process-detail-label">CRAG 纠错</span>
                <span class="process-detail-value">触发纠错循环，共执行 {{ item.qaStats.crag_correction_rounds }} 轮重检索</span>
              </div>
              <div class="process-detail-row" v-if="item.qaStats?.parent_context_applied">
                <span class="process-detail-label">窗口截取</span>
                <span class="process-detail-value">{{ parentContextText }}</span>
              </div>
              <div class="process-detail-row">
                <span class="process-detail-label">总耗时</span>
                <span class="process-detail-value">{{ totalTimeText }}</span>
              </div>
              <div class="process-detail-row" v-if="tokenSummaryText">
                <span class="process-detail-label">Tokens</span>
                <span class="process-detail-value">{{ tokenSummaryText }}</span>
              </div>
            </div>
            <div class="process-section" v-if="pipelineTrace.length">
              <div class="process-section-title">执行链路（{{ pipelineTrace.length }} 个节点）</div>
              <div class="trace-list">
                <div
                  v-for="step in pipelineTrace"
                  :key="step.order"
                  class="trace-step"
                  :class="{ 'trace-step-error': step.status === 'error' }"
                >
                  <span class="trace-step-order">{{ step.order }}</span>
                  <div class="trace-step-body">
                    <div class="trace-step-head">
                      <span class="trace-step-label">{{ step.label }}</span>
                      <span class="trace-step-time">{{ formatTraceMs(step.elapsed_ms) }}</span>
                    </div>
                    <div v-if="step.detail" class="trace-step-detail">{{ step.detail }}</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
type AnyItem = Record<string, any>

const props = defineProps<{
  item: AnyItem
  isActive: boolean
  highlightedDocIndex: number
  onToggleHistoryResults: (item: AnyItem) => void
  onToggleReasoning: (item: AnyItem) => void
  getResultContent: (result: AnyItem) => string
  getAnswerHtml: (item: AnyItem, isActive: boolean) => string
  isRerankResult: (results: AnyItem) => boolean
  formatFloat: (value: number) => string
  formatNumber: (value: string | number) => string
  onCitationClick: (event: Event, item: AnyItem) => void
  onToggleFeedback: (index: number | undefined, type: 'up' | 'down') => void
  onCopy: (value: string) => void
  onRegenerate: (index?: number) => void
  onResultClick: (index: number, item?: AnyItem) => void
  onRetry: (item: AnyItem) => void
}>()

const gradingLabelText = (label: string) => {
  const map: Record<string, string> = {
    relevant: '相关',
    partially_relevant: '部分相关',
    irrelevant: '无关',
  }
  return map[label] ?? label
}

const formatSeconds = (value?: number) => `${(value || 0).toFixed(2)}s`
const formatTraceMs = (ms?: number) => {
  const v = ms || 0
  return v >= 1000 ? `${(v / 1000).toFixed(2)}s` : `${v.toFixed(0)}ms`
}
const pipelineTrace = computed<Array<Record<string, any>>>(() => {
  const t = props.item?.qaStats?.pipeline_trace
  return Array.isArray(t) ? t : []
})
const formatTokens = (value?: number) => {
  const safeValue = value ?? 0
  if (safeValue >= 1000000) return `${(safeValue / 1000000).toFixed(1)}M`
  if (safeValue >= 1000) return `${(safeValue / 1000).toFixed(1)}K`
  return `${safeValue}`
}

const buildTimeParts = (qaStats: AnyItem) => {
  if (!qaStats) return []
  const parts: Array<{ key: string; label: string; value: string }> = []
  if (qaStats.search_time != null) parts.push({ key: 'search', label: '检索', value: formatSeconds(qaStats.search_time) })
  if (qaStats.rerank_time != null) parts.push({ key: 'rerank', label: '重排', value: formatSeconds(qaStats.rerank_time) })
  if (qaStats.reasoning_time != null) parts.push({ key: 'reasoning', label: '思考', value: formatSeconds(qaStats.reasoning_time) })
  if (qaStats.generation_time != null) parts.push({ key: 'generation', label: '生成', value: formatSeconds(qaStats.generation_time) })
  if (qaStats.total_time != null) parts.push({ key: 'total', label: '总计', value: formatSeconds(qaStats.total_time) })
  return parts
}

const buildTokenParts = (qaStats: AnyItem) => {
  if (!qaStats) return []
  const hasAnyToken =
    qaStats.input_tokens != null ||
    qaStats.rerank_tokens != null ||
    qaStats.reasoning_tokens != null ||
    qaStats.output_tokens != null ||
    qaStats.total_tokens != null
  if (!hasAnyToken) return []
  const parts: Array<{ key: string; label: string; value: string }> = []
  if (qaStats.input_tokens != null) {
    parts.push({ key: 'input', label: '输入', value: formatTokens(qaStats.input_tokens) })
  }
  if (qaStats.rerank_tokens != null) {
    parts.push({ key: 'rerank', label: '重排', value: formatTokens(qaStats.rerank_tokens) })
  }
  if (qaStats.reasoning_tokens != null) {
    parts.push({ key: 'reasoning', label: '思考', value: formatTokens(qaStats.reasoning_tokens) })
  }
  if (qaStats.output_tokens != null) {
    parts.push({ key: 'output', label: '输出', value: formatTokens(qaStats.output_tokens) })
  }
  if (qaStats.total_tokens != null) {
    parts.push({ key: 'answer_total', label: '回答总量', value: formatTokens(qaStats.total_tokens) })
    const fullPipelineTotal =
      (qaStats.total_tokens ?? 0) +
      (qaStats.rerank_tokens ?? 0) +
      (qaStats.search_tokens ?? 0)
    if (fullPipelineTotal > (qaStats.total_tokens ?? 0)) {
      parts.push({ key: 'pipeline_total', label: '全链路', value: formatTokens(fullPipelineTotal) })
    }
  }
  return parts
}

const processDetailsOpen = ref(Boolean(props.item.showProcessDetails))

const toggleProcessDetails = () => {
  processDetailsOpen.value = !processDetailsOpen.value
}

const totalTimeText = computed(() => {
  const total = props.item.qaStats?.total_time
  return total != null ? formatSeconds(total) : '未记录'
})

const tokenSummaryText = computed(() => {
  if (!tokenParts.value.length) return ''
  return tokenParts.value.map(part => `${part.label}${part.value}`).join(' · ')
})

const rewriteDescription = computed(() => {
  if (!props.item.qaStats?.rewrite_applied) {
    return '本次直接使用原问题进行检索。'
  }
  return '为了补全代词或省略信息，系统先将追问整理成完整检索问题。'
})

const memoryUsedLabel = computed(() => (
  props.item.qaStats?.memory_used ? '已引用历史对话' : '未引用历史对话'
))

const memoryReason = computed(() => (
  props.item.qaStats?.memory_reason ||
  (props.item.qaStats?.memory_used ? '已结合历史对话补充上下文。' : '当前问题信息完整，未额外引用历史对话。')
))

const memoryPreviewTurns = computed(() => {
  const turns = props.item.qaStats?.memory_recent_turns_preview
  return Array.isArray(turns) ? turns : []
})

const parentContextText = computed(() => {
  const stats = props.item.qaStats?.parent_stats
  if (!stats) return 'Sentence-Window 窗口截取'
  const segments: string[] = [`窗口截取 ${stats.injected ?? stats.unique_parents ?? 0} 块`]
  if (stats.dedup_merged) segments.push(`合并 ${stats.dedup_merged} 个同父子块`)
  if (stats.backfilled) segments.push(`回补 ${stats.backfilled} 条`)
  if (stats.cache_hits != null) segments.push(`缓存命中 ${stats.cache_hits}`)
  return segments.join('，')
})

const gradingStatsText = computed(() => {
  const stats = props.item.qaStats?.grading_stats
  if (!stats) return ''
  const total = stats.total ?? 0
  const relevant = stats.relevant ?? 0
  const irrelevant = stats.irrelevant ?? 0
  return `共 ${total} 条，相关 ${relevant}，无关 ${irrelevant}`
})

const processSummary = computed(() => {
  const parts: string[] = []
  if (props.item.qaStats?.rewrite_applied) {
    parts.push('已将追问补全为完整检索问题')
  } else {
    parts.push('直接使用原问题检索')
  }

  if (props.item.qaStats?.memory_used) {
    parts.push(`已结合历史对话补充上下文${props.item.qaStats?.memory_related_injected ? `（${props.item.qaStats.memory_related_injected}轮）` : ''}`)
  } else {
    parts.push('本次未使用历史对话')
  }

  if (props.item.qaStats?.crag_correction_rounds) {
    parts.push(`触发 CRAG 纠错 ${props.item.qaStats.crag_correction_rounds} 轮`)
  }

  if (props.item.qaStats?.parent_context_applied) {
    parts.push('Sentence-Window 窗口截取')
  }

  return parts.join('，')
})

const timeParts = computed(() => buildTimeParts(props.item.qaStats))
const tokenParts = computed(() => buildTokenParts(props.item.qaStats))
const answerHtml = computed(() => props.getAnswerHtml(props.item, props.isActive))
</script>

<style scoped>
.icon-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  color: #94a3b8;
  transition: background-color 120ms ease, color 120ms ease, transform 120ms ease;
}

.icon-action:hover {
  background-color: rgba(241, 245, 249, 0.95);
  color: #334155;
  transform: translateY(-1px);
}

.icon-action-active-up {
  color: #2563eb;
  background: rgba(219, 234, 254, 0.92);
}

.icon-action-active-down {
  color: #dc2626;
  background: rgba(254, 226, 226, 0.92);
}

.answer-meta-row {
  margin-top: 12px;
  padding-top: 8px;
  border-top: 1px solid rgba(226, 232, 240, 0.85);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.answer-meta-stats {
  font-size: 11px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  color: #94a3b8;
  flex: 1;
  min-width: 0;
}

.stats-group {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-height: 24px;
}

.stats-divider {
  width: 1px;
  height: 12px;
  background: rgba(226, 232, 240, 0.95);
}

.stat-item {
  display: inline-flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.stats-group-title {
  display: inline-flex;
  align-items: center;
  margin-right: 2px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.stats-time .stat-label {
  color: #8b5cf6;
  font-weight: 500;
}

.stats-token .stat-label {
  color: #3b82f6;
  font-weight: 500;
}

.stats-time .stats-group-title {
  color: #a78bfa;
}

.stats-token .stats-group-title {
  color: #93c5fd;
}

.stat-value {
  color: #64748b;
  font-size: 11px;
  font-weight: 600;
}

.answer-process-block {
  margin-top: 10px;
  border: 1px solid rgba(226, 232, 240, 0.9);
  border-radius: 12px;
  background: linear-gradient(180deg, rgba(248, 250, 252, 0.95), rgba(255, 255, 255, 0.98));
}

.process-summary-button {
  width: 100%;
  padding: 12px 14px;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  color: #334155;
}

.process-summary-label {
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 700;
  color: #475569;
}

.process-summary-text {
  flex: 1;
  font-size: 12px;
  color: #475569;
  line-height: 1.5;
}

.process-summary-arrow {
  width: 14px;
  height: 14px;
  color: #94a3b8;
  transition: transform 120ms ease;
}

.process-details-panel {
  padding: 0 14px 14px;
  display: grid;
  gap: 10px;
}

.process-section {
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.9);
  border: 1px solid rgba(226, 232, 240, 0.75);
  padding: 12px;
}

.process-section-title {
  margin-bottom: 10px;
  font-size: 12px;
  font-weight: 700;
  color: #1e293b;
}

.process-detail-row {
  display: grid;
  grid-template-columns: 72px 1fr;
  gap: 8px;
  align-items: start;
  font-size: 12px;
  line-height: 1.5;
}

.process-detail-row + .process-detail-row {
  margin-top: 6px;
}

.process-detail-label {
  color: #64748b;
  font-weight: 600;
}

.process-detail-value {
  color: #334155;
  white-space: pre-wrap;
  word-break: break-word;
}

.trace-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.trace-step {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 6px 8px;
  border-radius: 8px;
  background: rgba(248, 250, 252, 0.95);
  border: 1px solid rgba(148, 163, 184, 0.25);
}

.trace-step-error {
  background: rgba(254, 242, 242, 0.95);
  border-color: rgba(248, 113, 113, 0.4);
}

.trace-step-order {
  flex-shrink: 0;
  width: 18px;
  height: 18px;
  margin-top: 1px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: #e2e8f0;
  color: #475569;
  font-size: 10px;
  font-weight: 700;
}

.trace-step-body {
  flex: 1;
  min-width: 0;
}

.trace-step-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.trace-step-label {
  font-size: 12px;
  font-weight: 600;
  color: #1e293b;
}

.trace-step-time {
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 500;
  color: #64748b;
  font-variant-numeric: tabular-nums;
}

.trace-step-detail {
  margin-top: 2px;
  font-size: 11px;
  line-height: 1.5;
  color: #64748b;
  white-space: pre-wrap;
  word-break: break-word;
}

.process-preview-card {
  margin-top: 10px;
  padding: 10px;
  border-radius: 8px;
  background: rgba(248, 250, 252, 0.95);
  border: 1px dashed rgba(148, 163, 184, 0.45);
}

.process-preview-title {
  margin-bottom: 6px;
  font-size: 11px;
  font-weight: 700;
  color: #475569;
}

.process-preview-text,
.process-turn-row {
  font-size: 12px;
  line-height: 1.5;
  color: #334155;
}

.process-turn-row + .process-turn-row {
  margin-top: 8px;
}

.process-turn-q,
.process-turn-a {
  word-break: break-word;
}

.answer-meta-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  color: #9ca3af;
  line-height: 1;
}

.answer-meta-actions svg {
  display: block;
}

@media (max-width: 768px) {
  .answer-meta-row {
    align-items: flex-start;
  }
}
</style>
