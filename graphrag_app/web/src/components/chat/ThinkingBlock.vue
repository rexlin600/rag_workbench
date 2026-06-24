<template>
  <div v-if="steps.length > 0" class="thinking-block">
    <div class="thinking-container">
      <button type="button" class="thinking-toggle" @click="toggle">
        <span class="thinking-label">
          {{ isStreaming && !hasAnswer ? '思考中' : `已思考 ${elapsedSeconds} 秒` }}
        </span>
        <ChevronDown :size="12" class="toggle-icon" :class="{ 'is-expanded': !collapsed }" />
      </button>
      <div v-if="!collapsed" class="thinking-steps">
        <div v-for="(step, i) in steps" :key="i" class="step-line">{{ step }}</div>
        <div v-if="isStreaming && !hasAnswer" class="step-line step-pending">...</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { ChevronDown } from 'lucide-vue-next'

const props = withDefaults(defineProps<{
  steps: string[]
  elapsedSeconds: number
  isStreaming?: boolean
  hasAnswer?: boolean
}>(), {
  isStreaming: false,
  hasAnswer: false,
})

// 默认展开（流式中）；答案出现后自动折叠
const collapsed = ref(props.hasAnswer || !props.isStreaming)

watch(() => props.hasAnswer, (val) => {
  if (val) collapsed.value = true
})

function toggle() {
  collapsed.value = !collapsed.value
}
</script>

<style scoped>
.thinking-block {
  margin-bottom: 14px;
}

.thinking-container {
  padding-left: 14px;
  border-left: 2px solid var(--border-soft);
  transition: border-color var(--dur-fast);
}

.thinking-container:hover {
  border-left-color: var(--ink-300);
}

.thinking-toggle {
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

.thinking-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-600);
}

.toggle-icon {
  color: var(--fg-muted);
  transition: transform var(--dur-fast);
}

.toggle-icon.is-expanded {
  transform: rotate(180deg);
}

.thinking-steps {
  margin-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.step-line {
  font-size: 12px;
  color: var(--fg-muted);
  line-height: 1.6;
  padding: 1px 0;
}

.step-pending {
  color: var(--fg-subtle);
  font-style: italic;
}
</style>
