<template>
  <div class="flex flex-col h-full">
    <PageHead title="检索调试" subtitle="独立测试向量检索，对比 rerank 前后效果，调试 top_k 与阈值" />
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
      <!-- 左侧：参数配置区 -->
      <div class="w-96 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-5 overflow-y-auto">
        <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">检索配置</h2>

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
              v-model="selectedVectorDbId"
              class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
              @change="handleVectorDbChange"
              :disabled="!deploymentType || loadingDbs"
            >
              <option :value="null">{{ deploymentType ? '选择数据库' : '先选择部署类型' }}</option>
              <option v-for="db in filteredVectorDbs" :key="db.id" :value="db.id">
                {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
              </option>
            </select>
            <!-- 集合名称 -->
            <div>
              <label class="text-sm font-semibold text-gray-700 block mb-1.5">集合名称</label>
              <select
                v-model="form.collectionName"
                class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
                :disabled="!selectedVectorDb || loadingCollections"
                @change="handleCollectionChange"
              >
                <option value="">{{ loadingCollections ? '加载中...' : (collections.length > 0 ? '选择集合' : '暂无集合') }}</option>
                <option v-for="c in collections" :key="c.name" :value="c.name">
                  {{ c.name }} {{ c.dimension ? `(${c.dimension}维)` : '' }}
                </option>
              </select>
            </div>
          </div>
        </div>

        <!-- 2. 检索参数 -->
        <div class="space-y-2 mt-4">
          <div class="flex justify-between items-center">
            <h3 class="text-lg font-bold text-emerald-600 flex items-center gap-2">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
              检索参数
            </h3>
            <button
              v-if="qaDefaults"
              @click="resetToQaDefaults"
              class="text-xs text-indigo-600 hover:text-indigo-700 flex items-center gap-1 px-2 py-1 rounded hover:bg-indigo-50 transition-colors"
              title="重置为知识问答配置默认值"
            >
              <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
              重置配置
            </button>
          </div>
          <div class="space-y-2">
            <!-- 嵌入模型 -->
            <div>
              <label class="text-sm font-semibold text-blue-600 block mb-1.5">嵌入模型</label>
              <select
                v-model="form.embeddingModelId"
                class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
                :disabled="!selectedVectorDb || loadingEmbeddingModels"
                @change="handleEmbeddingModelChange"
              >
                <option :value="null">{{ loadingEmbeddingModels ? '加载中...' : '选择模型' }}</option>
                <option v-for="m in enabledEmbeddingModels" :key="m.id" :value="m.id">
                  {{ m.provider_display_name }} - {{ m.model_display_name }}
                </option>
              </select>
            </div>

            <!-- Top-N -->
            <div>
              <div class="flex justify-between items-center mb-1.5">
                <label class="text-sm font-semibold text-cyan-600">向量检索候选数 Top-N</label>
                <span class="text-sm font-semibold text-cyan-600">{{ form.topN }}</span>
              </div>
              <input
                type="range"
                v-model.number="form.topN"
                min="1"
                max="200"
                class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
                :style="getRangeStyle(form.topN, 1, 200, '#3b82f6')"
              >
            </div>

            <!-- Top-K -->
            <div>
              <div class="flex justify-between items-center mb-1.5">
                <label class="text-sm font-semibold text-cyan-600">最终返回数量 Top-K</label>
                <span class="text-sm font-semibold text-cyan-600">{{ form.topK }}</span>
              </div>
              <input
                type="range"
                v-model.number="form.topK"
                min="1"
                max="200"
                class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
                :style="getRangeStyle(form.topK, 1, 200, '#3b82f6')"
              >
            </div>

            <!-- 阈值 -->
            <div>
              <div class="flex justify-between items-center mb-1.5">
                <label class="text-sm font-semibold text-cyan-600">相似度阈值</label>
                <span class="text-sm font-semibold text-cyan-600">{{ form.threshold.toFixed(2) }}</span>
              </div>
              <input
                type="range"
                v-model.number="form.threshold"
                min="0"
                max="1"
                step="0.01"
                class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-cyan"
                :disabled="form.enableHybrid"
                :style="getRangeStyle(form.threshold, 0, 1, '#06b6d4')"
              >
              <p v-if="form.enableHybrid" class="text-xs text-gray-400 mt-1">混合检索开启时不套相似度阈值（RRF 分不是余弦）</p>
            </div>
          </div>
        </div>

        <!-- 混合检索 -->
        <div class="space-y-2 mt-4">
          <div class="flex items-center justify-between">
            <h3 class="text-lg font-bold text-indigo-500 flex items-center gap-2">
              混合检索
            </h3>
            <label class="inline-flex items-center cursor-pointer" :class="(!selectedVectorDb || !hybridSupported) && 'opacity-50 cursor-not-allowed'">
              <div class="relative">
                <input type="checkbox" v-model="form.enableHybrid" class="sr-only peer" :disabled="!selectedVectorDb || !hybridSupported">
                <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full transition-colors duration-200 peer-checked:bg-indigo-500"></div>
                <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all duration-200 peer-checked:translate-x-5 peer-checked:border-white shadow-sm"></div>
              </div>
            </label>
          </div>
          <p class="text-xs text-gray-500">
            {{ hybridSupported ? '稠密 + 稀疏全库双路，RRF 融合。打开后可用短专名验收词法召回。' : '当前向量库 hybrid_support 不是 native，无法启用混合检索。' }}
          </p>
        </div>

        <!-- 3. Rerank -->
        <div class="space-y-2 mt-4">
          <div class="flex items-center justify-between">
            <h3 class="text-lg font-bold text-green-500 flex items-center gap-2">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4h13M3 8h9m-9 4h6m4 0l4-4m0 0l4 4m-4-4v12" />
              </svg>
              Rerank
            </h3>
            <label class="inline-flex items-center cursor-pointer" :class="!selectedVectorDb && 'opacity-50 cursor-not-allowed'">
              <div class="relative">
                <input type="checkbox" v-model="form.enableRerank" class="sr-only peer" :disabled="!selectedVectorDb">
                <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-300 rounded-full transition-colors duration-200 peer-checked:bg-green-500"></div>
                <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all duration-200 peer-checked:translate-x-5 peer-checked:border-white shadow-sm"></div>
              </div>
            </label>
          </div>

          <div v-if="form.enableRerank" class="space-y-2">
            <!-- Rerank 模型 -->
            <div>
              <label class="text-sm font-semibold text-green-500 block mb-1.5">Rerank 模型</label>
              <select
                v-model="form.rerankModelId"
                class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
                :disabled="loadingRerankModels"
              >
                <option :value="null">选择模型</option>
                <option v-for="m in enabledRerankModels" :key="m.id" :value="m.id">
                  {{ m.provider_display_name }} - {{ m.model_display_name }}
                </option>
              </select>
            </div>

            <!-- Rerank Top-N -->
            <div>
              <div class="flex justify-between items-center mb-1.5">
                <label class="text-sm font-semibold text-green-500">Rerank 返回数量 Top-N</label>
                <span class="text-sm font-semibold text-green-500">{{ form.rerankTopN }}</span>
              </div>
              <input
                type="range"
                v-model.number="form.rerankTopN"
                min="1"
                max="200"
                class="w-full h-2 rounded-lg appearance-none cursor-pointer range-green"
                style="accent-color: #10b981;"
                :style="getRangeStyle(form.rerankTopN, 1, 200, '#14b8a6')"
              >
            </div>

            <!-- Rerank 阈值 -->
            <div>
              <div class="flex justify-between items-center mb-1.5">
                <label class="text-sm font-semibold text-green-500">Rerank 阈值</label>
                <span class="text-sm font-semibold text-green-500">{{ form.rerankThreshold.toFixed(2) }}</span>
              </div>
              <input
                type="range"
                v-model.number="form.rerankThreshold"
                min="0"
                max="1"
                step="0.01"
                class="w-full h-2 rounded-lg appearance-none cursor-pointer range-green"
                style="accent-color: #10b981;"
                :disabled="form.enableHybrid"
                :style="getRangeStyle(form.rerankThreshold, 0, 1, '#14b8a6')"
              >
              <p v-if="form.enableHybrid" class="text-xs text-gray-400 mt-1">混合检索开启时精排只取 Top-N</p>
            </div>
          </div>
        </div>
      </div>

      <!-- 右侧：检索区域 -->
      <div class="flex-1 flex flex-col gap-4">
        <!-- 顶部输入区 -->
        <div class="bg-white border border-gray-200 rounded-lg p-4 shadow-sm">
          <div class="flex items-center gap-3">
            <div class="flex-1 relative">
              <textarea
                v-model="query"
                rows="2"
                placeholder="输入查询文本..."
                class="w-full px-4 py-2.5 pr-14 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent resize-y overflow-hidden min-h-[44px] max-h-[200px] disabled:bg-gray-100 disabled:text-gray-400"
                :disabled="!selectedVectorDb"
                @keydown.enter.prevent="handleEnterKey"
              ></textarea>
              <button
                @click="handleSearch"
                :disabled="!canSearch || loading"
                class="absolute right-3 top-1/2 -translate-y-1/2 p-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors shadow-sm"
              >
                <svg v-if="!loading" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                </svg>
                <svg v-else class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                  <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
              </button>
            </div>
          </div>
          <!-- 模型信息 -->
          <div v-if="selectedEmbeddingModel" class="mt-3 flex items-center gap-3 text-sm flex-wrap">
            <span class="px-2.5 py-0.5 bg-indigo-50 text-indigo-700 rounded-lg text-sm font-semibold">
              {{ selectedEmbeddingModel.model_display_name }}
            </span>
            <span v-if="selectedVectorDb" class="px-2 py-0.5 bg-green-50 text-green-700 rounded text-sm font-medium border border-green-200">
              {{ selectedVectorDb.vector_db_display_name }}
            </span>
          </div>
        </div>

        <!-- 底部渲染区：检索结果 -->
        <div class="flex-1 bg-white border border-gray-200 rounded-lg p-4 overflow-y-auto">
          <!-- 空状态 -->
          <div v-if="!results && !loading" class="h-full flex flex-col items-center justify-center text-gray-400">
            <svg class="w-16 h-16 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
            <p class="text-sm">输入查询内容后点击搜索</p>
          </div>

          <!-- 加载状态 -->
          <div v-if="loading" class="h-full flex items-center justify-center">
            <div class="flex flex-col items-center gap-3 text-gray-400">
              <div class="h-8 w-8 animate-spin rounded-full border-3 border-gray-200 border-t-blue-600"></div>
              <p class="text-sm">检索中...</p>
            </div>
          </div>

          <!-- 结果展示 -->
          <div v-if="results && !loading" class="space-y-4">
            <!-- 统计信息 -->
            <div class="flex items-center justify-between pb-3 border-b border-gray-200">
              <div>
                <h3 class="text-base font-semibold text-gray-900">检索结果</h3>
                <p class="text-sm text-gray-500 mt-1">
                  找到 <span class="font-semibold text-indigo-600">{{ results.results.length }}</span> 条结果
                  <span v-if="isRerankResult && results.recall_count" class="ml-2 text-green-500">| 从召回 <span class="font-semibold">{{ results.recall_count }}</span> 条中重排序</span>
                </p>
                <p class="text-xs text-gray-400 mt-1 flex items-center gap-3 flex-wrap">
                  <span v-if="results.model_used">模型: {{ results.model_used }}</span>
                  <span v-if="results.search_latency_ms" class="px-2 py-0.5 bg-blue-100 rounded text-blue-700">{{ results.search_latency_ms.toFixed(0) }} ms</span>
                  <template v-if="isRerankResult">
                    <span class="px-2 py-0.5 bg-green-100 rounded text-green-700 font-medium">Rerank: 越大越好 [0-1]</span>
                  </template>
                </p>
              </div>
              <div class="text-right">
                <p class="text-sm text-gray-500">Top-K</p>
                <p class="text-xl font-bold" :class="isRerankResult ? 'text-green-600' : 'text-indigo-600'">{{ isRerankResult ? form.rerankTopN : form.topK }}</p>
              </div>
            </div>

            <!-- 结果列表 -->
            <div v-if="results.results.length > 0" class="space-y-3">
              <div
                v-for="result in results.results"
                :key="result.id"
                class="group bg-gray-50 hover:bg-white border border-gray-200 hover:border-indigo-300 rounded-lg p-4 transition-all"
              >
                <div class="flex items-start gap-3">
                  <!-- 排名 -->
                  <div class="flex-shrink-0 relative">
                    <div
                      :class="[
                        'w-10 h-10 rounded-full flex items-center justify-center text-base font-bold',
                        result.rank === 1 ? 'bg-yellow-100 text-yellow-700' :
                        result.rank === 2 ? 'bg-gray-100 text-gray-600' :
                        result.rank === 3 ? 'bg-orange-100 text-cyan-600' :
                        'bg-indigo-50 text-indigo-600'
                      ]"
                    >
                      {{ result.rank }}
                    </div>
                    <!-- Rerank 排名变化 -->
                    <div v-if="isRerankResult && result.rank_delta != null && result.rank_delta !== 0" class="absolute -bottom-1 -right-1">
                      <span
                        :class="[
                          'flex items-center justify-center w-5 h-5 rounded-full text-xs font-bold',
                          result.rank_delta > 0 ? 'bg-green-500 text-white' : 'bg-red-400 text-white'
                        ]"
                      >
                        {{ result.rank_delta > 0 ? '↑' : '↓' }}
                      </span>
                    </div>
                  </div>

                  <!-- 内容 -->
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center justify-between mb-2">
                      <div class="flex items-center gap-2 min-w-0">
                        <span class="text-sm font-mono text-gray-500 truncate">#{{ result.id }}</span>
                        <span
                          v-if="chunkLevel(result) === 'parent'"
                          class="shrink-0 px-1.5 py-0.5 rounded text-xs font-semibold bg-amber-100 text-amber-800 border border-amber-200"
                        >父块</span>
                        <span
                          v-else-if="chunkLevel(result) === 'child'"
                          class="shrink-0 px-1.5 py-0.5 rounded text-xs font-semibold bg-sky-100 text-sky-800 border border-sky-200"
                        >子块</span>
                      </div>
                      <div class="flex items-center gap-1.5">
                        <!-- 普通检索分数 -->
                        <template v-if="!isRerankResult || result.rerank_score == null">
                          <div class="flex items-center gap-1 px-1.5 py-0.5 bg-blue-50 border border-blue-200 rounded">
                            <span class="text-xs text-blue-600 font-medium">相似度</span>
                            <span class="text-xs font-semibold text-blue-700">{{ formatFloat(result.score) }}</span>
                          </div>
                        </template>
                        <!-- Rerank 分离显示 -->
                        <template v-else>
                          <div class="flex items-center gap-1 px-1 py-0.5 bg-blue-50 border border-blue-200 rounded">
                            <span class="text-xs text-blue-600 font-medium">向量</span>
                            <span class="text-xs font-semibold text-blue-700">{{ formatFloat(result.original_score ?? result.original_raw_score ?? result.score) }}</span>
                          </div>
                          <div class="flex items-center gap-1 px-1 py-0.5 bg-green-50 border border-green-200 rounded">
                            <span class="text-xs text-green-600 font-medium">Rerank</span>
                            <span class="text-xs font-semibold text-green-700">{{ formatFloat(result.rerank_score!) }}</span>
                          </div>
                        </template>
                      </div>
                    </div>

                    <p class="text-sm text-gray-800 leading-relaxed whitespace-pre-wrap">{{ result.content || '(无内容)' }}</p>

                    <!-- 元数据 -->
                    <div v-if="result.metadata && Object.keys(result.metadata).length > 0" class="mt-2 flex flex-wrap gap-1.5">
                      <span
                        v-for="(value, key) in result.metadata"
                        :key="String(key)"
                        class="inline-flex items-center px-2 py-0.5 rounded text-sm bg-gray-200 text-gray-700"
                      >
                        <span class="font-medium">{{ key }}:</span>
                        <span class="ml-1 truncate max-w-[150px]">{{ typeof value === 'object' ? JSON.stringify(value) : value }}</span>
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 空结果 -->
            <div v-else class="text-center py-12 bg-gray-50 rounded-lg border border-dashed border-gray-300">
              <p class="text-sm text-gray-500">未找到相似结果</p>
              <p class="text-sm text-gray-400 mt-1">尝试调整检索参数或阈值</p>
            </div>
          </div>

          <!-- 错误提示 -->
          <div v-if="errorMsg" class="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
            {{ errorMsg }}
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { useToast } from '@/composables/useToast'
import PageHead from '@/components/ui/PageHead.vue'
import { similaritySearch, type SimilaritySearchResponse } from '@/services/chat/similaritySearchApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/ai-config/vectorDatabaseApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/ai-config/embeddingModelApi'
import { getRerankModels, type RerankModel } from '@/services/ai-config/rerankModelApi'
import { getQAConfigDefaults, type QAConfigDefaults } from '@/services/qa-config/chatConfigApi'
import { listCollections, type CollectionInfo } from '@/services/pipeline/collectionApi'
import { createLogger } from '@/utils/logger'

