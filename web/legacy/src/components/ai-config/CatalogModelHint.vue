<!--
  目录信息提示条：展示当前服务商/模型在目录中的能力参数与官方文档链接。
  model / provider 任一存在即渲染；随选择联动，纯展示组件。
-->
<template>
  <div
    v-if="provider || model"
    class="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-gray-500"
  >
    <img
      v-if="provider?.icon_url"
      :src="provider.icon_url"
      class="h-4 w-4 rounded-sm shrink-0"
      alt=""
    />
    <a
      v-if="provider?.website"
      :href="provider.website"
      target="_blank"
      rel="noopener"
      class="text-blue-600 hover:text-blue-800 hover:underline"
    >服务商平台</a>
    <template v-if="model">
      <span v-if="model.context_window" class="catalog-chip">上下文 {{ formatTokens(model.context_window) }}</span>
      <span v-if="maxInput" class="catalog-chip">最大输入 {{ formatTokens(maxInput) }}</span>
      <span v-if="model.max_output_tokens" class="catalog-chip">最大输出 {{ formatTokens(model.max_output_tokens) }}</span>
      <span v-if="model.dimension" class="catalog-chip">维度 {{ model.dimension }}</span>
      <span v-if="model.reasoning" class="catalog-chip bg-purple-50 text-purple-700 border-purple-200">思考</span>
      <span v-if="supportsVision" class="catalog-chip bg-orange-50 text-orange-700 border-orange-200">视觉</span>
      <span v-if="costLabel" class="catalog-chip">{{ costLabel }}</span>
      <a
        v-if="model.source"
        :href="model.source"
        target="_blank"
        rel="noopener"
        class="text-blue-600 hover:text-blue-800 hover:underline"
      >模型文档</a>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { CatalogModel, CatalogProvider } from '@/services/ai-config/modelCatalogApi'

const props = defineProps<{
  provider?: CatalogProvider | null
  model?: CatalogModel | null
}>()

const supportsVision = computed(() => (props.model?.input ?? []).includes('image'))

/** 目录没有单独的输入上限字段，与表单回填规则一致：上下文 − 最大输出 */
const maxInput = computed(() => {
  const m = props.model
  if (m?.context_window == null) return null
  if (m.max_output_tokens == null) return m.context_window
  const derived = m.context_window - m.max_output_tokens
  return derived > 0 ? derived : null
})

const costLabel = computed(() => {
  const cost = props.model?.cost
  if (!cost || cost.input == null) return ''
  const out = cost.output != null ? ` / ${cost.output}` : ''
  return `$${cost.input}${out} /1M tokens`
})

function formatTokens(n: number): string {
  if (n >= 1000) return `${Math.round((n / 1000) * 10) / 10}K`
  return String(n)
}
</script>

<style scoped>
.catalog-chip {
  @apply inline-flex items-center px-1.5 py-0.5 rounded border border-gray-200 bg-gray-50 text-gray-600 whitespace-nowrap;
}
</style>
