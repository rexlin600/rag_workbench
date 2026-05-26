<template>
  <div
    class="citation-card"
    :class="{ 'is-highlighted': highlighted }"
    :title="contentSnippet"
    @click="$emit('click', index - 1)"
  >
    <!-- Header: index badge, doc name, score -->
    <div class="card-header">
      <div class="header-left">
        <span class="index-badge">{{ index }}</span>
        <span class="doc-title">{{ docName }}</span>
      </div>
      <span
        v-if="displayScore !== '-'"
        class="chip chip-success chip-mono"
      >
        {{ displayScore }}
      </span>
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
  const str = num.toString()
  if (str.includes('.')) {
    return str.replace(/\.?0+$/, '')
  }
  return str
}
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
  justify-content: space-between;
  gap: 8px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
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
</style>
