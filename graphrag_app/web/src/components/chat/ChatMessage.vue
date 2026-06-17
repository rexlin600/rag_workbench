<template>
  <!-- User message: right-aligned bubble -->
  <div v-if="isUserMessage" class="message-row user-row" :data-question-id="message.id ? String(message.id) : null">
    <div
      class="question-bubble"
      :class="{ highlighted: isHighlighted }"
    >
      <div class="message-text">{{ message.content }}</div>
      <div v-if="message.status === 'failed'" class="status-error">
        <AlertCircle :size="12" />
        <span>保存失败</span>
        <button class="retry-link" @click="$emit('retry', message)">重试</button>
      </div>
    </div>
  </div>

  <!-- Assistant message -->
  <div v-else class="message-row assistant-row">
    <div class="assistant-container">
      <ThinkingBlock
        v-if="derivedPipelineSteps.length"
        :steps="derivedPipelineSteps"
        :elapsed-seconds="derivedElapsedSeconds"
        :is-streaming="false"
        :has-answer="true"
      />
      <AnswerPrelude>
        <template #citations>
          <CitationsList
            v-if="resolvedCitations && resolvedCitations.length > 0"
            :citations="resolvedCitations"
            :search-time-ms="searchTimeMs"
            :highlighted-index="highlightedDocIndex"
            :crag-rounds="message.qaStats?.crag_correction_rounds ?? null"
            @card-click="onCardClick"
          />
        </template>

        <template #reasoning>
          <ReasoningBlock
            v-if="message.thought_content || message.reasoningContent"
            :content="message.thought_content || message.reasoningContent || ''"
          />
        </template>
      </AnswerPrelude>

      <!-- 会话摘要折叠块 -->
      <div v-if="message.qaStats?.memory_summary_preview" class="memory-summary-block">
        <div class="memory-summary-container">
          <button
            type="button"
            class="memory-summary-toggle"
            @click="showMemorySummary = !showMemorySummary"
          >
            <div class="memory-summary-label">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                  d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z"/>
              </svg>
              <span>会话摘要</span>
            </div>
            <span class="memory-summary-preview">{{ message.qaStats.memory_summary_preview }}…</span>
            <ChevronDown :size="12" class="toggle-icon" :class="{ 'is-expanded': showMemorySummary }" />
          </button>
          <div v-if="showMemorySummary" class="memory-summary-detail">
            注入 {{ message.qaStats.memory_related_injected ?? 0 }} 轮 ·
            模式: {{ message.qaStats.memory_relevance_mode || 'none' }}
          </div>
        </div>
      </div>

      <!-- Answer body -->
      <div class="answer-wrapper">
        <div class="answer-body">
          <!-- Pre-rendered HTML (legacy path, rare) -->
          <div
            v-if="props.message.html"
            class="prose prose-sm max-w-none"
            v-html="props.message.html"
            @click="onCitationClick"
          ></div>
          <!-- Markdown content via MdPreview -->
          <MarkdownPreview
            v-else-if="message.content"
            :content="message.content"
            :enable-citations="true"
            @click="onCitationClick"
          />
          <div v-else class="message-text">
            {{ message.content }}
          </div>
          <!-- Streaming cursor -->
          <span v-if="isStreaming" class="streaming-cursor"></span>
          
          <div v-if="message.status === 'failed'" class="status-error-inline">
            <AlertCircle :size="12" />
            <span>保存失败</span>
            <button class="retry-link" @click="$emit('retry', message)">重试</button>
          </div>
        </div>

        <!-- Stats + action buttons -->
        <div class="answer-footer">
          <div v-if="timeParts.length || tokenParts.length" class="stats-container">
            <div v-if="timeParts.length" class="stats-group stats-time">
              <span class="group-title">耗时</span>
              <span v-for="part in timeParts" :key="`t-${part.key}`" class="stat-item">
                <span class="stat-label">{{ part.label }}</span>
                <span class="stat-value">{{ part.value }}</span>
              </span>
            </div>
            <span v-if="timeParts.length && tokenParts.length" class="stats-divider"></span>
            <div v-if="tokenParts.length" class="stats-group stats-token">
              <span class="group-title">Tokens</span>
              <span v-for="part in tokenParts" :key="`k-${part.key}`" class="stat-item">
                <span class="stat-label">{{ part.label }}</span>
                <span class="stat-value">{{ part.value }}</span>
              </span>
            </div>
          </div>
          <!-- 查询扩展 badge -->
          <template v-if="message.qaStats?.query_expansion_applied">
            <span class="stats-divider"></span>
            <span
              class="badge-expansion"
              :title="`查询扩展：${message.qaStats.expansion_query_count ?? 0} 个变体`"
            >扩展 {{ message.qaStats.expansion_query_count ?? 0 }}x</span>
          </template>
          <div v-if="!isStreaming" class="action-buttons">
            <button
              class="btn btn-ghost btn-sm btn-icon"
              :class="{ 'is-active-up': message.feedback === 'up' }"
              title="喜欢"
              @click="$emit('feedback', message._listIndex, 'up')"
            >
              <ThumbsUp :size="13" />
            </button>
            <button
              class="btn btn-ghost btn-sm btn-icon"
              :class="{ 'is-active-down': message.feedback === 'down' }"
              title="不喜欢"
              @click="$emit('feedback', message._listIndex, 'down')"
            >
              <ThumbsDown :size="13" />
            </button>
            <button
              class="btn btn-ghost btn-sm btn-icon"
              title="复制"
              @click="$emit('copy', message.content)"
            >
              <Copy :size="13" />
            </button>
            <button
              class="btn btn-ghost btn-sm btn-icon"
              title="重新生成"
              @click="$emit('regenerate', message._listIndex)"
            >
              <RotateCcw :size="13" />
            </button>
          </div>
        </div>
      </div>

      <!-- 处理说明折叠块（有 CRAG / 分级信息时展示） -->
      <div v-if="processSummary" class="process-block">
        <button class="process-toggle" type="button" @click="showProcessDetails = !showProcessDetails">
          <span class="process-label">本次处理说明</span>
          <span class="process-text">{{ processSummary }}</span>
          <ChevronDown :size="12" class="toggle-icon" :class="{ 'is-expanded': showProcessDetails }" />
        </button>
        <div v-if="showProcessDetails" class="process-details">
          <div v-if="message.qaStats?.grading_stats" class="process-row">
            <span class="process-key">文档分级</span>
            <span class="process-val">共 {{ message.qaStats.grading_stats.total ?? 0 }} 条，相关 {{ message.qaStats.grading_stats.relevant ?? 0 }}，无关 {{ message.qaStats.grading_stats.irrelevant ?? 0 }}</span>
          </div>
          <div v-if="message.qaStats?.crag_correction_rounds" class="process-row">
            <span class="process-key">CRAG 纠错</span>
            <span class="process-val">触发纠错循环，共执行 {{ message.qaStats.crag_correction_rounds }} 轮重检索</span>
          </div>
          <div v-if="message.qaStats?.rewrite_applied != null" class="process-row">
            <span class="process-key">查询重写</span>
            <span class="process-val">{{ message.qaStats.rewrite_applied ? '已将追问补全为完整检索问题' : '直接使用原问题检索' }}</span>
          </div>
          <div v-if="message.qaStats?.parent_context_applied" class="process-row">
            <span class="process-key">窗口截取</span>
            <span class="process-val">Sentence-Window：以命中子块为中心截取父块上下文窗口</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ThumbsUp, ThumbsDown, Copy, RotateCcw, AlertCircle, ChevronDown } from 'lucide-vue-next'
