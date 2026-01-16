<template>
  <div class="flex gap-4 h-full">
    <!-- 左侧配置区 -->
    <div class="w-96 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        相似度检索
      </h2>

      <!-- 部署类型选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">部署类型</h3>
        <div class="grid grid-cols-2 gap-2">
          <button
            v-for="type in deploymentTypes"
            :key="type.value"
            @click="setDeploymentType(type.value)"
            :class="[
              'px-3 py-2 text-sm font-medium rounded-md border transition-colors',
              deploymentType === type.value
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
            ]"
          >
            {{ type.label }}
          </button>
        </div>
      </div>

      <!-- 向量数据库选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">向量数据库</h3>
        <select
          v-model="selectedVectorDb"
          class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
          @change="handleVectorDbChange"
          :disabled="!deploymentType || loadingVectorDbs"
        >
          <option :value="null">{{ deploymentType ? '请选择数据库' : '请先选择部署类型' }}</option>
          <option
            v-for="db in filteredVectorDbs"
            :key="db.id"
            :value="db"
          >
            {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
          </option>
        </select>

        <!-- 已选数据库信息 -->
        <div v-if="selectedVectorDb" class="bg-gray-50 rounded-md border border-gray-200 p-2 space-y-1.5 text-xs">
          <div class="flex justify-between">
            <span class="text-gray-600">提供商</span>
            <span class="text-gray-900">{{ selectedVectorDb.provider_display_name }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">类型</span>
            <span class="text-gray-900">{{ selectedVectorDb.is_local ? '本地' : '云端' }}</span>
          </div>
        </div>
      </div>

      <!-- Collection 选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">Collection</h3>
        <select
          v-model="selectedCollection"
          class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
          @change="handleCollectionChange"
          :disabled="!selectedVectorDb || loadingCollections"
        >
          <option :value="null">{{ selectedVectorDb ? '请选择 Collection' : '请先选择数据库' }}</option>
          <option
            v-for="collection in collections"
            :key="collection.name"
            :value="collection"
          >
            {{ collection.name }} (维度: {{ collection.dimension }})
          </option>
        </select>

        <!-- 已选 Collection 信息 -->
        <div v-if="selectedCollection" class="bg-gray-50 rounded-md border border-gray-200 p-2 space-y-1.5 text-xs">
          <div class="flex justify-between">
            <span class="text-gray-600">向量维度</span>
            <span class="text-gray-900">{{ selectedCollection.dimension }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">度量方式</span>
            <span class="text-gray-900 uppercase">{{ selectedCollection.metric_type || '-' }}</span>
          </div>
          <!-- 存储的嵌入模型信息（来自 metadata 文件） -->
          <div v-if="selectedCollection.embedding_models_used" class="border-t border-gray-200 pt-1.5 mt-1.5">
            <div class="flex justify-between items-center">
              <span class="text-gray-600">向量生成模型</span>
              <span class="text-blue-600 font-medium">{{ getStoredModelName() }}</span>
            </div>
            <p class="text-gray-500 mt-1">⚠️ 检索时建议使用相同的嵌入模型</p>
          </div>
          <!-- 创建时指定的推荐模型（如果没有存储信息则显示） -->
          <div v-else-if="selectedCollection.embedding_model" class="border-t border-gray-200 pt-1.5 mt-1.5">
            <div class="flex justify-between">
              <span class="text-gray-600">推荐嵌入模型</span>
              <span class="text-orange-600 font-medium">{{ getRecommendedModelName() }}</span>
            </div>
            <p class="text-gray-500 mt-1">⚠️ 尚未存储向量，此为创建时的推荐值</p>
          </div>
        </div>
      </div>

      <!-- 查询方式选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">
          <span class="text-red-500">*</span> 查询方式
        </h3>
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="mode in queryModes"
            :key="mode.value"
            @click="setQueryMode(mode.value)"
            :class="[
              'px-2 py-2 text-xs font-medium rounded-md border transition-colors',
              queryMode === mode.value
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
            ]"
            :disabled="!selectedCollection"
          >
            {{ mode.label }}
          </button>
        </div>

        <!-- 向量数据输入 -->
        <textarea
          v-if="queryMode === 'vector'"
          v-model="queryVectorInput"
          rows="4"
          placeholder='例如: [0.1, 0.2, 0.3, ...]'
          class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400 font-mono text-xs"
          :disabled="!selectedCollection"
        ></textarea>

        <!-- 文本查询输入 -->
        <div v-else-if="queryMode === 'text'" class="space-y-3">
          <textarea
            v-model="queryTextInput"
            rows="4"
            placeholder="请输入查询文本，例如：如何提高机器学习模型准确率？"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            :disabled="!selectedCollection"
          ></textarea>

          <!-- 嵌入模型选择 -->
          <div>
            <label class="block text-xs font-medium text-gray-700 mb-1.5">
              <span class="text-red-500">*</span> 嵌入模型
            </label>
            <select
              v-model="selectedEmbeddingModel"
              class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="!selectedCollection || loadingEmbeddingModels"
              @change="handleEmbeddingModelChange"
            >
              <option :value="null">{{ selectedCollection ? '请选择嵌入模型' : '请先选择 Collection' }}</option>
              <option
                v-for="model in filteredEmbeddingModels"
                :key="model.id"
                :value="model"
              >
                {{ model.provider_display_name }} - {{ model.model_display_name }}
              </option>
            </select>
            <p v-if="selectedEmbeddingModel" class="text-xs text-gray-500 mt-1">
              维度: {{ selectedEmbeddingModel.dimensions.join(', ') }}
              <!-- 匹配标签 -->
              <span v-if="isMatchingStoredModel(selectedEmbeddingModel)" class="ml-2 px-1.5 py-0.5 bg-green-100 text-green-700 rounded text-xs font-medium">
                与存储向量匹配
              </span>
              <span v-else-if="hasStoredModelInfo()" class="ml-2 px-1.5 py-0.5 bg-orange-100 text-orange-700 rounded text-xs font-medium">
                与存储向量不匹配
              </span>
            </p>
            <!-- 维度不匹配提示 -->
            <p v-if="selectedCollection && filteredEmbeddingModels.length === 0" class="text-xs text-red-600 mt-1">
              没有维度 {{ selectedCollection.dimension }}D 的嵌入模型可用
            </p>
            <!-- 嵌入模型提示 -->
            <div v-if="selectedCollection && hasStoredModelInfo()" class="mt-2 p-2 bg-blue-50 border border-blue-200 rounded text-xs">
              <p class="text-blue-800">
                <span class="font-semibold">💡 提示：</span>
                此 Collection 中的向量使用 <span class="font-semibold">{{ getStoredModelName() }}</span> 生成
              </p>
              <p v-if="selectedEmbeddingModel && !isMatchingStoredModel(selectedEmbeddingModel)" class="text-orange-700 mt-1">
                ⚠️ 当前选择的模型与存储向量不一致，检索结果可能不准确
              </p>
            </div>
            <p v-else-if="selectedCollection && !hasStoredModelInfo() && selectedCollection.embedding_model" class="text-xs text-orange-600 mt-1 flex items-center gap-1">
              <svg class="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
                <path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd" />
              </svg>
              请确保选择的嵌入模型与存储文档时使用的模型一致
            </p>
          </div>
        </div>

        <!-- 实体ID输入 -->
        <input
          v-else
          v-model="entityIdInput"
          type="text"
          placeholder="例如: 12345 或 entity_001"
          class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400 font-mono text-xs"
          :disabled="!selectedCollection"
        >

        <!-- 验证提示 -->
        <p v-if="queryMode === 'vector' && vectorDimensionMismatch" class="text-xs text-red-600">
          向量维度 ({{ parsedQueryVector?.length }}) 与 Collection 维度 ({{ selectedCollection?.dimension }}) 不匹配
        </p>
        <p v-else-if="queryMode === 'vector' && parsedQueryVector && selectedCollection" class="text-xs text-green-600">
          向量维度匹配: {{ parsedQueryVector.length }}D
        </p>
        <p v-else-if="queryMode === 'text' && selectedEmbeddingModel && selectedCollection" class="text-xs text-green-600">
          <span v-if="selectedEmbeddingModel.dimensions.includes(selectedCollection.dimension)">
            维度匹配: {{ selectedCollection.dimension }}D ({{ selectedEmbeddingModel.provider_display_name }} - {{ selectedEmbeddingModel.model_display_name }})
          </span>
        </p>
        <p v-else-if="queryMode === 'text' && queryTextInput && !selectedEmbeddingModel" class="text-xs text-gray-600">
          文本长度: {{ queryTextInput.length }} 字符
        </p>
        <p v-else-if="queryMode === 'id' && entityIdInput" class="text-xs text-green-600">
          实体 ID: {{ entityIdInput }}
        </p>
      </div>

      <!-- 检索参数配置 -->
      <div v-if="selectedVectorDb && selectedCollection" class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">检索参数</h3>

        <!-- 参数配置按钮 -->
        <button
          class="w-full px-3 py-2 text-sm border border-dashed border-gray-300 rounded-md text-gray-700 hover:bg-gray-50 transition-colors flex items-center justify-center gap-2"
          @click="showParamsDialog = true"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
          </svg>
          配置检索参数
        </button>

        <!-- 已配置参数提示 -->
        <p v-if="modifiedParamsCount > 0" class="text-xs text-blue-600 text-center">
          已配置 {{ modifiedParamsCount }} 个自定义参数
        </p>
      </div>

      <!-- 操作按钮 -->
      <button
        class="w-full py-2.5 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        :disabled="!canSearch || loading || (queryMode === 'vector' && vectorDimensionMismatch)"
        @click="handleSearch"
      >
        {{ loading ? '检索中...' : '开始检索' }}
      </button>
      <p v-if="queryMode === 'vector' && !parsedQueryVector && queryVectorInput" class="text-xs text-red-600 text-center">
        向量格式错误，请输入有效的 JSON 数组
      </p>

      <!-- 参数配置弹窗 -->
      <Dialog
        v-model:visible="showParamsDialog"
        :title="`${selectedVectorDb?.vector_db_name || ''} 检索参数配置`"
        width="max-w-3xl"
        :close-on-click-outside="false"
      >
        <div v-if="selectedVectorDb">
          <div class="mb-4 bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm text-blue-800">
            <p class="font-semibold">数据库类型：{{ selectedVectorDb.vector_db_name }}</p>
            <p class="mt-1">配置相似度检索的各项参数，如返回数量、过滤条件、度量类型等。</p>
          </div>

          <ParameterForm
            :parameters="currentParameterDefinitions"
            :model-value="searchParamsDict"
            @update:model-value="handleSearchParamsUpdate"
          />
        </div>

        <template #footer>
          <button
            class="text-sm text-gray-600 hover:text-gray-800 hover:underline mr-auto"
            @click="resetSearchParams"
          >
            重置为默认值
          </button>
          <button
            class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500"
            @click="showParamsDialog = false"
          >
            取消
          </button>
          <button
            class="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500"
            @click="showParamsDialog = false"
          >
            确定
          </button>
        </template>
      </Dialog>
    </div>

    <!-- 右侧结果展示区 -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!searchResults" class="text-center text-gray-500 py-12">
        <svg class="mx-auto h-24 w-24 text-gray-300 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
        </svg>
        <p class="text-lg font-medium">
          请选择部署类型、向量数据库、Collection 并输入{{
            queryMode === 'text' ? '查询文本' :
            queryMode === 'vector' ? '查询向量' : '实体 ID' }}
        </p>
        <p class="text-sm mt-2">完成选择后点击"开始检索"按钮</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between border-b border-gray-200 pb-4">
          <div>
            <h3 class="text-xl font-bold text-gray-900">{{ selectedVectorDb?.vector_db_name }} 检索结果</h3>
            <p class="text-sm text-gray-500 mt-1">
              在 Collection <span class="font-mono font-semibold">{{ selectedCollection?.name }}</span> 中找到 {{ searchResults.total }} 条相似结果
            </p>
            <!-- 文本查询时显示使用的嵌入模型和维度 -->
            <p v-if="queryMode === 'text' && selectedEmbeddingModel" class="text-xs text-gray-400 mt-1">
              查询方式: 文本查询 | 嵌入模型: {{ selectedEmbeddingModel.provider_display_name }} - {{ selectedEmbeddingModel.model_display_name }}
              <span class="text-blue-500 ml-2">| 向量维度: {{ selectedCollection?.dimension }}D</span>
              <span v-if="selectedCollection?.embedding_model && !isRecommendedModel(selectedEmbeddingModel)" class="text-orange-500 ml-2">
                (与推荐模型不一致)
              </span>
            </p>
          </div>
          <div class="flex items-center gap-4">
            <div v-if="selectedVectorDb?.vector_db_name === 'Milvus'" class="text-right">
              <p class="text-sm text-gray-600">度量方式</p>
              <p class="text-lg font-semibold text-indigo-600 uppercase">{{ getMilvusParam('metric_type') }}</p>
            </div>
            <div class="text-right">
              <p class="text-sm text-gray-600">{{ selectedVectorDb?.vector_db_name === 'DashVector' ? 'Top-K' : 'Limit' }}</p>
              <p class="text-lg font-semibold text-green-600">{{ getLimitValue() }}</p>
            </div>
          </div>
        </div>

        <!-- 检索结果列表 -->
        <div v-if="searchResults.results.length > 0" class="space-y-4">
          <div
            v-for="result in searchResults.results"
            :key="result.id"
            class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-5 hover:shadow-md transition-shadow"
          >
            <div class="flex items-start gap-4">
              <!-- 排名徽章 -->
              <div
                :class="[
                  'flex-shrink-0 w-10 h-10 rounded-full flex items-center justify-center text-lg font-bold',
                  result.rank === 1 ? 'bg-yellow-100 text-yellow-700 border-2 border-yellow-300' :
                  result.rank === 2 ? 'bg-gray-100 text-gray-600 border-2 border-gray-300' :
                  result.rank === 3 ? 'bg-orange-100 text-orange-600 border-2 border-orange-300' :
                  'bg-indigo-50 text-indigo-600 border-2 border-indigo-200'
                ]"
              >
                {{ result.rank }}
              </div>

              <!-- 结果内容 -->
              <div class="flex-1 min-w-0">
                <div class="flex items-center justify-between mb-2">
                  <div class="flex items-center gap-3">
                    <h4 class="text-sm font-mono text-gray-500 truncate">#{{ result.id }}</h4>
                    <div class="flex items-center gap-2">
                      <span
                        :class="[
                          'px-2 py-0.5 rounded-full text-xs font-semibold border',
                          getScoreColor(result.score)
                        ]"
                      >
                        {{ formatScore(result.score) }}
                      </span>
                    </div>
                  </div>
                  <!-- 复制按钮 -->
                  <button
                    @click="copyResultData(result)"
                    class="flex-shrink-0 p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                    title="复制所有数据"
                  >
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2h2" />
                    </svg>
                  </button>
                </div>

                <p class="text-sm text-gray-800 line-clamp-3 leading-relaxed">
                  {{ result.content }}
                </p>

                <!-- 元数据展示 -->
                <div v-if="Object.keys(result.custom_fields).length > 0" class="mt-3 flex flex-wrap gap-2">
                  <span
                    v-for="(value, key) in result.custom_fields"
                    :key="key"
                    class="inline-flex items-center px-2 py-1 rounded-md text-xs bg-gray-100 text-gray-700"
                  >
                    <span class="font-medium">{{ key }}:</span>
                    <span class="ml-1 truncate max-w-[150px]">{{ formatFieldValue(value) }}</span>
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 空结果提示 -->
        <div v-else class="text-center py-12 bg-gray-50 rounded-xl border-2 border-dashed border-gray-300">
          <svg class="mx-auto h-16 w-16 text-gray-400 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p class="text-lg font-medium text-gray-700">未找到相似结果</p>
          <p class="text-sm text-gray-500 mt-1">请尝试调整检索参数或查询向量</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'