const logger = createLogger('SimilaritySearch')

const toast = useToast()

// 部署类型
const deploymentTypes = [
  { value: 'local' as const, label: '本地' },
  { value: 'cloud' as const, label: '云端' }
]

const deploymentType = ref<'local' | 'cloud' | null>(null)
const loadingDbs = ref(false)
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDbId = ref<number | null>(null)

const loadingCollections = ref(false)
const collections = ref<CollectionInfo[]>([])

const loadingEmbeddingModels = ref(false)
const embeddingModels = ref<EmbeddingModel[]>([])
const loadingRerankModels = ref(false)
const rerankModels = ref<RerankModel[]>([])
const qaDefaults = ref<QAConfigDefaults | null>(null)

const query = ref('')
const loading = ref(false)
const results = ref<SimilaritySearchResponse | null>(null)
const errorMsg = ref('')
const isRerankResult = ref(false)

const form = ref({
  collectionName: '',
  embeddingModelId: null as number | null,
  topN: 100,
  topK: 10,
  threshold: 0.0,
  enableHybrid: false,
  enableRerank: false,
  rerankModelId: null as number | null,
  rerankTopN: 5,
  rerankThreshold: 0.0,
})

const selectedVectorDb = computed(() =>
  vectorDbs.value.find(db => db.id === selectedVectorDbId.value)
)

