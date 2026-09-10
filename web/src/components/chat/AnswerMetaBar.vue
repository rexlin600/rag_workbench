<template>
  <div class="meta-bar">
    <div class="meta-row">
      <button
        v-if="summaryParts.length"
        type="button"
        class="meta-summary"
        @click="expanded = !expanded"
      >
        <span
          v-for="(part, index) in summaryParts"
          :key="part"
          class="meta-part"
        >
          <span v-if="index > 0" class="meta-dot">·</span>
          {{ part }}
        </span>
        <ChevronDown
          :size="12"
          class="toggle-icon"
          :class="{ 'is-expanded': expanded }"
        />
      </button>
      <div v-else class="meta-summary-spacer"></div>
      <div class="meta-actions">
        <slot name="actions"></slot>
      </div>
    </div>

    <div v-if="expanded && tabs.length" class="meta-panel">
      <div v-if="tabs.length > 1" class="meta-tabs">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          type="button"
          class="meta-tab"
          :class="{ 'is-active': activeTab === tab.id }"
          @click.stop.prevent="selectTab(tab.id)"
        >
          {{ tab.label }}
        </button>
      </div>

      <div v-if="activeTab === 'sources'" class="meta-pane">
        <slot name="sources"></slot>
      </div>

      <div v-if="activeTab === 'memory'" class="meta-pane">
        <div v-if="memoryPreview" class="memory-full">{{ memoryPreview }}</div>
        <div class="memory-meta">
          注入 {{ memoryInjected }} 轮 · 模式: {{ memoryMode || 'none' }}
        </div>
      </div>

      <div v-if="activeTab === 'metrics'" class="meta-pane">
        <div v-if="processRows.length" class="metrics-section">
          <div class="metrics-title tone-process">处理流程</div>
          <div class="process-list">
            <div
              v-for="row in processRows"
              :key="row.key"
              class="process-card"
              :class="processToneClass(row.key)"
            >
              <span class="process-key">{{ row.key }}</span>
              <span class="process-val">{{ row.val }}</span>
            </div>
          </div>
        </div>
        <div v-if="timeParts.length" class="metrics-section">
          <div class="metrics-title tone-time">耗时</div>
          <div class="metrics-chips">
            <span
              v-for="part in timeParts"
              :key="`t-${part.key}`"
              class="stat-chip"
              :class="`chip-${part.key}`"
            >
              <span class="stat-label">{{ part.label }}</span>
              <span class="stat-value">{{ part.value }}</span>
            </span>
          </div>
        </div>
        <div v-if="tokenParts.length" class="metrics-section">
          <div class="metrics-title tone-token">Tokens</div>
          <div class="metrics-chips">
            <span
              v-for="part in tokenParts"
              :key="`k-${part.key}`"
              class="stat-chip"
              :class="`chip-${part.key}`"
            >
              <span class="stat-label">{{ part.label }}</span>
              <span class="stat-value">{{ part.value }}</span>
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { ChevronDown } from 'lucide-vue-next'

type MetaTab = 'sources' | 'memory' | 'metrics'
type StatPart = { key: string; label: string; value: string }
type ProcessRow = { key: string; val: string }

const props = withDefaults(defineProps<{
  citationCount?: number
  totalTime?: string
  totalTokens?: string
  memoryPreview?: string
  memoryInjected?: number
  memoryMode?: string
  processRows?: ProcessRow[]
  timeParts?: StatPart[]
  tokenParts?: StatPart[]
}>(), {
  citationCount: 0,
  totalTime: '',
  totalTokens: '',
  memoryPreview: '',
  memoryInjected: 0,
  memoryMode: '',
  processRows: () => [],
  timeParts: () => [],
  tokenParts: () => [],
})

const expanded = defineModel<boolean>({ default: false })
const activeTab = defineModel<MetaTab>('tab', { default: 'metrics' })

function selectTab(tab: MetaTab) {
  activeTab.value = tab
}

function processToneClass(key: string): string {
  if (key.includes('失败') || key.includes('生成结果')) return 'is-danger'
  if (key.includes('规划')) return 'is-rewrite'
  if (key.includes('窗口') || key.includes('父块')) return 'is-window'
  return 'is-default'
}

const summaryParts = computed(() => {
  const parts: string[] = []
  if (props.citationCount > 0) parts.push(`${props.citationCount} 条依据`)
  if (props.totalTime) parts.push(props.totalTime)
  if (props.totalTokens) parts.push(props.totalTokens)
  return parts
})

const tabs = computed(() => {
  const next: Array<{ id: MetaTab; label: string }> = []
  if (props.processRows.length || props.timeParts.length || props.tokenParts.length) {
    next.push({ id: 'metrics', label: '处理与指标' })
  }
  if (props.memoryPreview) next.push({ id: 'memory', label: '记忆' })
  if (props.citationCount > 0) next.push({ id: 'sources', label: '原文依据' })
  return next
})

