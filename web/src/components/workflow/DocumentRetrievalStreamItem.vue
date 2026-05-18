<template>
  <div class="stream-item-container">
    <AnswerPrelude>
      <template #citations>
        <div v-if="currentStreamSearchResults" class="citations-list">
          <button
            class="citations-toggle-btn group"
            @click="onToggleStreamResults()"
          >
            <div class="citations-label">
              <BookOpen :size="14" class="icon" />
              <span class="text">知识来源</span>
            </div>

            <span class="citations-summary">
              找到 {{ currentStreamSearchResults?.results?.length || 0 }} 条相关依据
            </span>

            <ChevronDown
              :size="12"
              class="toggle-icon"
              :class="{ 'is-expanded': showCurrentStreamResults }"
            />
          </button>

          <div v-if="showCurrentStreamResults && (currentStreamSearchResults?.results?.length || 0) > 0" class="citations-grid">
            <CitationCard
              v-for="(result, idx) in currentStreamSearchResults?.results || []"
              :key="result.id || idx"
              :index="idx + 1"
              :citation="result"
              :highlighted="highlightedDocIndex === idx + 1"
              @click="onResultClick(idx)"
            />
          </div>
        </div>
      </template>

      <template #reasoning>
        <div v-if="currentStreamReasoning" class="reasoning-block">
          <div class="reasoning-container">
            <div class="reasoning-header">
              <div class="reasoning-label">
                <Lightbulb :size="14" class="icon" />
                <span>深度思考</span>
              </div>
              <span class="reasoning-count">
                {{ formatNumber(currentStreamReasoning.length) }} 字符
              </span>
              <span class="status-tag">实时更新中</span>
            </div>

            <div
              ref="reasoningContentRef"
              class="reasoning-content"
            >
              {{ currentStreamReasoning }}
            </div>
          </div>
        </div>
      </template>
    </AnswerPrelude>

    <!-- AI 回答中 (Answer Body) -->
    <div class="answer-section">
      <div v-if="currentStreamAnswer" class="answer-wrapper">
        <div class="answer-body">
          <div class="message-text prose prose-sm max-w-none" @click="onCitationClick($event)">
            <div v-html="renderedStreamMarkdown"></div><span class="streaming-cursor"></span>
          </div>
        </div>
      </div>
      
      <!-- Skeleton / Loading -->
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
          <span class="text">生成中...</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { BookOpen, ChevronDown, Lightbulb } from 'lucide-vue-next'
import AnswerPrelude from '../chat/AnswerPrelude.vue'
import CitationCard from '../chat/CitationCard.vue'

marked.setOptions({ breaks: true, gfm: true })

const normalizeMarkdown = (content: string) => {
  return (content || '')
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
}

const renderMarkdown = (content: string) => {
  let html = marked(normalizeMarkdown(content)) as string
  const citationRegex = /\[doc:(\d+)\]|\bdoc:(\d+)\b|\[mem\]/gi
  html = html.replace(citationRegex, (match, p1, p2) => {
    if (/^\[mem\]$/i.test(match)) {
      return `<span class="inline-flex items-center justify-center text-indigo-600 bg-indigo-50 px-1 rounded-sm text-[10px] font-bold mx-0.5 align-top mt-0.5 select-none" title="引用记忆">[mem]</span>`
    }
    const index = p1 || p2
    return `<span class="citation-anchor inline-flex items-center justify-center cursor-pointer text-indigo-600 bg-indigo-50 hover:bg-indigo-100 px-1 rounded-sm text-[10px] font-bold mx-0.5 align-top mt-0.5 transition-colors select-none" data-index="${index}" title="点击查看详情">[${index}]</span>`
  })
  return DOMPurify.sanitize(html, {
    FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'link', 'meta'],
    FORBID_ATTR: ['style']
  })
}

type AnyItem = Record<string, any>

const props = defineProps<{
  currentStreamSearchResults: AnyItem | null
  showCurrentStreamResults: boolean
  onToggleStreamResults: () => void
  highlightedDocIndex: number
  getResultContent: (result: AnyItem) => string
  isRerankResult: (results: AnyItem) => boolean
  formatFloat: (value: number) => string
  currentStreamReasoning: string
  formatNumber: (value: string | number) => string
  currentStreamAnswer: string
  onCitationClick: (event: Event) => void
  onResultClick: (index: number) => void
}>()

const reasoningContentRef = ref<HTMLElement | null>(null)

const renderedStreamMarkdown = computed(() => {
  if (!props.currentStreamAnswer) return ''
  return renderMarkdown(props.currentStreamAnswer)
})