const hybridSupported = computed(() => selectedVectorDb.value?.hybrid_support === 'native')

const selectedCollection = computed(() => 
  collections.value.find(c => c.name === form.value.collectionName)
)

const filteredVectorDbs = computed(() => {
  if (!deploymentType.value) return []
  return vectorDbs.value.filter(db =>
    deploymentType.value === 'local' ? db.is_local : !db.is_local
  )
})

const enabledEmbeddingModels = computed(() =>
  embeddingModels.value.filter(m => m.is_enabled)
)

const enabledRerankModels = computed(() =>
  rerankModels.value.filter(m => m.is_enabled)
)

const selectedEmbeddingModel = computed(() =>
  embeddingModels.value.find(m => m.id === form.value.embeddingModelId)
)

const canSearch = computed(() =>
  selectedVectorDb.value &&
  form.value.collectionName.trim().length > 0 &&
  query.value.trim().length > 0 &&
  selectedEmbeddingModel.value &&
  (!form.value.enableRerank || form.value.rerankModelId != null)
)

const setDeploymentType = (type: 'local' | 'cloud') => {
  deploymentType.value = deploymentType.value === type ? null : type
  selectedVectorDbId.value = null
  form.value.collectionName = ''
  collections.value = []
  results.value = null
  isRerankResult.value = false
  errorMsg.value = ''
}