import { similaritySearch, type VectorSearchResponse } from '@/services/vectorRetrievalApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/embeddingModelApi'
import { useToast } from '@/composables/useToast'
import ParameterForm from '@/components/ui/ParameterForm.vue'
import Dialog from '@/components/ui/Dialog.vue'
import type { ParameterDefinition } from '@/types/parameter'
import { extractDefaultValues } from '@/utils/parameterConverter'

const toast = useToast()

// 部署类型选项
const deploymentTypes = [
  { value: 'local' as const, label: '本地数据库' },
  { value: 'cloud' as const, label: '云端数据库' }
]

// 类型别名
type Collection = CollectionInfo

// 向量数据库相关
const deploymentType = ref<'local' | 'cloud' | null>(null)
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// Collection 相关
const collections = ref<Collection[]>([])
const selectedCollection = ref<Collection | null>(null)
const loadingCollections = ref(false)

// 查询方式相关
const queryModes = [
  { value: 'text' as const, label: '文本查询' },
  { value: 'vector' as const, label: '向量数据' },
  { value: 'id' as const, label: '实体 ID' }
]
const queryMode = ref<'text' | 'vector' | 'id'>('text')

// 查询向量输入
const queryTextInput = ref('')
const queryVectorInput = ref('')
const entityIdInput = ref('')

