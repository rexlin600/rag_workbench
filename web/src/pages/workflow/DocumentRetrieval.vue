<template>
  <div class="flex gap-4">
    <!-- 左侧：参数配置区 -->
    <div class="w-96 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 self-start sticky top-4 max-h-[calc(100vh-2rem)] overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">知识问答配置</h2>

      <!-- 1. 知识库 -->
      <div class="space-y-2">
        <h3 class="text-lg font-bold text-indigo-600 flex items-center gap-2">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
          </svg>
          知识库
        </h3>
        <div class="space-y-2">
          <!-- 部署类型 -->
          <div class="flex gap-2">
            <button
              v-for="type in deploymentTypes"
              :key="type.value"
              @click="setDeploymentType(type.value)"
              :class="[
                'flex-1 px-3 py-1.5 text-sm font-medium rounded-lg border transition-colors',
                deploymentType === type.value
                  ? 'bg-indigo-600 text-white border-indigo-600'
                  : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
              ]"
            >
              {{ type.label }}
            </button>
          </div>
          <!-- 向量数据库选择 -->
          <select
            v-model="selectedVectorDb"
            class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleVectorDbChange"
            :disabled="!deploymentType || loadingVectorDbs"
          >
            <option :value="null">{{ deploymentType ? '选择数据库' : '先选择部署类型' }}</option>
            <option v-for="db in filteredVectorDbs" :key="db.id" :value="db">
              {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
            </option>
          </select>
          <!-- 集合选择 -->
          <select
            v-model="selectedCollection"
            class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleCollectionChange"
            :disabled="!selectedVectorDb || loadingCollections"
          >
            <option :value="null">{{ selectedVectorDb ? '选择集合' : '先选择数据库' }}</option>
            <option v-for="collection in collections" :key="collection.name" :value="collection">
              {{ collection.name }} ({{ collection.dimension }}D)
            </option>
          </select>
          <!-- 集合信息 -->
          <div v-if="selectedCollection" class="flex gap-2 text-sm">
            <span class="px-2 py-0.5 bg-indigo-50 text-indigo-700 rounded-lg font-medium">{{ selectedCollection.dimension }}D</span>
            <span class="px-2 py-0.5 bg-green-50 text-green-700 rounded-lg font-medium uppercase">{{ selectedCollection.metric_type || '-' }}</span>
            <span v-if="selectedCollection.embedding_models_used" class="px-2 py-0.5 bg-blue-50 text-blue-700 rounded-lg font-medium">
              {{ getStoredModelName() }}
            </span>
          </div>
        </div>
      </div>

      <!-- 2. 检索配置 -->
      <div class="space-y-2">
        <h3 class="text-lg font-bold text-emerald-600 flex items-center gap-2">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          检索配置
        </h3>
        <div class="space-y-2">
          <!-- 嵌入模型 -->
          <div>
            <label class="text-sm font-semibold text-blue-600 block mb-1.5">嵌入模型</label>
            <select
              v-model="selectedEmbeddingModel"
              class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="!selectedCollection || loadingEmbeddingModels"
              @change="handleEmbeddingModelChange"
            >
              <option :value="null">选择模型</option>
              <option v-for="model in filteredEmbeddingModels" :key="model.id" :value="model">
                {{ model.provider_display_name }} - {{ model.model_display_name }}
              </option>
            </select>
            <!-- 维度信息 (已锁定) -->
            <div v-if="selectedEmbeddingModel" class="flex items-center gap-2 mt-2 text-sm">
              <span class="px-2 py-0.5 bg-green-100 text-green-700 rounded font-medium border border-green-200">
                {{ selectedCollection?.dimension }}D
                <span class="text-xs ml-1">(已锁定)</span>
              </span>
              <span v-if="selectedEmbeddingModel.dimensions.length > 1" class="text-gray-500">
                模型支持: {{ selectedEmbeddingModel.dimensions.join(', ') }}D
              </span>
            </div>
          </div>

          <!-- Top-K -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-cyan-600 flex items-center gap-1">
                召回数量 Top-K
                <span
                  class="tooltip-icon"
                  data-tooltip="从向量库中召回相似度最高的 K 个结果"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-cyan-600">{{ topK }}</span>
            </div>
            <input
              type="range"
              v-model.number="topK"
              min="1"
              max="20"
              class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-cyan"
            >
          </div>

          <!-- 相似度阈值 -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-cyan-600 flex items-center gap-1">
                相似度阈值
                <span
                  class="tooltip-icon"
                  data-tooltip="过滤相似度低于此阈值的结果，0 表示不过滤"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-cyan-600">{{ threshold.toFixed(2) }}</span>
            </div>
            <input
              type="range"
              v-model.number="threshold"
              min="0"
              max="1"
              step="0.01"
              class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-cyan"
            >
          </div>

          <!-- Rerank -->
          <div class="flex items-center justify-between pt-1">
            <h3 class="text-base font-bold text-green-500 flex items-center gap-2">
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4h13M3 8h9m-9 4h6m4 0l4-4m0 0l4 4m-4-4v12" />
              </svg>
              Rerank
            </h3>
            <label class="inline-flex items-center cursor-pointer" :class="!selectedCollection && 'opacity-50 cursor-not-allowed'">
              <div class="relative">
                <input
                  type="checkbox"
                  v-model="enableRerank"
                  class="sr-only peer"
                  :disabled="!selectedCollection"
                >
                <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-300 peer-focus:ring-offset-1 rounded-full transition-colors duration-200 peer-checked:bg-green-500"></div>
                <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all duration-200 peer-checked:translate-x-5 peer-checked:border-white shadow-sm"></div>
              </div>
            </label>
          </div>

          <div v-if="enableRerank" class="space-y-2 mt-2 pl-2 border-l-2 border-green-200">
            <select
              v-model="selectedRerankModel"
              class="w-full px-2 py-1 text-sm border border-gray-300 rounded-lg"
              :disabled="loadingRerankModels"
            >
              <option :value="null">选择模型</option>
              <option v-for="model in rerankModels" :key="model.id" :value="model">
                {{ model.provider_display_name }} - {{ model.model_display_name }}
              </option>
            </select>
            <!-- Top-N 滑块 -->
            <div>
              <div class="flex justify-between items-center mb-1.5">
                <label class="text-sm font-semibold text-green-500 flex items-center gap-1">
                  Top-N
                  <span
                    class="tooltip-icon"
                    data-tooltip="Rerank 后返回的最终结果数，必须小于等于 Top-K"
                  >
                    <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                      <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                      <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                      <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                    </svg>
                  </span>
                </label>
                <span class="text-sm font-semibold text-green-500">{{ rerankTopN }}</span>
              </div>
              <input
                type="range"
                v-model.number="rerankTopN"
                min="1"
                max="20"
                class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-green"
              >
            </div>
          </div>
        </div>
      </div>

      <!-- 3. 提示词配置 -->
      <div class="space-y-2">
        <PromptTemplateSelector ref="promptTemplateSelectorRef" @update:config="handlePromptConfigUpdate" />
      </div>

      <!-- 4. LLM 配置 -->
      <div class="space-y-2">
        <LLMParameters ref="llmParametersRef" @update:config="handleLLMConfigUpdate" />
      </div>
    </div>

    <!-- 右侧：主操作区 -->
    <div class="flex-1 flex flex-col gap-4 min-w-0">
      <!-- 顶部输入区 -->
      <div class="bg-white border border-gray-200 rounded-lg p-4 shadow-sm">
        <div class="flex items-end gap-3">
          <div class="flex-1">
            <label class="text-sm font-semibold text-gray-700 block mb-2">请输入你的问题</label>
            <textarea
              v-model="question"
              rows="3"
              placeholder="例如：什么是机器学习？"
              class="w-full px-4 py-2.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent resize-y disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="!canSubmit || isProcessing"
              @keydown.enter.ctrl="handleAsk"
            ></textarea>
          </div>
          <button
            @click="handleAsk"
            :disabled="!canAsk || isProcessing"
            class="px-6 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors shadow-sm flex items-center gap-2 self-end"
          >
            <svg v-if="!isProcessing" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
            <svg v-else class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            {{ isProcessing ? '处理中...' : '提问' }}
          </button>
        </div>
      </div>

      <!-- 底部结果区 -->
      <div class="flex-1 flex flex-col gap-4 min-h-0">
        <!-- 检索结果展示（可折叠） -->
        <div v-if="searchResults" class="bg-white border border-gray-200 rounded-lg p-4 flex-shrink-0">
          <div class="flex items-center justify-between mb-3">
            <h3 class="text-base font-semibold text-gray-900">检索结果</h3>
            <div class="flex items-center gap-3">
              <span class="text-sm text-gray-500">找到 <span class="font-semibold text-indigo-600">{{ searchResults.total }}</span> 条结果</span>
              <button
                @click="showSearchResults = !showSearchResults"
                class="text-sm text-indigo-600 hover:text-indigo-700"
              >
                {{ showSearchResults ? '收起' : '展开' }}
              </button>
            </div>
          </div>
          <div v-if="showSearchResults" class="space-y-2 max-h-60 overflow-y-auto">
            <div
              v-for="(result, idx) in searchResults.results"
              :key="result.id"
              class="p-3 bg-gray-50 rounded border border-gray-200"
            >
              <div class="flex items-center gap-2 mb-1">
                <span class="text-xs font-mono text-gray-500">#{{ idx + 1 }}</span>
                <span class="text-xs px-2 py-0.5 bg-indigo-50 text-indigo-700 rounded font-medium">
                  {{ getResultScore(result) }}
                </span>
              </div>
              <p class="text-sm text-gray-800 line-clamp-2">{{ result.content }}</p>
            </div>
          </div>
        </div>

        <!-- 答案生成区 -->
        <div class="flex-1 min-h-0">
          <AnswerRenderer ref="answerRendererRef" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useToast } from '@/composables/useToast'
