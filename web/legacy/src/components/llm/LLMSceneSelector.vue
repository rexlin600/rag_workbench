<template>
  <div class="space-y-2">
    <!-- 模型选择行 -->
    <div class="flex items-center gap-2">
      <label class="w-16 shrink-0 text-sm text-gray-600">选择模型</label>
      <select
        :value="llmConfigId"
        :disabled="loadingLlm || disabled"
        class="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-1.5 text-sm focus:border-blue-400 focus:ring-2 focus:ring-blue-400 disabled:cursor-not-allowed disabled:opacity-50"
        @change="onLlmChange"
      >
        <option :value="undefined">{{ loadingLlm ? '加载中...' : modelPlaceholder }}</option>
        <option v-for="llm in llmList" :key="llm.id" :value="llm.id" :disabled="!llm.is_enabled">
          {{ formatLlmLabel(llm) }}
        </option>
      </select>
    </div>

    <!-- 提示词模板行（可选） -->
    <div v-if="showPromptTemplate" class="flex items-center gap-2">
      <label class="w-16 shrink-0 text-sm text-gray-600">提示词模板</label>
      <select
        :value="promptTemplateId"
        :disabled="loadingTemplates || disabled"
        class="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-1.5 text-sm focus:border-blue-400 focus:ring-2 focus:ring-blue-400 disabled:cursor-not-allowed disabled:opacity-50"
        @change="onTemplateChange"
      >
        <option :value="undefined">{{ loadingTemplates ? '加载中...' : templatePlaceholder }}</option>
        <option v-for="t in compatibleTemplates" :key="t.id" :value="t.id">{{ t.template_name }}</option>
      </select>
      <button
        type="button"
        class="inline-flex shrink-0 items-center gap-1 rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
        :disabled="!selectedTemplate"
        :title="selectedTemplate ? '查看提示词正文' : '请先选择提示词模板'"
        @click="previewOpen = true"
      >
        预览
      </button>
    </div>

    <!-- 场景扩展字段 -->
    <slot name="extra" />

    <!-- 参数覆盖折叠面板（仅当 LLM 已选时展示） -->
    <details v-if="selectedLLM" class="group rounded-lg border border-gray-200 bg-gray-50">
      <summary class="flex cursor-pointer select-none items-center justify-between px-3 py-2 text-xs text-gray-500 hover:text-gray-700">
        <span>覆盖 LLM 默认参数；留空表示沿用 LLM 配置</span>
        <svg
          class="h-4 w-4 text-gray-400 transition-transform group-open:rotate-180"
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

    <Dialog
      v-model:visible="previewOpen"
      :title="previewTitle"
      width="max-w-3xl"
      :close-on-click-outside="true"
    >
      <PromptPreviewPanel :template="selectedTemplate" />
      <template #footer>
        <router-link
          to="/ai-config/prompt-templates"
          target="_blank"
          rel="noopener noreferrer"
          class="btn"
        >
          去提示词模版编辑
        </router-link>
        <button
          type="button"
          class="btn btn-primary"
          @click="previewOpen = false"
        >
          关闭
        </button>
      </template>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Dialog from '@/components/ui/Dialog.vue'
import LLMParametersEditor from './LLMParametersEditor.vue'
import PromptPreviewPanel from './PromptPreviewPanel.vue'
import type { LLMConfig } from '@/services/ai-config/llmConfigApi'
import type { PromptTemplate } from '@/services/ai-config/promptTemplateApi'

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
  expectedTemplateType?: number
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

const previewOpen = ref(false)

const selectedLLM = computed(() =>
  props.llmList.find(l => l.id === props.llmConfigId)
)

const compatibleTemplates = computed(() =>
  props.expectedTemplateType == null
    ? props.templateList
    : props.templateList.filter(t => t.template_type === props.expectedTemplateType)
)

const selectedTemplate = computed(() =>
  compatibleTemplates.value.find(t => t.id === props.promptTemplateId) ?? null
)

const previewTitle = computed(() =>
  selectedTemplate.value ? `提示词预览 · ${selectedTemplate.value.template_name}` : '提示词预览'
)

watch(selectedTemplate, (tpl) => {
  if (!tpl) previewOpen.value = false
})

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
