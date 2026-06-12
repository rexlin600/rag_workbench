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

    <!-- Grading badge row -->
    <div v-if="gradingLabel" class="grading-row">
      <span
        class="grading-badge"
        :class="gradingClass"
        :title="gradingTitle"
      >{{ gradingText }}</span>
    </div>

    <!-- Content snippet (2 lines max) -->
    <p class="content-snippet">
      {{ contentSnippet || '暂无内容' }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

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

const gradingLabel = computed(() => props.citation.custom_fields?.grading_label as string | undefined)

const gradingText = computed(() => {
  const map: Record<string, string> = {
    relevant: '相关',
    partially_relevant: '部分相关',
    irrelevant: '无关',
  }
  return gradingLabel.value ? (map[gradingLabel.value] ?? gradingLabel.value) : ''
})

const gradingClass = computed(() => ({
  'grading-relevant': gradingLabel.value === 'relevant',
  'grading-partial': gradingLabel.value === 'partially_relevant',
  'grading-irrelevant': gradingLabel.value === 'irrelevant',
}))

const gradingTitle = computed(() => {
  const score = props.citation.custom_fields?.grading_score
  return score != null ? `分级置信度: ${Number(score).toFixed(2)}` : undefined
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
  font-size: 10px;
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
  font-size: 10px;
  padding: 1px 6px;
}

.grading-badge {
  font-size: 9px;
  font-weight: 700;
  padding: 1px 4px;
  border-radius: 4px;
  border: 1px solid;
  flex-shrink: 0;
  white-space: nowrap;
}

.grading-relevant {
  background: #f0fdf4;
  color: #15803d;
  border-color: #bbf7d0;
}

.grading-partial {
  background: #fefce8;
  color: #a16207;
  border-color: #fef08a;
}

.grading-irrelevant {
  background: #fef2f2;
  color: #b91c1c;
  border-color: #fecaca;
}
</style>