import AnswerRenderer from '@/components/workflow/AnswerRenderer.vue'
import LLMParameters from '@/components/workflow/LLMParameters.vue'
import PromptTemplateSelector from '@/components/workflow/PromptTemplateSelector.vue'
import { documentQAStream, documentQASearch, type StreamChunk } from '@/services/documentQAApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/embeddingModelApi'
import { getRerankModels, type RerankModel } from '@/services/rerankModelApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'

const toast = useToast()

// 部署类型
const deploymentTypes = [
  { value: 'local' as const, label: '本地' },
  { value: 'cloud' as const, label: '云端' }
]

// 向量数据库相关
const deploymentType = ref<'local' | 'cloud' | null>(null)
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// Collection 相关
const collections = ref<CollectionInfo[]>([])
const selectedCollection = ref<CollectionInfo | null>(null)
const loadingCollections = ref(false)

// 嵌入模型
const embeddingModels = ref<EmbeddingModel[]>([])
const selectedEmbeddingModel = ref<EmbeddingModel | null>(null)
const selectedDimension = ref<number | null>(null)
const loadingEmbeddingModels = ref(false)

// 检索参数
const topK = ref(10)
const threshold = ref(0.5)

// Rerank 参数
const enableRerank = ref(false)
const rerankModels = ref<RerankModel[]>([])
const selectedRerankModel = ref<RerankModel | null>(null)
const loadingRerankModels = ref(false)
const rerankTopN = ref(5)

