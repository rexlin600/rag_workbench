<template>
  <span v-if="value !== null && value !== undefined" :class="['score-chip', scoreClass]">
    {{ (value * 100).toFixed(1) }}%
  </span>
  <span v-else class="score-chip is-empty">—</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ value: number | null | undefined }>()

const scoreClass = computed(() => {
  if (props.value === null || props.value === undefined) return 'is-empty'
  if (props.value >= 0.7) return 'is-good'
  if (props.value >= 0.4) return 'is-mid'
  return 'is-bad'
})
</script>

<style scoped>
.score-chip {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: var(--text-base);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.is-good  { background: #dcfce7; color: #16a34a; }
.is-mid   { background: #fef9c3; color: #ca8a04; }
.is-bad   { background: #fee2e2; color: #dc2626; }
.is-empty { background: #f3f4f6; color: #9ca3af; }
</style>