const handleVectorDbChange = async () => {
  form.value.collectionName = ''
  collections.value = []
  results.value = null
  isRerankResult.value = false
  errorMsg.value = ''

  if (selectedVectorDb.value) {
    loadingCollections.value = true
    try {
      const res = await listCollections(selectedVectorDb.value.provider, selectedVectorDb.value.vector_db_name)
      if (res.success && res.data) {
        collections.value = Array.isArray(res.data) ? res.data : (res.data.items || [])
        logger.info(`[集合加载成功] 数据库=${selectedVectorDb.value.vector_db_name} 数量=${collections.value.length}`)
        if (collections.value.length > 0) {
          form.value.collectionName = collections.value[0].name
          handleCollectionChange()
        }
      }
    } catch (e) {
      logger.error('[集合加载失败]', e)
      toast.error('获取集合列表失败')
    } finally {
      loadingCollections.value = false
    }
  }
}

const isInitializing = ref(false)

const handleCollectionChange = () => {
  results.value = null
  isRerankResult.value = false
  
  if (selectedCollection.value && selectedCollection.value.dimension) {
    const targetDim = selectedCollection.value.dimension
    // 尝试寻找维度匹配的模型
    const match = enabledEmbeddingModels.value.find(m => m.dimensions.includes(targetDim))
    if (match) {
      form.value.embeddingModelId = match.id
      if (!isInitializing.value) {
        toast.info(`已自动匹配维度为 ${targetDim} 的嵌入模型: ${match.model_display_name}`)
      }
    } else {
      if (!isInitializing.value) {
        toast.warning(`当前暂无维度为 ${targetDim} 的已启用嵌入模型，请手动检查`)
      }
    }
  }
}