// 嵌入模型相关（用于文本查询）
const embeddingModels = ref<EmbeddingModel[]>([])
const selectedEmbeddingModel = ref<EmbeddingModel | null>(null)
const loadingEmbeddingModels = ref(false)

// 过滤后的嵌入模型列表（与 Collection 维度匹配）
const filteredEmbeddingModels = computed(() => {
  if (!selectedCollection.value) return []

  const collectionDimension = selectedCollection.value.dimension
  return embeddingModels.value.filter(model =>
    model.dimensions.includes(collectionDimension)
  )
})

// 嵌入模型维度是否匹配
const embeddingDimensionMismatch = computed(() => {
  if (queryMode.value !== 'text') return false
  if (!selectedCollection.value || !selectedEmbeddingModel.value) return false

  const collectionDimension = selectedCollection.value.dimension
  return !selectedEmbeddingModel.value.dimensions.includes(collectionDimension)
})

// 检索结果
const searchResults = ref<VectorSearchResponse | null>(null)
const loading = ref(false)

// 参数配置相关
const searchParamsDict = ref<Record<string, unknown>>({})
const showParamsDialog = ref<boolean>(false)

// ========== MILVUS 参数定义 ==========
const milvusParameterDefinitions: ParameterDefinition[] = [
  {
    name: 'limit',
    type: 'number',
    label: '返回数量 (Top-K)',
    widget: 'input',
    default: 10,
    min: 1,
    max: 16384,
    description: '返回的实体数量，与 offset 之和应小于 16384'
  },
  {
    name: 'filter',
    type: 'string',
    label: '过滤表达式',
    widget: 'input',
    default: '',
    description: '标量过滤条件，留空表示不应用过滤',
    placeholder: '例如: color like "red%" and year > 2020'
  },
  {
    name: 'output_fields',
    type: 'array',
    label: '返回字段',
    widget: 'textarea',
    default: [],
    description: '返回的字段列表，用逗号分隔。留空返回所有字段',
    placeholder: '例如: id, content, vector, metadata'
  },
  {
    name: 'search_params',
    type: 'object',
    label: '搜索参数',
    widget: 'group',
    children: [
      {
        name: 'metric_type',
        type: 'string',
        label: '度量类型',
        widget: 'select',
        default: 'COSINE',
        options: [
          { label: 'L2 (欧氏距离)', value: 'L2' },
          { label: 'IP (内积)', value: 'IP' },
          { label: 'COSINE (余弦相似度)', value: 'COSINE' }
        ],
        description: '向量相似度度量类型'
      },
      {
        name: 'params',
        type: 'object',
        label: '索引参数',
        widget: 'group',
        children: [
          {
            name: 'nprobe',
            type: 'number',
            label: 'Nprobe (IVF 索引参数)',
            widget: 'input',
            default: undefined,
            description: 'IVF 索引的搜索参数',
            placeholder: '例如: 10'
          },
          {
            name: 'ef',
            type: 'number',
            label: 'EF (HNSW 索引参数)',
            widget: 'input',
            default: undefined,
            description: 'HNSW 索引的搜索参数',
            placeholder: '例如: 100'
          },
          {
            name: 'radius',
            type: 'number',
            label: '搜索半径',
            widget: 'input',
            default: undefined,
            step: 0.01,
            description: '范围搜索半径',
            placeholder: '例如: 0.5'
          },
          {
            name: 'range_filter',
            type: 'number',
            label: '范围过滤',
            widget: 'input',
            default: undefined,
            step: 0.01,
            description: '范围过滤下界',
            placeholder: '例如: 0.8'
          }
        ]
      }
    ]
  },
  {
    name: 'partition_names',
    type: 'array',
    label: '分区列表',
    widget: 'textarea',
    default: [],
    description: '指定要搜索的分区列表，用逗号分隔。留空在所有分区搜索',
    placeholder: '例如: partition1, partition2'
  },
  {
    name: 'consistency_level',
    type: 'string',
    label: '一致性级别',
    widget: 'select',
    default: '',
    options: [
      { label: '不指定（使用 Collection 默认值）', value: '' },
      { label: 'Strong（强一致性）', value: 'Strong' },
      { label: 'Bounded（有界一致性，推荐）', value: 'Bounded' },
      { label: 'Session（会话一致性）', value: 'Session' },
      { label: 'Eventually（最终一致性）', value: 'Eventually' }
    ],
    description: '数据一致性级别，影响查询结果的实时性和性能'
  },
  {
    name: 'timeout',
    type: 'number',
    label: '超时时间（秒）',
    widget: 'input',
    default: undefined,
    min: 0,
    step: 0.1,
    description: '搜索超时时间（秒），留空使用客户端默认值',
    placeholder: '例如: 10.0'
  },
  {
    name: 'offset',
    type: 'number',
    label: '偏移量',
    widget: 'input',
    default: 0,
    min: 0,
    description: '跳过的记录数，用于分页。与 limit 之和应小于 16384',
    placeholder: '例如: 0'
  }
]