// 提示词和 LLM 配置
const promptConfig = ref<any>({})
const llmConfig = ref<any>({})

// 问题
const question = ref('')

// 状态
const searchResults = ref<any>(null)
const isProcessing = ref(false)
const showSearchResults = ref(true)

// 组件引用
const answerRendererRef = ref<InstanceType<typeof AnswerRenderer>>()
const promptTemplateSelectorRef = ref<InstanceType<typeof PromptTemplateSelector>>()
const llmParametersRef = ref<InstanceType<typeof LLMParameters>>()

// 计算属性
const filteredVectorDbs = computed(() => {
  if (!deploymentType.value) return []
  return vectorDbs.value.filter(db => {
    if (deploymentType.value === 'local') return db.is_local === true
    return db.is_local === false
  })
})

const filteredEmbeddingModels = computed(() => {
  if (!selectedCollection.value) return []
  const collectionDimension = selectedCollection.value.dimension
  return embeddingModels.value.filter(model =>
    model.dimensions.includes(collectionDimension)
  )
})

// 检查是否可以提交问题（不包括问题内容本身）
const canSubmit = computed(() => {
  return !!(
    selectedVectorDb.value &&
    selectedCollection.value &&
    selectedEmbeddingModel.value &&
    selectedDimension.value &&
    llmConfig.value.llm_provider &&
    llmConfig.value.llm_model
  )
})

