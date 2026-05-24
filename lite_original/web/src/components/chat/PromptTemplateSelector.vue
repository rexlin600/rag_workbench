<template>
  <div class="space-y-2">
    <label class="text-sm font-semibold text-purple-600">提示词模板</label>

    <!-- 模式切换 -->
    <div class="flex gap-2">
      <button
        @click="mode = 'system'"
        :class="[
          'flex-1 px-3 py-1.5 text-sm font-medium rounded-lg border transition-colors',
          mode === 'system'
            ? 'bg-purple-600 text-white border-purple-600'
            : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
        ]"
      >
        系统模板
      </button>
      <button
        @click="mode = 'custom'"
        :class="[
          'flex-1 px-3 py-1.5 text-sm font-medium rounded-lg border transition-colors',
          mode === 'custom'
            ? 'bg-purple-600 text-white border-purple-600'
            : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
        ]"
      >
        自定义
      </button>
    </div>

    <!-- 系统模板选择 -->
    <div v-if="mode === 'system'">
      <select
        v-model="selectedTemplateId"
        class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-purple-500 disabled:bg-gray-100 disabled:text-gray-400"
        :disabled="loadingTemplates"
      >
        <option :value="null">{{ loadingTemplates ? '加载中...' : '选择 RAG 查询模板' }}</option>
        <option
          v-for="template in ragTemplates"
          :key="template.id"
          :value="template.id"
        >
          {{ template.template_name }}
        </option>
      </select>

      <!-- 模板预览 -->
      <div
        v-if="selectedTemplate"
        class="mt-2 p-2 bg-gray-50 rounded-lg text-xs space-y-2"
      >
        <div>
          <p class="font-semibold mb-1">系统提示词:</p>
          <p class="text-gray-700 line-clamp-2">{{ selectedTemplate.system_prompt || '(无)' }}</p>
        </div>
        <div>
          <p class="font-semibold mb-1">用户提示词模板:</p>
          <p class="text-gray-700 line-clamp-2">{{ selectedTemplate.user_prompt_template }}</p>
        </div>
      </div>
    </div>

    <!-- 自定义提示词 -->
    <div v-else class="space-y-2">
      <div>
        <label class="text-xs text-gray-600 mb-1 block">系统提示词（可选）</label>
        <textarea
          v-model="customSystemPrompt"
          placeholder="例如：你是一个专业的问答助手，请基于提供的参考内容回答问题。"
          class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-purple-500 resize-y h-16"
        />
      </div>
      <div>
        <label class="text-xs text-gray-600 mb-1 block">用户提示词模板</label>
        <textarea
          v-model="customUserPrompt"
          placeholder='使用 {context} 表示参考内容，{question} 表示用户问题&#10;&#10;例如：&#10;基于以下参考内容回答问题：&#10;&#10;{context}&#10;&#10;问题：{question}&#10;&#10;请回答：'
          class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-purple-500 resize-y h-24 font-mono"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { getPromptTemplates, type PromptTemplate } from '@/services/configuration/promptTemplateApi'

const emit = defineEmits<{
  (e: 'update:config', config: {
    prompt_template_mode: 'system' | 'custom'
    prompt_template_id?: number
    custom_system_prompt?: string
    custom_user_prompt_template?: string
  }): void
}>()

const mode = ref<'system' | 'custom'>('system')
const templates = ref<PromptTemplate[]>([])
const selectedTemplateId = ref<number | null>(null)
const customSystemPrompt = ref('')
const customUserPrompt = ref('')
const loadingTemplates = ref(false)

const ragTemplates = computed(() =>
  templates.value.filter(t => t.template_type === 1 && t.is_enabled)
)

const selectedTemplate = computed(() =>
  templates.value.find(t => t.id === selectedTemplateId.value)
)

// 加载模板列表
onMounted(async () => {
  loadingTemplates.value = true
  try {
    const res = await getPromptTemplates(1, 100, { template_type: 1, is_enabled: true })
    if (res.success && res.data) {
      templates.value = res.data.items
      // 自动选中默认模板
      const defaultTemplate = templates.value.find(t => t.is_default)
      if (defaultTemplate) {
        selectedTemplateId.value = defaultTemplate.id
      }
    }
  } catch (error) {
    console.error('加载提示词模板失败:', error)
  } finally {
    loadingTemplates.value = false
  }
})

// 监听变化，发射配置更新
watch([mode, selectedTemplateId, customSystemPrompt, customUserPrompt], () => {
  emit('update:config', {
    prompt_template_mode: mode.value,
    prompt_template_id: mode.value === 'system' ? selectedTemplateId.value ?? undefined : undefined,
    custom_system_prompt: mode.value === 'custom' ? customSystemPrompt.value || undefined : undefined,
    custom_user_prompt_template: mode.value === 'custom' ? customUserPrompt.value || undefined : undefined
  })
}, { deep: true })

// 暴露方法供父组件调用
defineExpose({
  getPromptConfig: () => ({
    prompt_template_mode: mode.value,
    prompt_template_id: mode.value === 'system' ? selectedTemplateId.value ?? undefined : undefined,
    custom_system_prompt: mode.value === 'custom' ? customSystemPrompt.value || undefined : undefined,
    custom_user_prompt_template: mode.value === 'custom' ? customUserPrompt.value || undefined : undefined
  })
})
</script>