// ========== DASHVECTOR 参数定义 ==========
const dashvectorParameterDefinitions: ParameterDefinition[] = [
  {
    name: 'topk',
    type: 'number',
    label: '返回数量 (Top-K)',
    widget: 'input',
    default: 10,
    min: 1,
    max: 100,
    description: '返回的相似结果数量 (1-100)'
  },
  {
    name: 'filter',
    type: 'string',
    label: '过滤条件',
    widget: 'input',
    default: '',
    description: 'SQL WHERE 子句风格的过滤条件',
    placeholder: '例如: age > 18 and city == "Beijing"'
  },
  {
    name: 'partition',
    type: 'string',
    label: '分区名称',
    widget: 'input',
    default: '',
    description: '指定要搜索的分区',
    placeholder: '例如: partition1'
  },
  {
    name: 'include_vector',
    type: 'boolean',
    label: '返回向量数据',
    widget: 'checkbox',
    default: false,
    description: '是否在结果中包含向量数据'
  },
  {
    name: 'sparse_vector',
    type: 'object',
    label: '稀疏向量（企业版）',
    widget: 'textarea',
    default: {},
    description: '稀疏向量，JSON 格式',
    placeholder: '例如: {"1": 0.3, "20": 0.7}'
  },
  {
    name: 'rerank',
    type: 'object',
    label: '重排序参数（企业版）',
    widget: 'textarea',
    default: {},
    description: '重排序参数，JSON 格式',
    placeholder: '例如: {"type": "rrf", "rank_constant": 100}'
  }
]