// 检查是否有有效的问题可以提交
const canAsk = computed(() => {
  return canSubmit.value && question.value.trim()
})

// 方法
const setDeploymentType = (type: 'local' | 'cloud') => {
  deploymentType.value = deploymentType.value === type ? null : type
  handleDeploymentTypeChange()
}

const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  question.value = ''
  answerRendererRef.value?.reset()
}

const handleVectorDbChange = () => {
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  loadCollections()
}

const handleCollectionChange = () => {
  searchResults.value = null
  selectedDimension.value = null
  if (selectedEmbeddingModel.value && selectedCollection.value) {
    const collectionDimension = selectedCollection.value.dimension
    if (!selectedEmbeddingModel.value.dimensions.includes(collectionDimension)) {
      selectedEmbeddingModel.value = null
      selectedDimension.value = null
    } else {
      // 如果当前模型支持集合维度，自动选中该维度
      selectedDimension.value = collectionDimension
    }
  }
}

const handleEmbeddingModelChange = () => {
  searchResults.value = null
  // 自动锁定为集合的维度
  if (selectedEmbeddingModel.value && selectedCollection.value) {
    selectedDimension.value = selectedCollection.value.dimension
  }
}

const handlePromptConfigUpdate = (config: any) => {
  promptConfig.value = config
}

const handleLLMConfigUpdate = (config: any) => {
  llmConfig.value = config
}

// 获取集合中存储的嵌入模型名称
const getStoredModelName = () => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (stored) {
    return stored.model_name || stored.model
  }
  return '-'
}

// 检查是否有存储的模型信息
const hasStoredModelInfo = () => {
  return !!selectedCollection.value?.embedding_models_used?.primary
}

// 检查当前选择的模型是否与存储的模型匹配
const isMatchingStoredModel = (model: any) => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (!stored) return false
  return model.provider === stored.provider && model.model_name === stored.model
}

const getResultScore = (result: any) => {
  if (result.rerank_score !== undefined) {
    return `Rerank: ${result.rerank_score.toFixed(4)}`
  }
  return `Score: ${result.score.toFixed(4)}`
}

