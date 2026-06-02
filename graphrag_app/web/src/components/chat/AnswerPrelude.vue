<template>
  <div v-if="hasPrelude" class="answer-prelude">
    <slot name="citations"></slot>
    <slot name="reasoning"></slot>
  </div>
</template>

<script setup lang="ts">
import { computed, useSlots } from 'vue'

const slots = useSlots()

const hasPrelude = computed(() => {
  return Boolean(slots.citations?.().length || slots.reasoning?.().length)
})
</script>

<style scoped>
.answer-prelude {
  display: flex;
  flex-direction: column;
}
</style>
