<template>
  <div v-if="citations && citations.length > 0" class="citations-list">
    <button
      class="citations-toggle-btn group"
      @click="expanded = !expanded"
    >
      <div class="citations-label">
        <BookOpen :size="14" class="icon" />
        <span class="text">知识来源</span>
      </div>

      <span class="citations-summary">找到 {{ citations.length }} 条检索依据</span>
      <span
        v-if="cragRounds"
        class="crag-badge"
        :title="`触发 CRAG 纠错，共执行 ${cragRounds} 轮重检索`"
      >CRAG ×{{ cragRounds }}</span>

      <ChevronDown
        :size="12"
        class="toggle-icon"
        :class="{ 'is-expanded': expanded }"
      />

      <span v-if="searchTimeMs" class="search-time">
        耗时 {{ searchTimeMs }}ms
      </span>
    </button>

    <div v-if="expanded" class="citations-grid">
      <CitationCard
        v-for="(citation, idx) in citations"
        :key="citation.id ?? idx"
        :index="idx + 1"
        :citation="citation"
        :highlighted="highlightedIndex === idx + 1"
        @click="onCardClick"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { BookOpen, ChevronDown } from 'lucide-vue-next'
import CitationCard from './CitationCard.vue'

defineProps<{
  citations: Array<Record<string, any>>
  model?: string
  searchTimeMs?: number | null
  highlightedIndex?: number | null
  cragRounds?: number | null
}>()

const emit = defineEmits<{
  cardClick: [index: number]
}>()

const expanded = ref(false)

const onCardClick = (index: number) => {
  emit('cardClick', index)
}
</script>

<style scoped>
.citations-list {
  margin-bottom: 12px;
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

.crag-badge {
  display: inline-flex;
  align-items: center;
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 10px;
  font-weight: 700;
  background: #fff7ed;
  color: #c2410c;
  border: 1px solid #fed7aa;
  white-space: nowrap;
  cursor: default;
}

.search-time {
  margin-left: auto;
  font-size: 10px;
  font-family: var(--font-mono);
  color: var(--fg-subtle);
  background: var(--bg-surface-2);
  padding: 2px 6px;
  border-radius: var(--radius-sm);
  font-weight: 500;
  border: 1px solid var(--border-soft);
}

.citations-grid {
  display: grid;
  grid-template-columns: repeat(1, 1fr);
  gap: 8px;
  margin-top: 8px;
  margin-bottom: 16px;
}

@media (min-width: 640px) {
  .citations-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (min-width: 1024px) {
  .citations-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}
</style>