watch(tabs, (next) => {
  if (!next.some(tab => tab.id === activeTab.value)) {
    activeTab.value = next[0]?.id ?? 'metrics'
  }
}, { immediate: true })
</script>

<style scoped>
.meta-bar {
  margin-top: 10px;
}

.meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 4px;
}

.meta-summary {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  text-align: left;
  font-size: var(--text-xs);
  color: var(--fg-muted);
}

.meta-summary:hover {
  color: var(--fg-strong);
}

.meta-part {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  font-family: var(--font-mono);
}

.meta-dot {
  color: var(--fg-subtle);
  font-weight: 500;
}

.meta-summary-spacer {
  flex: 1;
}

.toggle-icon {
  color: var(--fg-subtle);
  transition: transform var(--dur-fast);
}

.toggle-icon.is-expanded {
  transform: rotate(180deg);
}

.meta-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}

.meta-panel {
  margin-top: 8px;
  padding: 12px 14px;
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-md);
  background: var(--bg-surface);
}

.meta-tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 12px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--border-soft);
}

.meta-tab {
  padding: 4px 10px;
  border: none;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--fg-muted);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
}

.meta-tab.is-active {
  background: var(--accent-50);
  color: var(--accent-700);
}

.meta-pane {
  min-width: 0;
  min-height: 72px;
}

.memory-full {
  font-size: var(--text-xs);
  color: var(--fg-default);
  line-height: 1.6;
  white-space: pre-wrap;
}

.memory-meta {
  margin-top: 6px;
  font-size: var(--text-xs);
  color: var(--fg-muted);
}

.metrics-section + .metrics-section {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border-soft);
}

.metrics-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.metrics-title::before {
  content: '';
  width: 3px;
  height: 12px;
  border-radius: 999px;
  background: currentColor;
}

.metrics-title.tone-process { color: var(--success-700); }
.metrics-title.tone-time { color: var(--warn-800); }
.metrics-title.tone-token { color: var(--accent-700); }

.process-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.process-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
}

.process-card.is-rewrite {
  background: var(--success-50);
  border-color: var(--success-100);
}

.process-card.is-window {
  background: #eff6ff;
  border-color: var(--accent-100);
}

.process-card.is-danger {
  background: var(--danger-50);
  border-color: var(--danger-100);
}

.process-card.is-default {
  background: var(--ink-50);
  border-color: var(--border-soft);
}

.process-key {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.process-card.is-rewrite .process-key { color: var(--success-700); }
.process-card.is-window .process-key { color: var(--accent-700); }
.process-card.is-danger .process-key { color: var(--danger-700); }
.process-card.is-default .process-key { color: var(--fg-muted); }

.process-val {
  font-size: var(--text-xs);
  font-weight: 600;
  line-height: 1.5;
  color: var(--fg-strong);
}

.metrics-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.stat-chip {
  display: inline-flex;
  flex-direction: column;
  gap: 1px;
  min-width: 72px;
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-soft);
  background: var(--ink-50);
}

.stat-chip .stat-label {
  color: var(--fg-muted);
}

.stat-label {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.stat-value {
  font-size: 13px;
  font-weight: 700;
  font-family: var(--font-mono);
  color: var(--fg-strong);
  line-height: 1.3;
}

.chip-search,
.chip-input {
  background: var(--accent-50);
  border-color: var(--accent-100);
}
.chip-search .stat-label,
.chip-input .stat-label { color: var(--accent-700); }

.chip-rerank {
  background: var(--success-50);
  border-color: var(--success-100);
}
.chip-rerank .stat-label { color: var(--success-700); }

.chip-reasoning {
  background: var(--ext-json-bg);
  border-color: var(--ext-json-bg);
}
.chip-reasoning .stat-label { color: var(--ext-json-fg); }

.chip-generation,
.chip-output {
  background: var(--warn-50);
  border-color: var(--warn-100);
}
.chip-generation .stat-label,
.chip-output .stat-label { color: var(--warn-800); }

.chip-total,
.chip-answer_total,
.chip-pipeline_total {
  background: var(--ink-50);
  border-color: var(--ink-200);
}
.chip-total .stat-label,
.chip-answer_total .stat-label,
.chip-pipeline_total .stat-label { color: var(--ink-700); }

.chip-pipeline_total {
  background: var(--success-50);
  border-color: var(--success-100);
}
.chip-pipeline_total .stat-label { color: var(--success-700); }

@media (max-width: 640px) {
  .meta-row {
    flex-direction: column;
    align-items: flex-start;
  }

  .meta-actions {
    width: 100%;
    justify-content: flex-end;
    padding-top: 4px;
    border-top: 1px solid var(--border-soft);
  }
}
</style>