const handleEmbeddingModelChange = () => {
  results.value = null
  isRerankResult.value = false
  
  if (selectedEmbeddingModel.value && selectedCollection.value && selectedCollection.value.dimension) {
    if (!selectedEmbeddingModel.value.dimensions.includes(selectedCollection.value.dimension)) {
      if (!isInitializing.value) {
        toast.warning(`警告：模型维度 (${selectedEmbeddingModel.value.dimensions.join(',')}) 与集合维度 (${selectedCollection.value.dimension}) 可能不匹配`)
      }
    }
  }
}

const handleEnterKey = (e: KeyboardEvent) => {
  if (!e.shiftKey) handleSearch()
}

const handleSearch = async () => {
  if (!canSearch.value || loading.value) return
  if (!selectedVectorDb.value || !selectedEmbeddingModel.value) return

  loading.value = true
  results.value = null
  errorMsg.value = ''
  isRerankResult.value = form.value.enableRerank

  try {
    const rerankModel = form.value.enableRerank
      ? enabledRerankModels.value.find(m => m.id === form.value.rerankModelId)
      : null

    if (form.value.enableRerank && !rerankModel) {
      toast.error('请选择 Rerank 模型')
      loading.value = false
      return
    }

    const res = await similaritySearch({
      provider: selectedVectorDb.value.provider,
      vector_db_name: selectedVectorDb.value.vector_db_name,
      collection_name: form.value.collectionName.trim(),
      query_text: query.value.trim(),
      embedding_provider: selectedEmbeddingModel.value.provider,
      embedding_model: selectedEmbeddingModel.value.model_name,
      dimension: selectedEmbeddingModel.value.dimensions[0],
      top_k: form.value.enableRerank ? form.value.topN : form.value.topK,
      threshold: form.value.enableHybrid || form.value.threshold <= 0 ? undefined : form.value.threshold,
      enable_hybrid_search: form.value.enableHybrid,
      hybrid_fallback_strategy: 'dense_only',
      rerank_provider: rerankModel?.provider,
      rerank_model: rerankModel?.model_name,
      recall_top_k: (form.value.enableRerank || form.value.enableHybrid) ? form.value.topN : undefined,
      rerank_top_n: rerankModel ? form.value.rerankTopN : undefined,
      rerank_threshold: form.value.enableHybrid
        ? undefined
        : (rerankModel && form.value.rerankThreshold > 0 ? form.value.rerankThreshold : undefined),
    })

    // 严谨提取结果数据
    let searchData: SimilaritySearchResponse | null = null
    if (res.data && Array.isArray(res.data.results)) {
      searchData = res.data
    } else if (Array.isArray((res as any).results)) {
      searchData = res as any
    }

    if (searchData) {
      results.value = searchData
      toast.success(`检索成功！找到 ${results.value.results.length} 条结果`)
    } else {
      toast.warning('未获取到有效的检索数据')
    }
  } catch (error: any) {
    const msg = error?.response?.data?.detail || error?.message || '检索失败'
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loading.value = false
  }
}