import AnswerPrelude from './AnswerPrelude.vue'
import ReasoningBlock from './ReasoningBlock.vue'
import ThinkingBlock from './ThinkingBlock.vue'
import CitationsList from './CitationsList.vue'
import MarkdownPreview from './MarkdownPreview.vue'

type AnyRecord = Record<string, any>

const props = withDefaults(defineProps<{
  message: AnyRecord
  isStreaming?: boolean
  isLast?: boolean
  isHighlighted?: boolean
  highlightedDocIndex?: number | null
}>(), {
  isStreaming: false,
  isLast: false,
  isHighlighted: false,
  highlightedDocIndex: null
})

const emit = defineEmits<{
  retry: [message: AnyRecord]
  feedback: [index: number | undefined, type: 'up' | 'down']
  copy: [text: string]
  regenerate: [index: number | undefined]
  citationClick: [index: number]
  resultClick: [index: number, message?: AnyRecord]
}>()

// Resolve message type: supports both `role` ('user'|'assistant') and `type` ('question'|'answer')
const isUserMessage = computed(() => {
  return props.message.role === 'user' || props.message.type === 'question'
})

const showMemorySummary = ref(false)
const showProcessDetails = ref(false)

const processSummary = computed(() => {
  const stats = props.message.qaStats
  if (!stats) return ''
  const parts: string[] = []
  if (stats.crag_correction_rounds) parts.push(`CRAG 纠错 ${stats.crag_correction_rounds} 轮`)
  if (stats.grading_stats?.total) parts.push(`分级 ${stats.grading_stats.relevant ?? 0}/${stats.grading_stats.total} 相关`)
  if (stats.rewrite_applied) parts.push('问题已重写')
  if (stats.parent_context_applied) parts.push('窗口截取')
  return parts.join(' · ')
})

