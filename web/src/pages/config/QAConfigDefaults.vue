<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-6">
      <!-- 头部 -->
      <div class="flex justify-between items-center mb-6">
        <div>
          <h2 class="text-xl font-bold text-gray-900">知识问答默认配置</h2>
          <p class="text-gray-600 text-sm mt-0.5">配置知识问答页面使用的默认提示词模板和 LLM 模型</p>
        </div>
        <div class="flex gap-2">
          <button
            @click="confirmReset"
            :disabled="loading || initialLoading"
            class="inline-flex items-center justify-center rounded-md bg-gray-200 px-4 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-300 disabled:opacity-50 disabled:cursor-not-allowed h-9"
          >
            重置
          </button>
          <button
            @click="handleSave"
            :disabled="loading || !hasChanges"
            class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed h-9"
          >
            {{ loading ? '保存中...' : '保存配置' }}
          </button>
        </div>
      </div>

      <!-- 加载状态 -->
      <div v-if="initialLoading" class="flex items-center justify-center py-12">
        <div class="text-gray-500">加载中...</div>
      </div>

      <!-- 配置内容 -->
      <div v-else class="space-y-6">
        <!-- 默认提示词模板 -->
        <section class="space-y-3">
          <h3 class="text-lg font-bold text-purple-600 flex items-center gap-2">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
            默认提示词模板
          </h3>

          <div class="space-y-3">
            <div>
              <label class="text-sm font-medium text-gray-700 block mb-2">选择提示词模板</label>
              <select
                v-model.number="config.prompt_template_id"
                class="w-full max-w-md px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-purple-500 text-sm"
                :disabled="loadingTemplates"
              >
                <option :value="undefined">{{ loadingTemplates ? '加载中...' : '请选择提示词模板' }}</option>
                <option
                  v-for="template in availableTemplates"
                  :key="template.id"
                  :value="template.id"
                >
                  {{ template.template_name }}
                </option>
              </select>
              <p v-if="selectedTemplate" class="mt-1 text-xs text-gray-500">
                类型: {{ selectedTemplate.template_type_name || '未知类型' }}
              </p>
            </div>

            <!-- 模板预览 -->
            <div v-if="selectedTemplate" class="p-4 bg-gray-50 rounded-lg border border-gray-200">
              <h4 class="text-sm font-semibold text-gray-700 mb-2">模板内容预览</h4>
              <div class="space-y-2 text-sm">
                <div v-if="selectedTemplate.system_prompt">
                  <p class="font-medium text-gray-600">系统提示词:</p>
                  <p class="text-gray-800 whitespace-pre-wrap bg-white p-2 rounded border border-gray-200 mt-1">
                    {{ selectedTemplate.system_prompt }}
                  </p>
                </div>
                <div>
                  <p class="font-medium text-gray-600">用户提示词模板:</p>
                  <p class="text-gray-800 whitespace-pre-wrap bg-white p-2 rounded border border-gray-200 mt-1 font-mono text-xs">
                    {{ selectedTemplate.user_prompt_template }}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        <!-- 分隔线 -->
        <hr class="border-gray-200">

        <!-- 默认 LLM 配置 -->
        <section class="space-y-3">
          <h3 class="text-lg font-bold text-orange-600 flex items-center gap-2">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
            </svg>
            默认 LLM 配置
          </h3>

          <div class="space-y-3">
            <div>
              <label class="text-sm font-medium text-gray-700 block mb-2">选择 LLM 配置</label>
              <select
                v-model.number="config.llm_config_id"
                class="w-full max-w-md px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500 text-sm"
                :disabled="loadingLLMs"
              >
                <option :value="undefined">{{ loadingLLMs ? '加载中...' : '请选择 LLM 配置' }}</option>
                <option
                  v-for="llm in availableLLMs"
                  :key="llm.id"
                  :value="llm.id"
                >
                  {{ llm.provider_display_name }} - {{ llm.model_display_name }}
                </option>
              </select>
            </div>

            <!-- LLM 参数配置 -->
            <div v-if="selectedLLM" class="p-4 bg-gray-50 rounded-lg border border-gray-200">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">模型参数配置</h4>

              <div class="grid grid-cols-2 gap-4">
                <div v-for="param in displayParams" :key="param.name" class="space-y-1">
                  <label class="text-xs text-gray-600 flex items-center gap-1">
                    {{ param.label || param.name }}
                    <span
                      v-if="param.description"
                      class="tooltip-icon"
                      :title="param.description"
                    >
                      <svg class="w-3 h-3 text-gray-400" viewBox="0 0 20 20" fill="none">
                        <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                        <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                        <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                      </svg>
                    </span>
                  </label>

                  <!-- 滑块类型 -->
                  <div v-if="param.widget === 'slider'" class="flex items-center gap-2">
                    <input
                      v-model.number="llmParameters[param.name]"
                      type="range"
                      :min="param.min"
                      :max="param.max"
                      :step="param.step || 0.01"
                      class="flex-1 h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-orange-600"
                    >
                    <span class="text-sm w-12 text-right font-medium">{{ formatParamValue(llmParameters[param.name], param) }}</span>
                  </div>

                  <!-- 数字输入 -->
                  <input
                    v-else-if="param.type === 'number'"
                    v-model.number="llmParameters[param.name]"
                    type="number"
                    :min="param.min"
                    :max="param.max"
                    :step="param.step || 1"
                    class="w-full px-2 py-1 text-sm border border-gray-300 rounded focus:ring-2 focus:ring-orange-500 focus:border-orange-500"
                  >

                  <!-- 下拉选择 -->
                  <select
                    v-else-if="param.widget === 'select'"
                    v-model="llmParameters[param.name]"
                    class="w-full px-2 py-1 text-sm border border-gray-300 rounded focus:ring-2 focus:ring-orange-500 focus:border-orange-500"
                  >
                    <option
                      v-for="option in param.options"
                      :key="String(option?.value || option)"
                      :value="option?.value"
                    >
                      {{ option?.label || option }}
                    </option>
                  </select>

                  <!-- 开关 -->
                  <div v-else-if="param.widget === 'switch'" class="flex items-center gap-2">
                    <label class="relative inline-flex items-center cursor-pointer">
                      <input
                        v-model="llmParameters[param.name]"
                        type="checkbox"
                        class="sr-only peer"
                      >
                      <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-orange-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-orange-600"></div>
                    </label>
                  </div>

                  <!-- 文本输入 -->
                  <input
                    v-else
                    v-model="llmParameters[param.name]"
                    type="text"
                    class="w-full px-2 py-1 text-sm border border-gray-300 rounded focus:ring-2 focus:ring-orange-500 focus:border-orange-500"
                  >
                </div>
              </div>
            </div>

            <!-- 空状态 -->
            <div v-else class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
              请选择 LLM 配置
            </div>
          </div>
        </section>
      </div>

      <!-- 成功提示 -->
      <div v-if="showSuccess" class="mt-4 p-3 bg-green-50 border border-green-200 rounded-lg text-green-700 text-sm flex items-center gap-2">
        <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
          <path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/>
        </svg>
        配置保存成功
      </div>

      <!-- 错误提示 -->
      <div v-if="error" class="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
        {{ error }}
      </div>
    </div>

    <!-- 重置确认对话框 -->
    <div v-if="showResetDialog" class="fixed inset-0 z-50 flex items-center justify-center">
      <!-- 遮罩层 -->
      <div class="absolute inset-0 bg-black/50" @click="showResetDialog = false"></div>
      <!-- 对话框 -->
      <div class="relative bg-white rounded-lg shadow-xl max-w-md w-full mx-4 p-6">
        <h3 class="text-lg font-semibold text-gray-900 mb-2">重置配置</h3>
        <p class="text-sm text-gray-600 mb-6">
          确定要将知识问答配置重置为系统默认值吗？此操作将覆盖当前配置。
        </p>
        <div class="flex justify-end gap-3">
          <button
            @click="showResetDialog = false"
            class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
          >
            取消
          </button>
          <button
            @click="handleReset"
            class="px-4 py-2 text-sm font-medium text-white bg-red-600 rounded-lg hover:bg-red-700 transition-colors"
          >
            确认重置
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { getQAConfigDefaults, updateQAConfigDefaults, resetQAConfigDefaults, type QAConfigDefaults } from '@/services/qaConfigApi'
import { getPromptTemplates, type PromptTemplate } from '@/services/promptTemplateApi'
import { getLLMConfigs, type LLMConfig } from '@/services/llmConfigApi'