const resetToQaDefaults = () => {
  if (!qaDefaults.value) return
  const rc = qaDefaults.value.retrieval_config || {} as any
  form.value.topN = rc.retrieve_n ?? 100
  form.value.topK = rc.top_k ?? 10
  form.value.threshold = rc.similarity_threshold ?? 0.0
  form.value.enableHybrid = Boolean(rc.enable_hybrid_search) && hybridSupported.value
  form.value.enableRerank = rc.enable_rerank ?? false
  form.value.rerankTopN = rc.rerank_top_n ?? 5
  form.value.rerankThreshold = rc.rerank_threshold ?? 0.0
  toast.success('已重置为知识问答配置默认值')
}

const chunkLevel = (result: { custom_fields?: Record<string, any>; metadata?: Record<string, any> }) => {
  const level = result.custom_fields?.chunk_level ?? result.metadata?.chunk_level
  return typeof level === 'string' ? level : ''
}

const formatFloat = (num: number | null | undefined): string => {
  if (num === null || num === undefined) return '0'
  const str = num.toString()
  if (str.includes('.')) return str.replace(/\.?0+$/, '')
  return str
}

const getRangeStyle = (value: unknown, min: unknown, max: unknown, color = '#3b82f6') => {
  const parsedMin = Number(min ?? 0)
  const parsedMax = Number(max ?? 1)
  const parsedValue = Number(value ?? parsedMin)
  const safeRange = parsedMax - parsedMin || 1
  const clampedValue = Math.min(Math.max(parsedValue, parsedMin), parsedMax)
  const percentage = ((clampedValue - parsedMin) / safeRange) * 100
  return { '--progress': `${percentage}%`, '--progress-color': color }
}