const handleAsk = async () => {
  if (!canAsk.value || isProcessing.value) return

  isProcessing.value = true
  answerRendererRef.value?.reset()

  const request = {
    // 知识库配置
    provider: selectedVectorDb.value!.provider,
    vector_db_name: selectedVectorDb.value!.vector_db_name,
    collection_name: selectedCollection.value!.name,
    // 问题
    question: question.value.trim(),
    // 检索配置
    embedding_provider: selectedEmbeddingModel.value!.provider,
    embedding_model: selectedEmbeddingModel.value!.model_name,
    dimension: selectedDimension.value ?? selectedCollection.value!.dimension,
    top_k: enableRerank.value ? topK.value : topK.value,
    threshold: threshold.value > 0 ? threshold.value : undefined,
    metric_type: selectedCollection.value!.metric_type,
    // Rerank 配置
    rerank_provider: enableRerank.value ? selectedRerankModel.value?.provider : undefined,
    rerank_model: enableRerank.value ? selectedRerankModel.value?.model_name : undefined,
    recall_top_k: enableRerank.value ? topK.value : undefined,
    rerank_top_n: enableRerank.value ? rerankTopN.value : undefined,
    // 提示词配置
    ...promptConfig.value,
    // LLM 配置
    ...llmConfig.value
  }

  // 从 LLM 参数中获取 stream 设置，默认为 true
  const llmParameters = llmConfig.value?.llm_parameters || {}
  const enableStream = llmParameters.stream !== false  // 默认启用流式

  try {
    if (enableStream) {
      // 流式模式
      answerRendererRef.value?.setGenerating(true)
      for await (const chunk of documentQAStream(request)) {
        if (chunk.type === 'search_result') {
          searchResults.value = chunk.data
        } else if (chunk.type === 'answer_chunk') {
          answerRendererRef.value?.appendAnswer(chunk.content || '')
        } else if (chunk.type === 'done') {
          answerRendererRef.value?.setGenerating(false)
          answerRendererRef.value?.setStats(chunk.stats)
          toast.success('知识问答完成！')
        } else if (chunk.type === 'error') {
          answerRendererRef.value?.setGenerating(false)
          toast.error(chunk.error || '知识问答失败')
        }
      }
    } else {
      // 非流式模式：显示加载状态，但答案一次性完整显示（无光标）
      answerRendererRef.value?.setGenerating(true)
      const response = await documentQASearch(request)

      if (response.success && response.data) {
        searchResults.value = response.data.search_results
        // 先停止生成状态，再设置答案（避免光标闪烁）
        answerRendererRef.value?.setGenerating(false)
        answerRendererRef.value?.setAnswer(response.data.answer)
        answerRendererRef.value?.setStats(response.data.stats)
        toast.success('知识问答完成！')
      } else {
        answerRendererRef.value?.setGenerating(false)
        toast.error(response.message || '知识问答失败')
      }
    }
  } catch (error: any) {
    answerRendererRef.value?.setGenerating(false)
    toast.error(error.message || '知识问答失败')
  } finally {
    isProcessing.value = false
  }
}

// 加载数据
const loadVectorDatabases = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      vectorDbs.value = res.data.items.filter(db => db.enable)
    }
  } catch (error: any) {
    toast.error(error.message || '加载向量数据库失败')
  } finally {
    loadingVectorDbs.value = false
  }
}

const loadCollections = async () => {
  if (!selectedVectorDb.value) return
  loadingCollections.value = true
  try {
    const res = await listCollections(selectedVectorDb.value.provider, selectedVectorDb.value.vector_db_name, 1, 100)
    if (res.success && res.data) {
      collections.value = res.data.items
    }
  } catch (error: any) {
    toast.error(error.message || '加载集合列表失败')
  } finally {
    loadingCollections.value = false
  }
}

const loadEmbeddingModels = async () => {
  loadingEmbeddingModels.value = true
  try {
    const res = await getEmbeddingModels(1, 100)
    if (res.success && res.data) {
      embeddingModels.value = res.data.items.filter(model => model.is_enabled)
    }
  } catch (error: any) {
    toast.error(error.message || '加载嵌入模型失败')
  } finally {
    loadingEmbeddingModels.value = false
  }
}

const loadRerankModels = async () => {
  loadingRerankModels.value = true
  try {
    const res = await getRerankModels(1, 1000)
    if (res.success && res.data) {
      rerankModels.value = res.data.items.filter(m => m.is_enabled)
    }
  } catch (error: any) {
    toast.error(error.message || '加载 Rerank 模型失败')
  } finally {
    loadingRerankModels.value = false
  }
}

