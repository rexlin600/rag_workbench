<template>
  <div class="flex justify-end" :data-question-id="item.id ? String(item.id) : null">
    <div
      class="question-bubble max-w-[80%] bg-gradient-to-br from-indigo-500 to-purple-600 text-white px-5 py-3 rounded-2xl rounded-br-sm shadow-md"
      :class="{ highlighted: isHighlighted }"
    >
      <p class="whitespace-pre-wrap text-sm leading-relaxed">{{ item.content }}</p>
      <div v-if="item.status === 'failed'" class="mt-2 flex items-center gap-2 text-xs text-red-100">
        <span>保存失败</span>
        <button class="underline" @click="onRetry(item)">重试</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
type AnyItem = Record<string, any>

defineProps<{
  item: AnyItem
  onRetry: (item: AnyItem) => void
  isHighlighted?: boolean
}>()
</script>

<style scoped>
.question-bubble {
  transition: box-shadow 200ms ease, transform 200ms ease;
}

.question-bubble.highlighted {
  box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.45), 0 12px 28px rgba(99, 102, 241, 0.25);
  transform: translateY(-1px);
}
</style>