// 级联约束
watch(() => form.value.topN, (val) => {
  if (form.value.topK > val) form.value.topK = val
  if (form.value.rerankTopN > form.value.topK) form.value.rerankTopN = form.value.topK
})

watch(() => form.value.topK, (val) => {
  if (val > form.value.topN) form.value.topK = form.value.topN
  if (form.value.rerankTopN > val) form.value.rerankTopN = val
})

watch(() => form.value.rerankTopN, (val) => {
  if (val > form.value.topK) form.value.rerankTopN = form.value.topK
})

watch(() => form.value.enableRerank, (enabled) => {
  if (enabled && !form.value.rerankModelId && enabledRerankModels.value.length > 0) {
    form.value.rerankModelId = enabledRerankModels.value[0].id
  }
})

watch(hybridSupported, (ok) => {
  if (!ok) form.value.enableHybrid = false
})

onMounted(async () => {
  isInitializing.value = true
  try {
    const [dbRes, embRes, rerankRes, qaRes] = await Promise.all([
      getVectorDatabases(),
      getEmbeddingModels(1, 100),
      getRerankModels(1, 100),
      getQAConfigDefaults().catch(() => null),
    ])

    vectorDbs.value = (dbRes.data?.items ?? []).filter(db => db.enable)
    embeddingModels.value = embRes.data?.items ?? []
    rerankModels.value = rerankRes.data?.items ?? []

    if (qaRes?.success && qaRes.data) {
      qaDefaults.value = qaRes.data
      const rc = qaRes.data.retrieval_config || {} as any
      form.value.topN = rc.retrieve_n ?? 100
      form.value.topK = rc.top_k ?? 10
      form.value.threshold = rc.similarity_threshold ?? 0.0
      form.value.enableRerank = rc.enable_rerank ?? false
      form.value.rerankTopN = rc.rerank_top_n ?? 5
      form.value.rerankThreshold = rc.rerank_threshold ?? 0.0
    }

    // 默认行为：寻找第一个有集合的数据库
    let foundDefault = false
    for (const db of vectorDbs.value) {
      selectedVectorDbId.value = db.id
      deploymentType.value = db.is_local ? 'local' : 'cloud'
      
      await handleVectorDbChange()
      
      if (collections.value.length > 0) {
        foundDefault = true
        break
      }
    }

    if (!foundDefault && vectorDbs.value.length > 0) {
      // 如果都没集合，至少选一个数据库和类型
      selectedVectorDbId.value = vectorDbs.value[0].id
      deploymentType.value = vectorDbs.value[0].is_local ? 'local' : 'cloud'
    }

    // 兜底：如果没有选到嵌入模型，选第一个
    if (!form.value.embeddingModelId && enabledEmbeddingModels.value.length > 0) {
      form.value.embeddingModelId = enabledEmbeddingModels.value[0].id
    }

    // Rerank 自动选中
    if (form.value.enableRerank && enabledRerankModels.value.length > 0) {
      form.value.rerankModelId = enabledRerankModels.value[0].id
    }
  } finally {
    isInitializing.value = false
  }
})
</script>