// 当前参数定义（根据数据库类型动态选择）
const currentParameterDefinitions = computed<ParameterDefinition[]>(() => {
  if (!selectedVectorDb.value) return []

  if (selectedVectorDb.value.vector_db_name === 'Milvus') {
    // 动态修改参数定义
    const collectionMetricType = selectedCollection.value?.metric_type

    return milvusParameterDefinitions.map(param => {
      // 如果是搜索参数下的 metric_type，并且已选择了 Collection
      if (param.name === 'search_params' && param.children && collectionMetricType) {
        const modifiedParam = { ...param }

        if (param.children) {
          modifiedParam.children = param.children.map(child => {
            if (child.name === 'metric_type') {
              return {
                ...child,
                default: collectionMetricType,
                disabled: true,
                disabledReason: `度量类型由 Collection "${selectedCollection.value.name}" 决定，无法修改`
              }
            }
            return child
          })
        }

        return modifiedParam
      }

      return param
    })
  } else if (selectedVectorDb.value.vector_db_name === 'DashVector') {
    return dashvectorParameterDefinitions
  }
  return []
})

// 计算已修改的参数数量
const modifiedParamsCount = computed(() => {
  const definitions = currentParameterDefinitions.value
  if (definitions.length === 0) return 0

  const defaultValues = extractDefaultValues(definitions)
  let count = 0

  for (const key in searchParamsDict.value) {
    if (JSON.stringify(searchParamsDict.value[key]) !== JSON.stringify(defaultValues[key])) {
      count++
    }
  }
  return count
})

// 获取 Milvus 参数值
const getMilvusParam = (key: string): string => {
  const searchParams = searchParamsDict.value.search_params as Record<string, unknown> | undefined
  if (searchParams && key in searchParams) {
    return String(searchParams[key])
  }
  // 返回默认值
  const def = milvusParameterDefinitions.find(d => d.name === 'search_params')
  if (def?.children) {
    const metricDef = def.children.find(c => c.name === key)
    if (metricDef?.default !== undefined) {
      return String(metricDef.default)
    }
  }
  return '-'
}

// 获取 limit/topk 值
const getLimitValue = (): number => {
  if (selectedVectorDb.value?.vector_db_name === 'Milvus') {
    return (searchParamsDict.value.limit as number) || 10
  } else if (selectedVectorDb.value?.vector_db_name === 'DashVector') {
    return (searchParamsDict.value.topk as number) || 10
  }
  return 10
}

// 设置部署类型
const setDeploymentType = (type: 'local' | 'cloud') => {
  if (deploymentType.value === type) {
    deploymentType.value = null
  } else {
    deploymentType.value = type
  }
  handleDeploymentTypeChange()
}

// 设置查询模式
const setQueryMode = (mode: 'text' | 'vector' | 'id') => {
  queryMode.value = mode
  // 清空其他输入
  if (mode === 'text') {
    queryVectorInput.value = ''
    entityIdInput.value = ''
  } else if (mode === 'vector') {
    queryTextInput.value = ''
    entityIdInput.value = ''
  } else {
    queryTextInput.value = ''
    queryVectorInput.value = ''
  }
  searchResults.value = null
}

// 根据部署类型过滤数据库
const filteredVectorDbs = computed(() => {
  if (!deploymentType.value) return []
  return vectorDbs.value.filter(db => {
    if (deploymentType.value === 'local') {
      return db.is_local === true
    } else {
      return db.is_local === false
    }
  })
})

// 解析查询向量
const parsedQueryVector = computed(() => {
  if (!queryVectorInput.value.trim()) return null
  try {
    const parsed = JSON.parse(queryVectorInput.value.trim())
    if (Array.isArray(parsed) && parsed.every((v: unknown) => typeof v === 'number')) {
      return parsed
    }
    return null
  } catch {
    return null
  }
})

