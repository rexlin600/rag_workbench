<template>
  <div
    class="citation-card"
    :class="{ 'is-highlighted': highlighted }"
    :title="contentSnippet"
    @click="$emit('click', index - 1)"
  >
    <!-- Header: index badge + score -->
    <div class="card-header">
      <span class="index-badge">{{ index }}</span>
      <span class="doc-title">{{ docName }}</span>
      <span
        v-if="displayScore !== '-'"
        class="chip chip-success chip-mono score-chip"
      >
        {{ displayScore }}
      </span>
    </div>

    <!-- Badge row: parent chunk injection -->
    <div v-if="parentInjected" class="grading-row">
      <span
        class="grading-badge badge-window"
        :title="parentInjectBadgeTitle(parentInjectMode)"
      >{{ parentInjectLabel(parentInjectMode) }}</span>
    </div>

    <!-- Matched child snippet (search hit) -->
    <p v-if="parentInjected && childSnippet" class="child-snippet" :title="parentInjectMode === 'full' ? '向量召回命中片段' : '向量召回命中片段（窗口中心）'">
      {{ childSnippet }}
    </p>

    <!-- Content snippet: parent content (2 lines max) -->
    <p class="content-snippet">
      {{ contentSnippet || '暂无内容' }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  parentInjectBadgeTitle,
  parentInjectLabel,
  resolveParentInjectMode,
} from '../../utils/parentInject'

const props = defineProps<{
  index: number
  citation: Record<string, any>
  highlighted?: boolean
}>()

defineEmits<{
  click: [index: number]
}>()

const docName = computed(() => {
  return props.citation.title || props.citation.metadata?.title || `#${props.citation.id || props.citation.doc_id || ''}`
})

const contentSnippet = computed(() => {
  const c = props.citation
  if (c.content?.trim()) return c.content
  if (c.raw_content?.trim()) return c.raw_content
  if (c.custom_fields?.text?.trim()) return c.custom_fields.text
  if (c.metadata?.text?.trim()) return c.metadata.text
  return ''
})

// eslint-disable-next-line @typescript-eslint/no-unused-vars
const hasRerankScore = computed(() => props.citation.rerank_score != null)

const displayScore = computed(() => {
  if (props.citation.rerank_score != null) {
    return formatFloat(props.citation.rerank_score)
  }
  if (props.citation.score != null) {
    return formatFloat(props.citation.score)
  }
  return '-'
})

const formatFloat = (num: number): string => {
  return num.toFixed(3).replace(/\.?0+$/, '')
}

const parentInjected = computed(() => !!props.citation.custom_fields?.parent_injected)
const parentInjectMode = computed(() => resolveParentInjectMode(props.citation.custom_fields))
const childSnippet = computed(() => {
  const c = props.citation.custom_fields?.child_content as string | undefined
  return c?.trim() ? c.slice(0, 60) + (c.length > 60 ? '…' : '') : ''
})
</script>

<style scoped>
.citation-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease-out), 
              box-shadow var(--dur-fast) var(--ease-out), 
              transform var(--dur-fast) var(--ease-out);
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-height: 84px;
  position: relative;
  overflow: hidden;
}

.citation-card:hover {
  border-color: var(--border-strong);
}

.citation-card.is-highlighted {
  border-color: var(--ink-950);
  box-shadow: var(--shadow-sm);
  transform: translateY(-1px);
  z-index: 1;
}

.card-header {
  display: flex;
  align-items: center;
  gap: 6px;
}

.grading-row {
  display: flex;
  align-items: center;
  margin-top: 2px;
}

.score-chip {
  margin-left: auto;
  flex-shrink: 0;
}

.index-badge {
  display: inline-grid;
  place-items: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  background: var(--ink-950);
  color: var(--ink-0);
  border-radius: 4px;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: 600;
  flex-shrink: 0;
}

.doc-title {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--fg-strong);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
  flex-shrink: 1;
}

.content-snippet {
  font-size: var(--text-sm);
  line-height: var(--leading-base);
  color: var(--fg-muted);
  margin: 0;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

/* Ensure chip font size matches the prototype */
.chip {
  font-size: var(--text-xs);
  padding: 1px 6px;
}

.grading-badge {
  font-size: var(--text-xs);
  font-weight: 700;
  padding: 1px 4px;
  border-radius: 4px;
  border: 1px solid;
  flex-shrink: 0;
  white-space: nowrap;
}

.badge-window {
  background: #ecfeff;
  color: #0e7490;
  border-color: #a5f3fc;
}

.child-snippet {
  font-size: var(--text-xs);
  color: var(--fg-subtle);
  margin: 0;
  padding: 3px 6px;
  background: var(--ink-50);
  border-radius: var(--radius-sm);
  border-left: 2px solid var(--border-soft);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-style: italic;
}
</style>