// --- Pipeline steps（流式中来自 pipelineSteps；刷新后从 qaStats 反推）---
const derivedPipelineSteps = computed<string[]>(() => {
  if (props.message.pipelineSteps?.length) return props.message.pipelineSteps
  const stats = props.message.qaStats
  if (!stats) return []
  const steps: string[] = []
  steps.push('识别为知识库问答')
  if (stats.rewrite_applied) steps.push('重写检索查询')
  steps.push('检索文档')
  if (stats.grading_stats?.total) {
    steps.push(`评估文档相关性，${stats.grading_stats.relevant ?? 0}/${stats.grading_stats.total} 条相关`)
  }
  const cragRounds: number = stats.crag_correction_rounds ?? 0
  for (let i = 1; i <= cragRounds; i++) {
    steps.push(`相关性不足，换角度重试（第 ${i} 轮）`)
    steps.push('重新检索文档')
  }
  return steps
})

const derivedElapsedSeconds = computed<number>(() => {
  if (props.message.pipelineElapsedSeconds) return props.message.pipelineElapsedSeconds
  const stats = props.message.qaStats
  return stats?.total_time ? Math.round(stats.total_time) : 0
})

// --- Citations from search results ---
const resolvedCitations = computed(() => {
  const sr = props.message.searchResults
  if (!sr || !Array.isArray(sr.results)) return []
  return sr.results
})

const searchTimeMs = computed(() => {
  const stats = props.message.qaStats
  const retrievalTime = (stats?.search_time ?? 0) + (stats?.rerank_time ?? 0)
  if (retrievalTime > 0) {
    return Number((retrievalTime * 1000).toFixed(0))
  }
  return null
})

// --- Stats ---
const formatSeconds = (value?: number) => `${(value || 0).toFixed(2)}s`
const formatTokens = (value?: number) => {
  const safeValue = value ?? 0
  if (safeValue >= 1000000) return `${(safeValue / 1000000).toFixed(1)}M`
  if (safeValue >= 1000) return `${(safeValue / 1000).toFixed(1)}K`
  return `${safeValue}`
}

const timeParts = computed(() => {
  const qaStats = props.message.qaStats
  if (!qaStats) return []
  const parts: Array<{ key: string; label: string; value: string }> = []
  if (qaStats.search_time != null) parts.push({ key: 'search', label: '检索', value: formatSeconds(qaStats.search_time) })
  if (qaStats.rerank_time != null) parts.push({ key: 'rerank', label: '重排', value: formatSeconds(qaStats.rerank_time) })
  if (qaStats.reasoning_time != null) parts.push({ key: 'reasoning', label: '思考', value: formatSeconds(qaStats.reasoning_time) })
  if (qaStats.generation_time != null) parts.push({ key: 'generation', label: '生成', value: formatSeconds(qaStats.generation_time) })
  if (qaStats.total_time != null) parts.push({ key: 'total', label: '总计', value: formatSeconds(qaStats.total_time) })
  return parts
})

const tokenParts = computed(() => {
  const qaStats = props.message.qaStats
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
})

// --- Event handlers ---
const onCitationClick = (event: Event) => {
  const target = event.target as HTMLElement
  const anchor = target.closest('.citation-anchor')
  if (anchor) {
    const index = parseInt(anchor.getAttribute('data-index') || '0')
    if (index > 0) {
      emit('citationClick', index)
    }
  }
}

const onCardClick = (index: number) => {
  emit('resultClick', index, props.message)
}
</script>

<style scoped>
.message-row {
  display: flex;
  margin-bottom: 24px;
  width: 100%;
}