// 配置数据
const config = ref<{
  prompt_template_id?: number
  llm_config_id?: number
}>({})

const llmParameters = ref<Record<string, any>>({})

// 原始配置（用于比较是否有变化）
const originalConfig = ref<{
  prompt_template_id?: number
  llm_config_id?: number
  llm_parameters?: Record<string, any>
}>({})

// 可用数据
const availableTemplates = ref<PromptTemplate[]>([])
const availableLLMs = ref<LLMConfig[]>([])

// 加载状态
const initialLoading = ref(true)
const loadingTemplates = ref(false)
const loadingLLMs = ref(false)
const loading = ref(false)

// UI 状态
const showSuccess = ref(false)
const error = ref('')
const showResetDialog = ref(false)

// 计算属性：当前选中的模板
const selectedTemplate = computed(() =>
  availableTemplates.value.find(t => t.id === config.value.prompt_template_id)
)

// 计算属性：当前选中的 LLM
const selectedLLM = computed(() =>
  availableLLMs.value.find(l => l.id === config.value.llm_config_id)
)

// 计算属性：显示参数（优先显示常用参数）
const displayParams = computed(() => {
  if (!selectedLLM.value) return []
  const priorityParams = ['temperature', 'top_p', 'max_tokens', 'frequency_penalty', 'presence_penalty']
  const params = [...selectedLLM.value.parameters]
  params.sort((a, b) => {
    const aIndex = priorityParams.indexOf(a.name)
    const bIndex = priorityParams.indexOf(b.name)
    if (aIndex !== -1 && bIndex !== -1) return aIndex - bIndex
    if (aIndex !== -1) return -1
    if (bIndex !== -1) return 1
    return 0
  })
  // 确保 options 是数组格式
  return params.map(param => ({
    ...param,
    options: Array.isArray(param.options) ? param.options : []
  }))
})

