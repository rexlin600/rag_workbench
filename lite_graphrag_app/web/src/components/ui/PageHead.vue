<template>
  <div class="flex items-center bg-white px-6 py-4 border-b border-gray-200">
    <div class="flex flex-col justify-center">
      <h1 class="text-2xl font-bold text-gray-900">{{ title }}</h1>
      <p v-if="subtitle" class="mt-1 text-[15px] leading-6 text-gray-500">{{ subtitle }}</p>
    </div>
    <div class="flex-1"></div>
    <slot name="meta"></slot>
  </div>
</template>

<script setup lang="ts">
interface Props {
  /** 页面标题 */
  title: string;
  /** 副标题（可选） */
  subtitle?: string;
}

defineProps<Props>();
</script>
