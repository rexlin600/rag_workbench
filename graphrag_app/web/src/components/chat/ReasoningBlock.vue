<template>
  <div v-if="content" class="reasoning-block">
    <div class="reasoning-container">
      <button
        type="button"
        class="reasoning-toggle"
        @click="toggle"
      >
        <div class="reasoning-label">
          <Lightbulb :size="14" class="icon" />
          <span>深度思考</span>
        </div>
        <span class="reasoning-count">
          {{ content.length }} 字符
        </span>
        <ChevronDown
          :size="12"
          class="toggle-icon"
          :class="{ 'is-expanded': expanded }"
        />
      </button>

      <div
        v-if="expanded"
        class="reasoning-content"
      >
        {{ content }}
      </div>
      <div
        v-else
        class="reasoning-preview"
      >
        {{ content }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { Lightbulb, ChevronDown } from 'lucide-vue-next'

defineProps<{
  content: string
  model?: string
}>()

const expanded = ref(false)

function toggle() {
  expanded.value = !expanded.value
}
</script>

<style scoped>
.reasoning-block {
  margin-bottom: 16px;
}

.reasoning-container {
  padding-left: 14px;
  border-left: 2px solid var(--border-soft);
  transition: border-color var(--dur-fast);
}

.reasoning-container:hover {
  border-left-color: var(--ink-300);
}

.reasoning-toggle {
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

.toggle-icon {
  color: var(--fg-muted);
  transition: transform var(--dur-fast);
}

.toggle-icon.is-expanded {
  transform: rotate(180deg);
}

.reasoning-content {
  margin-top: 8px;
  padding: 12px;
  background: var(--bg-surface-2);
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-lg);
  font-size: 13px;
  color: var(--fg-muted);
  font-style: italic;
  white-space: pre-wrap;
  line-height: 1.6;
}

.reasoning-preview {
  margin-top: 4px;
  font-size: 12px;
  color: var(--fg-subtle);
  font-style: italic;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