// 计算属性：是否有变化
const hasChanges = computed(() => {
  const promptChanged = config.value.prompt_template_id !== originalConfig.value.prompt_template_id
  const llmChanged = config.value.llm_config_id !== originalConfig.value.llm_config_id
  const paramsChanged = selectedLLM.value && JSON.stringify(llmParameters.value) !== JSON.stringify(originalConfig.value.llm_parameters || {})
  return promptChanged || llmChanged || paramsChanged
})

// 格式化参数值
const formatParamValue = (value: any, param: any) => {
  if (typeof value === 'number') {
    if (param.step && param.step < 1) {
      return value.toFixed(2)
    }
    return value.toString()
  }
  return String(value)
}

// 加载提示词模板
const loadTemplates = async () => {
  loadingTemplates.value = true
  try {
    const res = await getPromptTemplates(1, 100, { is_enabled: true })
    if (res.success && res.data) {
      availableTemplates.value = res.data.items
    }
  } catch (err) {
    console.error('加载提示词模板失败:', err)
  } finally {
    loadingTemplates.value = false
  }
}

// 加载 LLM 配置
const loadLLMs = async () => {
  loadingLLMs.value = true
  try {
    const res = await getLLMConfigs(1, 100)
    if (res.success && res.data) {
      availableLLMs.value = res.data.items.filter(llm => llm.is_enabled)
    }
  } catch (err) {
    console.error('加载 LLM 配置失败:', err)
  } finally {
    loadingLLMs.value = false
  }
}