.user-row {
  justify-content: flex-end;
}

.assistant-row {
  justify-content: flex-start;
}

.assistant-container {
  width: 100%;
}

.question-bubble {
  max-width: 85%;
  background: var(--ink-950);
  color: var(--ink-0);
  padding: 10px 16px;
  border-radius: var(--radius-xl);
  border-bottom-right-radius: var(--radius-xs);
  box-shadow: var(--shadow-sm);
  transition: all var(--dur-normal);
}

.question-bubble.highlighted {
  box-shadow: 0 0 0 2px var(--ink-200), var(--shadow-lg);
  transform: translateY(-1px);
}

.message-text {
  font-size: var(--text-md);
  line-height: 1.6;
  white-space: pre-wrap;
}

.status-error {
  margin-top: 8px;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--ink-300);
}

.status-error-inline {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--error-600);
}

.retry-link {
  text-decoration: underline;
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  color: inherit;
  font-weight: 500;
}

.answer-wrapper {
  position: relative;
}

.answer-body {
  background: var(--bg-surface);
  color: var(--fg-default);
  padding: 14px 16px;
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
}

.streaming-cursor {
  display: inline-block;
  width: 2px;
  height: 14px;
  background: var(--ink-950);
  vertical-align: middle;
  margin-left: 4px;
  animation: blink 0.9s steps(1) infinite;
}

.answer-footer {
  margin-top: 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 4px;
}

.stats-container {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  flex: 1;
}

.stats-group {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 10px;
  color: var(--fg-subtle);
}

.stats-group .group-title {
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--fg-muted);
}

.stat-item {
  display: flex;
  align-items: center;
  gap: 3px;
}

.stat-label {
  color: var(--fg-muted);
}

.stat-value {
  color: var(--fg-strong);
  font-weight: 600;
  font-family: var(--font-mono);
}

.stats-divider {
  width: 1px;
  height: 10px;
  background: var(--border-soft);
}

.action-buttons {
  display: flex;
  align-items: center;
  gap: 2px;
}

.btn-icon {
  width: 28px;
  height: 28px;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--fg-subtle);
}

.btn-icon:hover {
  color: var(--fg-strong);
}

.btn-icon.is-active-up {
  color: #2563eb;
  background: rgba(219, 234, 254, 0.92);
}

.btn-icon.is-active-down {
  color: #dc2626;
  background: rgba(254, 226, 226, 0.92);
}

@media (max-width: 640px) {
  .answer-footer {
    flex-direction: column;
    align-items: flex-start;
  }
  
  .action-buttons {
    width: 100%;
    justify-content: flex-end;
    margin-top: 8px;
    border-top: 1px solid var(--border-soft);
    padding-top: 4px;
  }
}

.badge-expansion {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.04em;
  background: rgba(6, 182, 212, 0.12);
  color: #0891b2;
  cursor: default;
  white-space: nowrap;
}

.process-block {
  margin-top: 8px;
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-md);
  background: var(--bg-surface-2);
  overflow: hidden;
}

.process-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 12px;
  background: none;
  border: none;
  cursor: pointer;
  text-align: left;
}

.process-label {
  flex-shrink: 0;
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--fg-muted);
}

.process-text {
  flex: 1;
  font-size: 11px;
  color: var(--fg-subtle);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.process-details {
  padding: 0 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.process-row {
  display: grid;
  grid-template-columns: 64px 1fr;
  gap: 8px;
  font-size: 11px;
  line-height: 1.5;
}

.process-key {
  color: var(--fg-muted);
  font-weight: 600;
}

.process-val {
  color: var(--fg-default);
}

.memory-summary-block {
  margin-bottom: 14px;
}

.memory-summary-container {
  padding-left: 14px;
  border-left: 2px solid var(--border-soft);
  transition: border-color var(--dur-fast);
}

.memory-summary-container:hover {
  border-left-color: #a5b4fc;
}

.memory-summary-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  user-select: none;
  text-align: left;
}

.memory-summary-label {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #6366f1;
  font-weight: 600;
  font-size: var(--text-xs);
  white-space: nowrap;
}

.memory-summary-preview {
  font-size: 10px;
  color: var(--fg-subtle);
  background: var(--ink-50);
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  font-weight: 500;
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.memory-summary-detail {
  margin-top: 4px;
  font-size: 11px;
  color: var(--fg-muted);
}
</style>