// 监听集合变化，自动选择第一个兼容的嵌入模型
watch(selectedCollection, async (newCollection) => {
  if (newCollection && !selectedEmbeddingModel.value) {
    // 找到第一个支持该集合维度的嵌入模型
    const compatibleModel = embeddingModels.value.find(model =>
      model.dimensions.includes(newCollection.dimension)
    )
    if (compatibleModel) {
      selectedEmbeddingModel.value = compatibleModel
      selectedDimension.value = newCollection.dimension
    }
  }
})

// 监听 Rerank 启用状态，更新滑块进度条
watch(enableRerank, async (enabled) => {
  if (enabled) {
    await nextTick()
    updateRangeProgress()
  }
})

// 监听滑块值变化，更新进度条
watch([topK, threshold, rerankTopN], () => {
  updateRangeProgress()
})

// 更新滑块进度条
const updateRangeProgress = () => {
  const ranges = document.querySelectorAll('input[type="range"]')
  ranges.forEach(range => {
    const isGreen = range.classList.contains('range-green')
    const isCyan = range.classList.contains('range-cyan')
    const updateProgress = () => {
      const min = parseFloat(range.min)
      const max = parseFloat(range.max)
      const val = parseFloat(range.value)
      const percentage = ((val - min) / (max - min)) * 100
      let color = '#3b82f6' // 默认蓝色
      if (isGreen) {
        color = '#10b981' // 绿色
      } else if (isCyan) {
        color = '#06b6d4' // 青色
      }
      range.style.setProperty('--progress', percentage + '%')
      range.style.setProperty('--progress-color', color)
    }
    updateProgress()
    range.addEventListener('input', updateProgress)
  })
}

onMounted(() => {
  loadVectorDatabases()
  loadEmbeddingModels()
  loadRerankModels()

  // 初始化滑块进度条样式
  updateRangeProgress()
})
</script>

<style scoped>
/* Tooltip 图标样式 */
.tooltip-icon {
  @apply inline-flex items-center justify-center cursor-pointer relative;
}

.tooltip-icon::before {
  content: attr(data-tooltip);
  @apply absolute left-full top-1/2 -translate-y-1/2 ml-2 px-3 py-2 bg-white text-gray-900 text-sm font-normal border border-gray-300 rounded-lg whitespace-normal opacity-0 invisible pointer-events-none transition-all duration-200 z-50 w-48;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
}

.tooltip-icon:hover::before {
  @apply opacity-100 visible;
}

/* 滑块样式 */
input[type="range"] {
  -webkit-appearance: none;
  appearance: none;
  background: transparent;
}

input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  margin-top: -6px;
  transition: transform 0.1s;
}

input[type="range"]::-moz-range-thumb {
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  transition: transform 0.1s;
}

input[type="range"]::-webkit-slider-thumb:hover {
  transform: scale(1.1);
}

input[type="range"]::-moz-range-thumb:hover {
  transform: scale(1.1);
}

/* 滑块轨道进度条 */
input[type="range"]::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color, #3b82f6) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px;
  height: 4px;
}

input[type="range"]::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color, #3b82f6) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px;
  height: 4px;
}

/* 青色滑块 */
input[type="range"].range-cyan {
  accent-color: #06b6d4 !important;
}

input[type="range"].range-cyan::-webkit-slider-thumb {
  border-color: #06b6d4 !important;
}

input[type="range"].range-cyan::-moz-range-thumb {
  border-color: #06b6d4 !important;
}

/* 绿色滑块 (Rerank) */
input[type="range"].range-green {
  accent-color: #10b981 !important;
}

input[type="range"].range-green::-webkit-slider-thumb {
  border-color: #10b981 !important;
}

input[type="range"].range-green::-moz-range-thumb {
  border-color: #10b981 !important;
}
</style>