watch(
  () => props.currentStreamReasoning,
  async () => {
    await nextTick()
    const el = reasoningContentRef.value
    if (!el) return
    el.scrollTop = el.scrollHeight
  }
)
</script>

<style scoped>
.stream-item-container {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* Citations List Styles */
.citations-list {
  margin-bottom: 4px;
}

.citations-toggle-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  background: none;
  border: none;
  padding: 4px 0;
  cursor: pointer;
  user-select: none;
  width: 100%;
}

.citations-label {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  background: var(--ink-50);
  color: var(--ink-600);
  border-radius: var(--radius-md);
  transition: background var(--dur-fast);
}

.citations-toggle-btn:hover .citations-label {
  background: var(--ink-100);
}

.citations-label .text {
  font-weight: 700;
  font-size: var(--text-xs);
  letter-spacing: 0.02em;
}

.citations-summary {
  font-weight: 500;
  color: var(--fg-muted);
  font-size: var(--text-xs);
}

.toggle-icon {
  color: var(--fg-subtle);
  transition: transform var(--dur-fast), color var(--dur-fast);
}

.citations-toggle-btn:hover .toggle-icon {
  color: var(--ink-500);
}

.toggle-icon.is-expanded {
  transform: rotate(180deg);
}

.citations-grid {
  display: grid;
  grid-template-columns: repeat(1, 1fr);
  gap: 8px;
  margin-top: 8px;
  margin-bottom: 8px;
}

@media (min-width: 640px) {
  .citations-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (min-width: 1024px) {
  .citations-grid {
    grid-template-columns: repeat(4, 1fr);
  }
}

/* Reasoning Block Styles */
.reasoning-block {
  margin-bottom: 4px;
}

.reasoning-container {
  padding-left: 14px;
  border-left: 2px solid var(--border-soft);
  transition: border-color var(--dur-fast);
}

.reasoning-container:hover {
  border-left-color: var(--ink-300);
}

.reasoning-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.reasoning-label {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--ink-600);
  font-weight: 600;
  font-size: var(--text-xs);
}

.reasoning-label .icon {
  color: var(--ink-500);
}

.reasoning-count {
  font-size: 10px;
  font-family: var(--font-mono);
  color: var(--fg-subtle);
  background: var(--ink-50);
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  font-weight: 500;
}

.status-tag {
  font-size: 10px;
  color: var(--fg-subtle);
  margin-left: 4px;
}

.reasoning-content {
  max-height: 224px;
  overflow-y: auto;
  padding: 12px;
  background: var(--bg-surface-2);
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-lg);
  font-size: 12px;
  color: var(--fg-muted);
  font-style: italic;
  white-space: pre-wrap;
  line-height: 1.6;
  box-shadow: var(--shadow-xs);
}

/* Answer Body Styles */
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

.message-text :deep(p) { margin-top: 0; margin-bottom: 0.75em; }
.message-text :deep(p:last-child) { margin-bottom: 0; }
.message-text :deep(h1), .message-text :deep(h2), .message-text :deep(h3) { font-weight: 600; margin-top: 1em; margin-bottom: 0.4em; line-height: 1.25; }
.message-text :deep(h1) { font-size: 1.5em; }
.message-text :deep(h2) { font-size: 1.25em; }
.message-text :deep(h3) { font-size: 1.125em; }
.message-text :deep(code) { background-color: #f3f4f6; border-radius: 0.25rem; font-size: 0.875em; padding: 0.125rem 0.25rem; }
.message-text :deep(pre) { background-color: #f3f4f6; border-radius: 0.375rem; font-size: 0.875em; line-height: 1.5; margin-top: 0; margin-bottom: 0.75em; overflow-x: auto; padding: 0.75rem; }
.message-text :deep(pre code) { background-color: transparent; padding: 0; }
.message-text :deep(ul), .message-text :deep(ol) { margin-top: 0; margin-bottom: 0.75em; padding-left: 1.5em; }
.message-text :deep(li) { margin-top: 0.25em; margin-bottom: 0.25em; }
.message-text :deep(blockquote) { border-left: 4px solid #d1d5db; color: #6b7280; font-style: italic; margin: 0 0 0.75em 0; padding-left: 1em; }
.message-text :deep(table) { border-collapse: collapse; width: 100%; margin-bottom: 0.75em; }
.message-text :deep(table th), .message-text :deep(table td) { border: 1px solid #e5e7eb; padding: 0.5rem; text-align: left; }
.message-text :deep(table th) { background-color: #f9fafb; font-weight: 600; }
.message-text :deep(a) { color: #2563eb; text-decoration: underline; }
.message-text :deep(hr) { border-color: #e5e7eb; margin: 1em 0; }
.message-text :deep(strong) { font-weight: 600; }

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

/* Loading State */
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
