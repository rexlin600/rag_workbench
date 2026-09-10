<template>
  <div v-if="hasBlock" class="reasoning-block">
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
        <span v-if="elapsedLabel" class="reasoning-count">{{ elapsedLabel }}</span>
        <span v-if="content" class="reasoning-count">{{ content.length }} 字符</span>
        <span v-if="isStreaming && !hasAnswer" class="status-tag">实时更新中</span>
        <ChevronDown
          :size="12"
          class="toggle-icon"
          :class="{ 'is-expanded': expanded }"
        />
      </button>

      <div
        v-if="expanded && content"
        ref="contentRef"
        class="reasoning-content"
      >
        {{ content }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Lightbulb, ChevronDown } from 'lucide-vue-next'

const props = withDefaults(defineProps<{
  content?: string
  elapsedSeconds?: number
  isStreaming?: boolean
  hasAnswer?: boolean
}>(), {
  content: '',
  elapsedSeconds: 0,
  isStreaming: false,
  hasAnswer: false,
})

const expanded = defineModel<boolean>({ default: true })
const contentRef = ref<HTMLElement | null>(null)

const hasBlock = computed(() => Boolean(props.content))
const elapsedLabel = computed(() => (
  props.elapsedSeconds > 0 ? `${props.elapsedSeconds}s` : ''
))

function toggle() {
  expanded.value = !expanded.value
}

watch(
  () => props.content,
  async () => {
    if (!props.isStreaming || !expanded.value) return
    await nextTick()
    const el = contentRef.value
    if (!el) return
    el.scrollTop = el.scrollHeight
  },
)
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
  font-size: var(--text-xs);
  font-family: var(--font-mono);
  color: var(--fg-subtle);
  background: var(--ink-50);
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  font-weight: 500;
}

.status-tag {
  font-size: var(--text-xs);
  color: var(--fg-subtle);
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
  max-height: 240px;
  overflow-y: auto;
  padding: 12px;
  background: var(--bg-surface-2);
  border: 1px solid var(--border-soft);
  border-radius: var(--radius-lg);
  font-size: var(--text-base);
  color: var(--fg-muted);
  font-style: italic;
  white-space: pre-wrap;
  line-height: 1.6;
  box-shadow: var(--shadow-xs);
}
</style>
