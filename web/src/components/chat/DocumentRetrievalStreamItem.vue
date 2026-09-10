<template>
  <div class="stream-item-container">
    <ReasoningBlock
      v-if="currentStreamReasoning"
      v-model="reasoningExpanded"
      :content="currentStreamReasoning"
      :elapsed-seconds="streamElapsedSeconds"
      :is-streaming="true"
      :has-answer="!!currentStreamAnswer"
    />

    <div class="answer-section">
      <div v-if="currentStreamAnswer" class="answer-wrapper">
        <div class="answer-body">
          <div class="message-text" @click="onCitationClick($event)">
            <MarkdownPreview :content="displayStreamAnswer" :enable-citations="true" />
            <span class="streaming-cursor"></span>
          </div>
        </div>
      </div>

      <div v-else class="loading-state">
        <div class="skeleton-card">
          <div class="skeleton-line" style="width: 82%"></div>
          <div class="skeleton-line" style="width: 68%"></div>
          <div class="skeleton-line" style="width: 40%"></div>
        </div>
        <div class="loading-indicator">
          <span class="dots">
            <span class="dot"></span>
            <span class="dot"></span>
            <span class="dot"></span>
          </span>
          <span class="text">正在生成回答</span>
        </div>
      </div>
    </div>

    <CitationsList
      v-if="currentStreamAnswer && streamCitations.length"
      :model-value="showCurrentStreamResults"
      :citations="streamCitations"
      :highlighted-index="highlightedDocIndex"
      @update:model-value="onStreamResultsChange"
      @card-click="onResultClick"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import ReasoningBlock from './ReasoningBlock.vue'
import CitationsList from './CitationsList.vue'
import MarkdownPreview from './MarkdownPreview.vue'
import { repairAnswerCitations } from '../../utils/citationRepair'

type AnyItem = Record<string, any>

const props = withDefaults(defineProps<{
  currentStreamSearchResults: AnyItem | null
  showCurrentStreamResults: boolean
  onToggleStreamResults: () => void
  highlightedDocIndex: number
  currentStreamReasoning: string
  currentStreamAnswer: string
  onCitationClick: (event: Event) => void
  onResultClick: (index: number) => void
  streamElapsedSeconds: number
}>(), {
  currentStreamSearchResults: null,
})

const reasoningExpanded = ref(true)

const streamCitations = computed(() => {
  const results = props.currentStreamSearchResults?.results
  return Array.isArray(results) ? results : []
})

const displayStreamAnswer = computed(() => repairAnswerCitations(
  props.currentStreamAnswer || '',
  props.currentStreamReasoning || '',
  true,
))

const onStreamResultsChange = (value: boolean) => {
  if (value !== props.showCurrentStreamResults) {
    props.onToggleStreamResults()
  }
}
</script>

<style scoped>
.stream-item-container {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.answer-section {
  display: flex;
  justify-content: flex-start;
}

.answer-wrapper {
  max-width: 90%;
  width: 100%;
}

.answer-body {
  background: var(--bg-surface);
  color: var(--fg-default);
  padding: 14px 16px;
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
}

.message-text {
  font-size: var(--text-md);
  line-height: 1.6;
  color: var(--fg-default);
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

.loading-state {
  max-width: 85%;
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.skeleton-card {
  padding: 16px;
  background: var(--bg-surface);
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-lg);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.skeleton-line {
  height: 12px;
  background: var(--ink-100);
  border-radius: 4px;
  position: relative;
  overflow: hidden;
}

.skeleton-line::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.5), transparent);
  animation: shimmer 1.6s linear infinite;
}

@keyframes shimmer {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}

.loading-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 8px;
  color: var(--fg-subtle);
}

.dots {
  display: flex;
  gap: 2px;
}

.dots .dot {
  width: 4px;
  height: 4px;
  background: var(--ink-400);
  border-radius: 50%;
  animation: bounce 1.4s infinite ease-in-out both;
}

.dots .dot:nth-child(1) { animation-delay: -0.32s; }
.dots .dot:nth-child(2) { animation-delay: -0.16s; }

@keyframes bounce {
  0%, 80%, 100% { transform: scale(0); }
  40% { transform: scale(1.0); }
}

.loading-indicator .text {
  font-size: var(--text-xs);
}
</style>
