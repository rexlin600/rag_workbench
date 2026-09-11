<template>
  <!-- User message: right-aligned bubble -->
  <div v-if="isUserMessage" class="message-row user-row" :data-question-id="message.id ? String(message.id) : null">
    <div class="user-turn">
      <div
        class="question-bubble"
        :class="{ highlighted: isHighlighted }"
      >
        <div class="message-text">{{ message.content }}</div>
      </div>
    </div>
  </div>

  <!-- Assistant message -->
  <div v-else class="message-row assistant-row">
    <div class="assistant-container">
      <ReasoningBlock
        v-if="hasReasoning"
        v-model="showReasoning"
        :content="reasoningText"
        :elapsed-seconds="derivedElapsedSeconds"
      />

      <div class="answer-wrapper">
        <div class="answer-body">
          <div
            v-if="props.message.html"
            class="prose prose-sm max-w-none"
            v-html="props.message.html"
            @click="onCitationClick"
          ></div>
          <MarkdownPreview
            v-else-if="displayAnswer"
            :content="displayAnswer"
            :enable-citations="true"
            @click="onCitationClick"
          />
          <div v-else class="message-text">
            {{ message.content }}
          </div>
          <span v-if="isStreaming" class="streaming-cursor"></span>

          <div v-if="isGenerationFailed" class="status-error-inline">
            <AlertCircle :size="12" />
            <span>生成失败</span>
            <button class="retry-link" @click="$emit('regenerate', message._listIndex)">重试</button>
          </div>
          <div v-else-if="message.status === 'failed'" class="status-error-inline">
            <AlertCircle :size="12" />
            <span>保存失败</span>
            <button class="retry-link" @click="$emit('retry', message)">重试</button>
          </div>
        </div>

        <AnswerMetaBar
          v-model="showResults"
          v-model:tab="activeMetaTab"
          :citation-count="resolvedCitations.length"
          :total-time="totalTimeLabel"
          :total-tokens="totalTokensLabel"
          :memory-preview="message.qaStats?.memory_summary_preview || ''"
          :memory-injected="message.qaStats?.memory_related_injected ?? 0"
          :memory-mode="message.qaStats?.memory_relevance_mode || ''"
          :process-rows="processRows"
          :time-parts="timeParts"
          :token-parts="tokenParts"
        >
          <template #actions>
            <template v-if="!isStreaming">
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
                @click="$emit('copy', displayAnswer || message.content)"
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
            </template>
          </template>
          <template #sources>
            <CitationsList
              embedded
              :citations="resolvedCitations"
              :search-time-ms="searchTimeMs"
              :highlighted-index="highlightedDocIndex"
              @card-click="onCardClick"
            />
          </template>
        </AnswerMetaBar>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { ThumbsUp, ThumbsDown, Copy, RotateCcw, AlertCircle } from 'lucide-vue-next'
import ReasoningBlock from './ReasoningBlock.vue'
import AnswerMetaBar from './AnswerMetaBar.vue'
import CitationsList from './CitationsList.vue'
import MarkdownPreview from './MarkdownPreview.vue'
import { repairAnswerCitations } from '../../utils/citationRepair'
import { parentInjectDescription, parentInjectLabel, resolveParentInjectMode } from '../../utils/parentInject'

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
  memClick: []
  resultClick: [index: number, message?: AnyRecord]
}>()

const isUserMessage = computed(() => {
  return props.message.role === 'user' || props.message.type === 'question'
})

const isGenerationFailed = computed(() => (
  props.message.generationOutcome === 'error' || Boolean(props.message.qaStats?.generation_failed)
))

const reasoningText = computed(() => (
  props.message.thought_content || props.message.reasoningContent || ''
))

const displayAnswer = computed(() => {
  const stats = props.message.qaStats
  const memoryUsed = Boolean(
    stats?.memory_used ||
    stats?.memory_summary_preview ||
    stats?.memory_context_used ||
    (stats?.memory_related_injected ?? 0) > 0
  )
  return repairAnswerCitations(
    props.message.content || '',
    reasoningText.value,
    memoryUsed,
  )
})

const showResults = computed({
  get: () => Boolean(props.message.showResults),
  set: (value: boolean) => {
    props.message.showResults = value
  }
})

const activeMetaTab = computed({
  get: () => props.message.metaTab || 'metrics',
  set: (value: string) => {
    props.message.metaTab = value
  }
})

const showReasoning = computed({
  get: () => props.message.showReasoning !== false,
  set: (value: boolean) => {
    props.message.showReasoning = value
  }
})

const derivedElapsedSeconds = computed<number>(() => {
  if (props.message.pipelineElapsedSeconds) return props.message.pipelineElapsedSeconds
  const stats = props.message.qaStats
  if (stats?.reasoning_time) return Math.round(stats.reasoning_time)
  return stats?.total_time ? Math.round(stats.total_time) : 0
})

const hasReasoning = computed(() => Boolean(reasoningText.value))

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

const processRows = computed(() => {
  const stats = props.message.qaStats
  if (!stats) return []
  const rows: Array<{ key: string; val: string }> = []
  if (stats.generation_failed) {
    rows.push({ key: '生成结果', val: '失败' })
    if (stats.error) {
      rows.push({ key: '失败原因', val: String(stats.error) })
    }
  }
  if (stats.rewrite_applied != null) {
    rows.push({
      key: '规划检索',
      val: stats.rewrite_applied ? '已根据对话生成检索句' : '直接使用原问题检索',
    })
  }
  if (stats.parent_context_applied) {
    const mode = resolveParentInjectMode(stats.parent_stats)
    rows.push({
      key: parentInjectLabel(mode),
      val: parentInjectDescription(mode),
    })
  }
  return rows
})

const totalTimeLabel = computed(() => {
  const total = props.message.qaStats?.total_time
  return total != null ? formatSeconds(total) : ''
})

const totalTokensLabel = computed(() => {
  const pipeline = tokenParts.value.find(part => part.key === 'pipeline_total')
  if (pipeline) return pipeline.value
  const total = tokenParts.value.find(part => part.key === 'answer_total')
  return total?.value || ''
})

const onCitationClick = (event: Event) => {
  const target = event.target as HTMLElement
  if (target.closest('.citation-mem')) {
    emit('memClick')
    return
  }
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

.user-turn {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  max-width: 85%;
}

.assistant-row {
  justify-content: flex-start;
}

.assistant-container {
  width: 100%;
}

.question-bubble {
  max-width: 100%;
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
  font-size: var(--text-base);
  line-height: 1.6;
  white-space: pre-wrap;
}

.status-error {
  margin-top: 8px;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--ink-300);
}

.status-error-inline {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-base);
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

@keyframes blink {
  0%, 50% { opacity: 1; }
  51%, 100% { opacity: 0; }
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
</style>
