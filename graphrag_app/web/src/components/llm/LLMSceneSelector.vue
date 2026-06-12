<template>
  <div class="space-y-2">
    <!-- 模型选择行 -->
    <div class="flex items-center gap-2">
      <label class="text-sm text-gray-600 w-16 shrink-0">选择模型</label>
      <select
        :value="llmConfigId"
        @change="onLlmChange"
        :disabled="loadingLlm || disabled"
        class="flex-1 min-w-0 px-3 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-400 focus:border-blue-400 text-sm disabled:opacity-50 disabled:cursor-not-allowed"
      >
        <option :value="undefined">{{ loadingLlm ? '加载中...' : modelPlaceholder }}</option>
        <option v-for="llm in llmList" :key="llm.id" :value="llm.id" :disabled="!llm.is_enabled">
          {{ formatLlmLabel(llm) }}
        </option>
      </select>
    </div>

    <!-- 提示词模板行（可选） -->
    <div v-if="showPromptTemplate" class="flex items-center gap-2">
      <label class="text-sm text-gray-600 w-16 shrink-0">提示词模板</label>
      <select
        :value="promptTemplateId"
        @change="onTemplateChange"
        :disabled="loadingTemplates || disabled"
        class="flex-1 min-w-0 px-3 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-400 focus:border-blue-400 text-sm disabled:opacity-50 disabled:cursor-not-allowed"
      >
        <option :value="undefined">{{ loadingTemplates ? '加载中...' : templatePlaceholder }}</option>
        <option v-for="t in templateList" :key="t.id" :value="t.id">{{ t.template_name }}</option>
      </select>
    </div>

    <!-- 场景扩展字段 -->
    <slot name="extra" />

    <!-- 参数覆盖折叠面板（仅当 LLM 已选时展示） -->
    <details v-if="selectedLLM" class="bg-gray-50 rounded-lg border border-gray-200 group">
      <summary class="flex items-center justify-between cursor-pointer select-none px-3 py-2 text-xs text-gray-500 hover:text-gray-700">
        <span>覆盖 LLM 默认参数；留空表示沿用 LLM 配置</span>
        <svg
          class="w-4 h-4 transition-transform group-open:rotate-180 text-gray-400"
          fill="none" stroke="currentColor" viewBox="0 0 24 24"
        >
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
        </svg>
      </summary>
      <div class="px-3 pb-3 pt-1">
        <LLMParametersEditor
          :provider-key="selectedLLM.provider ?? ''"
          :supports-reasoning="selectedLLM.supports_reasoning ?? false"
          :model-value="params"
          @update:model-value="$emit('update:params', $event)"
          @parse-error="$emit('parse-error', $event)"
        />
      </div>
    </details>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import LLMParametersEditor from './LLMParametersEditor.vue'
import type { LLMConfig } from '@/services/configuration/llmConfigApi'
import type { PromptTemplate } from '@/services/configuration/promptTemplateApi'

interface LLMParameters {
  default_parameters?: Record<string, unknown>
  provider_extra?: Record<string, unknown>
  extra_headers?: Record<string, string> | null
}

interface Props {
  llmConfigId: number | undefined
  params: LLMParameters
  promptTemplateId?: number | undefined
  showPromptTemplate?: boolean
  llmList: LLMConfig[]
  templateList?: PromptTemplate[]
  loadingLlm?: boolean
  loadingTemplates?: boolean
  modelPlaceholder?: string
  templatePlaceholder?: string
  disabled?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  showPromptTemplate: false,
  templateList: () => [],
  loadingLlm: false,
  loadingTemplates: false,
  modelPlaceholder: '请选择模型',
  templatePlaceholder: '请选择提示词模板',
  disabled: false,
})

const emit = defineEmits<{
  'update:llmConfigId': [value: number | undefined]
  'update:params': [value: LLMParameters]
  'update:promptTemplateId': [value: number | undefined]
  'parse-error': [hasError: boolean]
  'change': [id: number | undefined]
}>()

const selectedLLM = computed(() =>
  props.llmList.find(l => l.id === props.llmConfigId)
)

const formatLlmLabel = (llm: LLMConfig) => {
  const provider = llm.provider_display_name || llm.provider || '未知厂商'
  const model = llm.model_display_name || llm.model_name || '未知模型'
  return llm.is_enabled ? `${provider} - ${model}` : `${provider} - ${model} [已禁用]`
}

const onLlmChange = (e: Event) => {
  const val = (e.target as HTMLSelectElement).value
  const id = val ? Number(val) : undefined
  emit('update:llmConfigId', id)
  emit('change', id)
}

const onTemplateChange = (e: Event) => {
  const val = (e.target as HTMLSelectElement).value
  emit('update:promptTemplateId', val ? Number(val) : undefined)
}
</script>