// 向量维度是否匹配
const vectorDimensionMismatch = computed(() => {
  if (!selectedCollection.value || !parsedQueryVector.value) return false
  return selectedCollection.value.dimension !== parsedQueryVector.value.length
})

// 是否可以开始检索
const canSearch = computed(() => {
  if (!selectedVectorDb.value || !selectedCollection.value) return false

  if (queryMode.value === 'text') {
    // 文本查询：需要有文本、嵌入模型，且维度匹配
    return (
      queryTextInput.value.trim() !== '' &&
      selectedEmbeddingModel.value !== null &&
      !embeddingDimensionMismatch.value &&
      filteredEmbeddingModels.value.length > 0
    )
  } else if (queryMode.value === 'vector') {
    return parsedQueryVector.value !== null
  } else {
    return entityIdInput.value.trim() !== ''
  }
})

// 获取分数颜色
const getScoreColor = (score: number): string => {
  // DashVector 根据度量类型显示
  if (selectedVectorDb.value?.vector_db_name === 'DashVector') {
    const metricType = selectedCollection.value?.metric_type?.toLowerCase()

    if (metricType === 'cosine') {
      // Cosine 距离：值越小越相似，范围 [0, 2]
      if (score <= 0.1) return 'bg-green-100 text-green-800 border border-green-200'
      if (score <= 0.3) return 'bg-blue-100 text-blue-800 border border-blue-200'
      return 'bg-gray-100 text-gray-800 border border-gray-200'
    } else if (metricType === 'euclidean') {
      // Euclidean 距离：值越小越相似
      if (score <= 1.0) return 'bg-green-100 text-green-800 border border-green-200'
      if (score <= 3.0) return 'bg-blue-100 text-blue-800 border border-blue-200'
      return 'bg-gray-100 text-gray-800 border border-gray-200'
    } else if (metricType === 'dotproduct') {
      // Dot Product：值越大越相似
      if (score >= 0.7) return 'bg-green-100 text-green-800 border border-green-200'
      if (score >= 0.5) return 'bg-blue-100 text-blue-800 border border-blue-200'
      return 'bg-gray-100 text-gray-800 border border-gray-200'
    }
    // 默认情况（未知度量类型）
    return 'bg-gray-100 text-gray-800 border border-gray-200'
  }

  // Milvus 根据度量类型显示
  const metricType = getMilvusParam('metric_type')
  if (metricType === 'COSINE') {
    if (score >= 0.9) return 'bg-green-100 text-green-800 border border-green-200'
    if (score >= 0.7) return 'bg-blue-100 text-blue-800 border border-blue-200'
    return 'bg-gray-100 text-gray-800 border border-gray-200'
  } else {
    // L2 和 IP，分数越低越好
    if (score <= 0.1) return 'bg-green-100 text-green-800 border border-green-200'
    if (score <= 0.3) return 'bg-blue-100 text-blue-800 border border-blue-200'
    return 'bg-gray-100 text-gray-800 border border-gray-200'
  }
}

// 格式化分数
const formatScore = (score: number) => {
  // DashVector 根据度量类型显示
  if (selectedVectorDb.value?.vector_db_name === 'DashVector') {
    const metricType = selectedCollection.value?.metric_type?.toLowerCase()

    if (metricType === 'cosine') {
      // Cosine 距离：值越小越相似，范围 [0, 2]
      // 可以转换为相似度：similarity = 1 - distance
      const similarity = Math.max(0, 1 - score)
      return `距离: ${score.toFixed(4)} (相似度: ${(similarity * 100).toFixed(1)}%)`
    } else if (metricType === 'euclidean') {
      // Euclidean 距离：值越小越相似
      return `距离: ${score.toFixed(4)}`
    } else if (metricType === 'dotproduct') {
      // Dot Product：值越大越相似
      return `点积: ${score.toFixed(4)}`
    }
    // 默认情况
    return `距离: ${score.toFixed(4)}`
  }

  // Milvus 根据度量类型
  const metricType = getMilvusParam('metric_type')
  if (metricType === 'COSINE') {
    return `相似度: ${(score * 100).toFixed(1)}%`
  } else {
    return `距离: ${score.toFixed(4)}`
  }
}

// 格式化字段值
const formatFieldValue = (value: unknown) => {
  if (Array.isArray(value)) {
    return `[${value.slice(0, 3).join(', ')}${value.length > 3 ? '...' : ''}]`
  }
  if (typeof value === 'object' && value !== null) {
    return JSON.stringify(value).slice(0, 50)
  }
  return String(value)
}

// 加载向量数据库列表
const loadVectorDatabases = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      vectorDbs.value = res.data.items.filter(db => db.enable)
    } else {
      toast.error(res.message || '加载向量数据库失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '加载向量数据库失败')
  } finally {
    loadingVectorDbs.value = false
  }
}