// 标记是否正在加载配置，避免 watch 误触发
const isLoadingConfig = ref(false)

// 加载当前配置
const loadCurrentConfig = async () => {
  isLoadingConfig.value = true
  initialLoading.value = true
  try {
    const res = await getQAConfigDefaults()
    if (res.success && res.data) {
      const data = res.data
      config.value = {
        prompt_template_id: data.prompt_template?.id,
        llm_config_id: data.llm_config?.id
      }
      // 修复：从根级别读取 llm_parameters，而不是从 llm_config.parameters
      llmParameters.value = { ...data.llm_parameters || {} }
      // 保存原始配置
      originalConfig.value = {
        prompt_template_id: data.prompt_template?.id,
        llm_config_id: data.llm_config?.id,
        llm_parameters: { ...data.llm_parameters || {} }
      }
    }
  } catch (err) {
    console.error('加载配置失败:', err)
    error.value = '加载配置失败，请稍后重试'
  } finally {
    initialLoading.value = false
    // 延迟重置标志，确保 watch 不会在初始化时触发
    setTimeout(() => {
      isLoadingConfig.value = false
    }, 100)
  }
}

// 保存配置
const handleSave = async () => {
  loading.value = true
  error.value = ''
  showSuccess.value = false

  try {
    const res = await updateQAConfigDefaults({
      prompt_template_id: config.value.prompt_template_id,
      llm_config_id: config.value.llm_config_id,
      llm_parameters: { ...llmParameters.value }
    })

    if (res.success) {
      showSuccess.value = true
      // 重新加载配置以确保前后端数据一致
      await loadCurrentConfig()
      setTimeout(() => {
        showSuccess.value = false
      }, 3000)
    } else {
      error.value = res.message || '保存失败'
    }
  } catch (err: any) {
    error.value = err.response?.data?.detail || err.response?.data?.message || '保存失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

// 确认重置
const confirmReset = () => {
  showResetDialog.value = true
}

// 重置配置
const handleReset = async () => {
  showResetDialog.value = false
  loading.value = true
  error.value = ''
  showSuccess.value = false

  try {
    const res = await resetQAConfigDefaults()
    if (res.success) {
      // 重新加载配置
      await loadCurrentConfig()
      showSuccess.value = true
      setTimeout(() => {
        showSuccess.value = false
      }, 3000)
    } else {
      error.value = res.message || '重置失败'
    }
  } catch (err: any) {
    error.value = err.response?.data?.detail || err.response?.data?.message || '重置失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

// 监听 LLM 选择变化，初始化参数
watch(() => config.value.llm_config_id, (newId, oldId) => {
  // 只在用户主动改变时才重置参数，加载配置时保持已有参数
  if (newId !== oldId && !isLoadingConfig.value) {
    const llm = availableLLMs.value.find(l => l.id === newId)
    if (llm) {
      llmParameters.value = {}
      for (const param of llm.parameters) {
        const defaultValue = param.default !== undefined ? param.default : param.min
        llmParameters.value[param.name] = defaultValue
      }
    }
  }
})

onMounted(async () => {
  await Promise.all([
    loadTemplates(),
    loadLLMs(),
    loadCurrentConfig()
  ])
})
</script>

<style scoped>
.tooltip-icon {
  @apply inline-flex items-center justify-center cursor-pointer relative;
}

.tooltip-icon::before {
  content: attr(title);
  @apply absolute left-full top-1/2 -translate-y-1/2 ml-2 px-3 py-2 bg-white text-gray-900 text-sm font-normal border border-gray-300 rounded-lg whitespace-normal opacity-0 invisible pointer-events-none transition-all duration-200 z-50 w-48;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
}

.tooltip-icon:hover::before {
  @apply opacity-100 visible;
}
</style>