<style scoped>
.overflow-y-auto::-webkit-scrollbar { width: 6px; }
.overflow-y-auto::-webkit-scrollbar-track { background: transparent; }
.overflow-y-auto::-webkit-scrollbar-thumb { background: #e2e8f0; border-radius: 10px; }
.overflow-y-auto::-webkit-scrollbar-thumb:hover { background: #cbd5e1; }

input[type="range"] {
  -webkit-appearance: none;
  appearance: none;
  background: transparent;
}

input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 16px; height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0,0,0,0.1);
  margin-top: -6px;
}

input[type="range"]::-moz-range-thumb {
  width: 16px; height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
}

input[type="range"]::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px; height: 4px;
}

input[type="range"]::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px; height: 4px;
}

input[type="range"].range-green::-webkit-slider-thumb { border: 2px solid #10b981 !important; }
input[type="range"].range-green::-moz-range-thumb { border: 2px solid #10b981 !important; }
input[type="range"].range-green::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #10b981) 0%, var(--progress-color) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}
input[type="range"].range-green::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #10b981) 0%, var(--progress-color) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}

input[type="range"].accent-cyan::-webkit-slider-thumb { border: 2px solid #06b6d4 !important; }
input[type="range"].accent-cyan::-moz-range-thumb { border: 2px solid #06b6d4 !important; }
input[type="range"].accent-cyan::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #06b6d4) 0%, var(--progress-color) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}
input[type="range"].accent-cyan::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #06b6d4) 0%, var(--progress-color) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}
</style>
