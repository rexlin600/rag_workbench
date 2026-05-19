<template>
  <div class="space-y-2">
    <label class="text-sm font-semibold text-orange-600">LLM 模型</label>

    <!-- 第一级：提供商选择 -->
    <select
      v-model="selectedProvider"
      class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 disabled:bg-gray-100 disabled:text-gray-400"
      :disabled="loadingLLMs"
    >
      <option :value="null">{{ loadingLLMs ? '加载中...' : '选择提供商' }}</option>
      <option
        v-for="provider in providers"
        :key="provider.code"
        :value="provider.code"
      >
        {{ provider.display_name }}
      </option>
    </select>

    <!-- 第二级：模型选择 -->
    <select
      v-model="selectedLLM"
      class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 disabled:bg-gray-100 disabled:text-gray-400"
      :disabled="!selectedProvider"
    >
      <option :value="null">{{ selectedProvider ? '选择模型' : '先选择提供商' }}</option>
      <option
        v-for="llm in filteredLLMs"
        :key="`${llm.provider}/${llm.model_name}`"
        :value="llm"
      >
        {{ llm.model_display_name }}
      </option>
    </select>

    <!-- 模型描述信息 -->
    <div v-if="selectedLLM?.description" class="p-2.5 bg-blue-50 border border-blue-200 rounded-lg">
      <p class="text-xs text-blue-700 leading-relaxed">{{ selectedLLM.description }}</p>
    </div>

    <!-- 动态参数表单 -->
    <div v-if="selectedLLM" class="space-y-3 mt-3">
      <div
        v-for="param in sortedParameters"
        :key="param.name"
        class="space-y-1"
      >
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

        <!-- 下拉选择类型 -->
        <div v-if="param.widget === 'select'" class="space-y-1">
          <select
            v-model="llmParameters[param.name]"
            class="w-full px-2 py-1 text-sm border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-orange-500"
          >
            <option value="">请选择</option>
            <option
              v-for="option in (param.options as ParameterOption[])"
              :key="String(option?.value || option)"
              :value="option?.value"
            >
              {{ option?.label || option }}
            </option>
          </select>
        </div>

        <!-- 数字输入类型 -->
        <div v-else-if="param.type === 'number'" class="space-y-1">
          <input
            v-model.number="llmParameters[param.name]"
            type="number"
            :min="param.min"
            :max="param.max"
            :step="param.step || 0.01"
            class="w-full px-2 py-1 text-sm border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-orange-500"
          />
        </div>

        <!-- 滑块类型 -->
        <div v-else-if="param.widget === 'slider'" class="flex items-center gap-2">
          <input
            v-model.number="llmParameters[param.name]"
            type="range"
            :min="param.min"
            :max="param.max"
            :step="param.step || 0.01"
            class="flex-1 h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-orange-600"
          >
          <span class="text-sm w-12 text-right font-medium">{{ formatValue(llmParameters[param.name], param) }}</span>
        </div>

        <!-- 布尔类型（switch 开关） -->
        <div v-else-if="param.widget === 'switch'" class="flex items-center gap-2">
          <label class="relative inline-flex items-center cursor-pointer">
            <input
              v-model="llmParameters[param.name]"
              type="checkbox"
              class="sr-only peer"
            >
            <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-orange-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-orange-600"></div>
            <span class="ml-2 text-sm text-gray-700">{{ param.label || param.name }}</span>
          </label>
        </div>

        <!-- 布尔类型（checkbox） -->
        <div v-else-if="param.type === 'boolean'" class="flex items-center gap-2">
          <input
            v-model="llmParameters[param.name]"
            type="checkbox"
            :id="`llm-param-${param.name}`"
            class="w-4 h-4 text-orange-600 border-gray-300 rounded focus:ring-orange-500"
          >
          <label :for="`llm-param-${param.name}`" class="text-sm text-gray-700">
            {{ param.label || param.name }}
          </label>
        </div>

        <!-- 字符串/其他类型（作为文本输入） -->
        <div v-else class="space-y-1">
          <input
            v-model="llmParameters[param.name]"
            type="text"
            class="w-full px-2 py-1 text-sm border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-orange-500"
          />
        </div>
      </div>
    </div>

    <!-- 空状态 -->
    <div v-else class="p-3 bg-gray-50 rounded-lg text-center text-sm text-gray-400">
      请先选择 LLM 模型
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, computed } from 'vue'
import { getLLMConfigs, type LLMConfig } from '@/services/configuration/llmConfigApi'