// 加载嵌入模型列表
const loadEmbeddingModels = async () => {
  loadingEmbeddingModels.value = true
  try {
    const res = await getEmbeddingModels(1, 100)
    if (res.success && res.data) {
      embeddingModels.value = res.data.items.filter(model => model.is_enabled)
    } else {
      toast.error(res.message || '加载嵌入模型失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '加载嵌入模型失败')
  } finally {
    loadingEmbeddingModels.value = false
  }
}

// 处理嵌入模型变更
const handleEmbeddingModelChange = () => {
  searchResults.value = null
}

// 加载集合列表
const loadCollections = async () => {
  if (!selectedVectorDb.value) return

  loadingCollections.value = true
  collections.value = []
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      1,
      100
    )
    if (res.success && res.data) {
      collections.value = res.data.items
    } else {
      toast.error(res.message || '加载集合列表失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '加载集合列表失败')
  } finally {
    loadingCollections.value = false
  }
}

// 处理部署类型变更
const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  collections.value = []
  searchResults.value = null
  queryTextInput.value = ''
  queryVectorInput.value = ''
  entityIdInput.value = ''
  queryMode.value = 'text'
  resetSearchParams()
}

// 处理向量数据库变更
const handleVectorDbChange = () => {
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  collections.value = []
  searchResults.value = null
  queryTextInput.value = ''
  queryVectorInput.value = ''
  entityIdInput.value = ''
  queryMode.value = 'text'
  resetSearchParams()
  loadCollections()
}

// 处理 Collection 变更
const handleCollectionChange = () => {
  searchResults.value = null
  // 如果当前选择的嵌入模型维度与新 Collection 不匹配，则清空选择
  if (selectedEmbeddingModel.value && selectedCollection.value) {
    const collectionDimension = selectedCollection.value.dimension
    if (!selectedEmbeddingModel.value.dimensions.includes(collectionDimension)) {
      selectedEmbeddingModel.value = null
    }
  }
}

// 处理检索参数更新
const handleSearchParamsUpdate = (value: Record<string, unknown>) => {
  searchParamsDict.value = value
}

// 重置检索参数
const resetSearchParams = () => {
  if (selectedVectorDb.value) {
    searchParamsDict.value = extractDefaultValues(currentParameterDefinitions.value)
  }
}

// 构建请求参数
const buildRequestParams = () => {
  if (!selectedVectorDb.value) return null

  const params = searchParamsDict.value

  if (selectedVectorDb.value.vector_db_name === 'Milvus') {
    // Milvus 参数转换
    const milvusParams: Record<string, unknown> = {}

    // 基础参数 - 映射到后端 API 期望的字段名
    // limit -> top_k
    if (params.limit) milvusParams.top_k = params.limit
    // filter -> filter_expression
    if (params.filter) milvusParams.filter_expression = params.filter

    // search_params
    if (params.search_params) {
      const sp = params.search_params as Record<string, unknown>
      milvusParams.search_params = {
        // 优先使用 Collection 的 metric_type，否则使用配置的值，最后使用默认值
        metric_type: selectedCollection.value?.metric_type || sp.metric_type || 'COSINE',
        params: {}
      }

      // 处理嵌套的 params
      if (sp.params && typeof sp.params === 'object') {
        const innerParams: Record<string, unknown> = {}
        for (const [key, value] of Object.entries(sp.params)) {
          if (value !== undefined && value !== null && value !== '') {
            innerParams[key] = value
          }
        }
        if (Object.keys(innerParams).length > 0) {
          milvusParams.search_params.params = innerParams
        } else {
          delete (milvusParams.search_params as Record<string, unknown>).params
        }
      }
    }

    // Milvus 高级参数
    // output_fields - 从字符串转为数组
    if (params.output_fields) {
      if (typeof params.output_fields === 'string') {
        const fields = (params.output_fields as string).split(',').map(f => f.trim()).filter(f => f)
        if (fields.length > 0) milvusParams.output_fields = fields
      } else if (Array.isArray(params.output_fields) && params.output_fields.length > 0) {
        milvusParams.output_fields = params.output_fields
      }
    }

    // partition_names - 从字符串转为数组
    if (params.partition_names) {
      if (typeof params.partition_names === 'string') {
        const names = (params.partition_names as string).split(',').map(f => f.trim()).filter(f => f)
        if (names.length > 0) milvusParams.partition_names = names
      } else if (Array.isArray(params.partition_names) && params.partition_names.length > 0) {
        milvusParams.partition_names = params.partition_names
      }
    }

    // consistency_level - 一致性级别
    if (params.consistency_level) milvusParams.consistency_level = params.consistency_level

    // timeout - 超时时间（秒）
    if (params.timeout !== undefined && params.timeout !== null && params.timeout !== '') {
      milvusParams.timeout = Number(params.timeout)
    }

    // offset - 分页偏移量
    if (params.offset !== undefined && params.offset !== null && params.offset !== '') {
      milvusParams.offset = Number(params.offset)
    }

    return milvusParams

  } else if (selectedVectorDb.value.vector_db_name === 'DashVector') {
    // DashVector 参数转换
    // 注意：后端 API 使用 top_k（有下划线），需要映射
    const dashvectorParams: Record<string, unknown> = {
      top_k: params.topk || 10,  // 映射到后端的 top_k 参数
      include_vector: params.include_vector || false
    }

    if (params.filter) dashvectorParams.filter_expression = params.filter  // 映射到 filter_expression
    if (params.partition) dashvectorParams.partition = params.partition

    // sparse_vector - 从 JSON 字符串解析
    if (params.sparse_vector) {
      if (typeof params.sparse_vector === 'string') {
        try {
          dashvectorParams.sparse_vector = JSON.parse(params.sparse_vector as string)
        } catch {
          // 忽略解析错误
        }
      } else if (typeof params.sparse_vector === 'object') {
        dashvectorParams.sparse_vector = params.sparse_vector
      }
    }

    // rerank - 从 JSON 字符串解析
    if (params.rerank) {
      if (typeof params.rerank === 'string') {
        try {
          dashvectorParams.rerank = JSON.parse(params.rerank as string)
        } catch {
          // 忽略解析错误
        }
      } else if (typeof params.rerank === 'object') {
        dashvectorParams.rerank = params.rerank
      }
    }

    return dashvectorParams
  }

  return null
}

// 执行检索
const handleSearch = async () => {
  if (!canSearch.value || !selectedVectorDb.value || !selectedCollection.value) {
    toast.error('请完成所有必填项')
    return
  }

  // 文本模式验证
  if (queryMode.value === 'text' && !queryTextInput.value.trim()) {
    toast.error('请输入查询文本')
    return
  }

  // 文本模式嵌入模型验证
  if (queryMode.value === 'text' && !selectedEmbeddingModel.value) {
    toast.error('请选择嵌入模型')
    return
  }

  // 向量模式验证
  if (queryMode.value === 'vector' && !parsedQueryVector.value) {
    toast.error('请输入有效的查询向量')
    return
  }

  // ID 模式验证
  if (queryMode.value === 'id' && !entityIdInput.value.trim()) {
    toast.error('请输入实体 ID')
    return
  }

  loading.value = true
  try {
    const requestParams = buildRequestParams()
    if (!requestParams) {
      toast.error('无效的数据库类型')
      return
    }

    // 根据查询模式添加查询参数
    if (queryMode.value === 'text') {
      // 文本查询模式
      (requestParams as Record<string, unknown>).query_text = queryTextInput.value.trim()
      ;(requestParams as Record<string, unknown>).embedding_provider = selectedEmbeddingModel.value!.provider
      ;(requestParams as Record<string, unknown>).embedding_model = selectedEmbeddingModel.value!.model_name
      // 传递与 Collection 匹配的维度，确保生成正确维度的向量
      ;(requestParams as Record<string, unknown>).dimension = selectedCollection.value.dimension
    } else if (queryMode.value === 'vector') {
      // 向量查询模式
      ;(requestParams as Record<string, unknown>).query_vector = parsedQueryVector.value!
    } else {
      // ID 查询模式
      ;(requestParams as Record<string, unknown>).entity_id = entityIdInput.value.trim()
    }

    const response = await similaritySearch(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      selectedCollection.value.name,
      requestParams
    )

    if (response.success && response.data) {
      searchResults.value = response.data
      toast.success(`检索成功！找到 ${response.data.total} 条相似结果`)
    } else {
      toast.error(response.message || '检索失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '相似度检索失败')
  } finally {
    loading.value = false
  }
}

// 监听 Collection 变化，自动更新 metric_type
watch(selectedCollection, (newCollection) => {
  if (newCollection?.metric_type && selectedVectorDb.value?.vector_db_name === 'Milvus') {
    // 更新 search_params 中的 metric_type
    if (searchParamsDict.value.search_params) {
      const sp = searchParamsDict.value.search_params as Record<string, unknown>
      sp.metric_type = newCollection.metric_type
    } else {
      searchParamsDict.value.search_params = {
        metric_type: newCollection.metric_type,
        params: {}
      }
    }
  }
})

// 复制检索结果的所有数据
const copyResultData = async (result: any) => {
  try {
    // 构建要复制的数据对象
    const dataToCopy = {
      id: result.id,
      rank: result.rank,
      score: result.score,
      content: result.content,
      vector: result.vector,
      metadata: result.metadata,
      custom_fields: result.custom_fields
    }

    // 格式化为 JSON 字符串
    const jsonString = JSON.stringify(dataToCopy, null, 2)

    // 复制到剪贴板
    await navigator.clipboard.writeText(jsonString)

    toast.success('数据已复制到剪贴板')
  } catch (error) {
    toast.error('复制失败，请手动复制')
  }
}

// 获取存储的嵌入模型名称（来自 metadata 文件）
const getStoredModelName = () => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (stored) {
    return stored.model_name || stored.model
  }
  return '-'
}

// 判断是否有存储的嵌入模型信息
const hasStoredModelInfo = () => {
  return !!selectedCollection.value?.embedding_models_used?.primary
}

// 判断选择的模型是否与存储的模型匹配
const isMatchingStoredModel = (model: EmbeddingModel) => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (!stored) return false
  return model.provider === stored.provider && model.model_name === stored.model
}

// 获取推荐的嵌入模型名称（创建时指定的值）
const getRecommendedModelName = () => {
  if (!selectedCollection.value?.embedding_model) return '-'
  // 从嵌入模型列表中查找显示名称
  const model = embeddingModels.value.find(
    m => m.provider === selectedCollection.value?.embedding_provider &&
         m.model_name === selectedCollection.value?.embedding_model
  )
  if (model) {
    return `${model.provider_display_name} - ${model.model_display_name}`
  }
  // 如果找不到，返回原始名称
  return `${selectedCollection.value.embedding_provider || ''} / ${selectedCollection.value.embedding_model}`
}

// 判断是否是推荐的嵌入模型（创建时指定的值）
const isRecommendedModel = (model: EmbeddingModel) => {
  if (!selectedCollection.value?.embedding_model) return false
  return model.provider === selectedCollection.value.embedding_provider &&
         model.model_name === selectedCollection.value.embedding_model
}

// 组件挂载时的初始化
onMounted(() => {
  loadVectorDatabases()
  loadEmbeddingModels()
})
</script>

<style scoped>
/* 滚动条美化 */
.overflow-y-auto::-webkit-scrollbar {
  width: 6px;
}
.overflow-y-auto::-webkit-scrollbar-track {
  background: transparent;
}
.overflow-y-auto::-webkit-scrollbar-thumb {
  background: #e2e8f0;
  border-radius: 10px;
}
.overflow-y-auto::-webkit-scrollbar-thumb:hover {
  background: #cbd5e1;
}

/* 文本行数限制 */
.line-clamp-3 {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
