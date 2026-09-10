<template>
  <button
    type="button"
    role="switch"
    :aria-checked="modelValue"
    class="relative inline-flex items-center w-9 h-5 rounded-full transition-colors cursor-pointer focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-gray-400"
    :class="modelValue ? 'bg-gray-900' : 'bg-gray-200'"
    @click="toggle"
  >
    <span
      class="inline-block w-4 h-4 bg-white rounded-full transition-transform shadow-sm"
      :class="modelValue ? 'translate-x-[18px]' : 'translate-x-[2px]'"
    />
  </button>
</template>

<script setup lang="ts">
interface Props {
  modelValue: boolean
}

interface Emits {
  (e: 'update:modelValue', value: boolean): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const toggle = () => {
  emit('update:modelValue', !props.modelValue)
}
</script>