// 定义参数类型
interface ParameterOption {
  value: string | number
  label: string
}

interface ParameterDefinition {
  name: string
  label?: string
  type?: string
  widget?: string
  min?: number
  max?: number
  step?: number
  default?: unknown
  description?: string
  options?: ParameterOption[] | unknown[]
}

const emit = defineEmits<{
  (e: 'update:config', config: {
    llm_provider?: string
    llm_model?: string
    llm_parameters: Record<string, any>
  }): void
}>()

const llms = ref<LLMConfig[]>([])
const selectedLLM = ref<LLMConfig | null>(null)
const selectedProvider = ref<string | null>(null)
const llmParameters = ref<Record<string, any>>({})
const loadingLLMs = ref(false)

// 提供商列表（从 LLM 列表中提取）
const providers = computed(() => {
  const providerMap = new Map<string, string>()
  for (const llm of llms.value) {
    if (!providerMap.has(llm.provider)) {
      providerMap.set(llm.provider, llm.provider_display_name)
    }
  }
  return Array.from(providerMap.entries()).map(([code, display_name]) => ({
    code,
    display_name
  }))
})

// 根据选中的提供商过滤 LLM 列表
const filteredLLMs = computed(() => {
  if (!selectedProvider.value) return []
  return llms.value.filter(llm => llm.provider === selectedProvider.value)
})

// 按照常用程度排序参数（temperature, top_p, max_tokens 在前）
const sortedParameters = computed(() => {
  if (!selectedLLM.value) return []
  const priorityParams = ['temperature', 'top_p', 'max_tokens']
  const params = [...selectedLLM.value.parameters] as unknown as ParameterDefinition[]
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

// 格式化显示值
const formatValue = (value: any, param: ParameterDefinition) => {
  if (typeof value === 'number') {
    if (param.step && param.step < 1) {
      return value.toFixed(2)
    }
    return value.toString()
  }
  return String(value)
}

// 监听提供商变化，清空模型选择
watch(selectedProvider, () => {
  selectedLLM.value = null
  llmParameters.value = {}
})

// 监听 LLM 选择，初始化参数
watch(selectedLLM, (llm) => {
  if (llm) {
    // 自动设置提供商（如果还未设置）
    if (!selectedProvider.value) {
      selectedProvider.value = llm.provider
    }
    llmParameters.value = {}
    for (const param of llm.parameters as unknown as ParameterDefinition[]) {
      const defaultValue = param.default !== undefined ? param.default : param.min
      llmParameters.value[param.name] = defaultValue
    }
    emitConfig()
  } else {
    llmParameters.value = {}
  }
}, { immediate: true })

// 监听参数变化
watch(llmParameters, () => {
  emitConfig()
}, { deep: true })

// 发射配置更新
const emitConfig = () => {
  if (selectedLLM.value) {
    emit('update:config', {
      llm_provider: selectedLLM.value.provider,
      llm_model: selectedLLM.value.model_name,
      llm_parameters: { ...llmParameters.value }
    })
  }
}

onMounted(async () => {
  loadingLLMs.value = true
  try {
    const res = await getLLMConfigs(1, 100)
    if (res.success && res.data) {
      llms.value = res.data.items.filter(llm => llm.is_enabled)
    }
  } catch (error) {
    console.error('加载 LLM 配置失败:', error)
  } finally {
    loadingLLMs.value = false
  }
})

// 暴露方法供父组件调用
defineExpose({
  getLLMConfig: () => ({
    llm_provider: selectedLLM.value?.provider,
    llm_model: selectedLLM.value?.model_name,
    llm_parameters: { ...llmParameters.value }
  })
})
</script>

<style scoped>
.tooltip-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  position: relative;
}

.tooltip-icon::before {
  content: attr(title);
  position: absolute;
  left: 100%;
  top: 50%;
  transform: translateY(-50%);
  margin-left: 0.5rem;
  padding: 0.5rem 0.75rem;
  background-color: white;
  color: #111827;
  font-size: 0.875rem;
  font-weight: normal;
  border: 1px solid #d1d5db;
  border-radius: 0.5rem;
  white-space: normal;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transition: all 0.2s;
  z-index: 50;
  width: 12rem;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
}

.tooltip-icon:hover::before {
  opacity: 1;
  visibility: visible;
}
</style>
