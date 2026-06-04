<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="向量存储"
      subtitle="把已嵌入的向量写入向量数据库，并构建索引"
    >
      <template #meta>
        <button class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-700 bg-white border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors" @click="router.push({ name: 'VectorStores' })">
          向量存储管理
          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
          </svg>
        </button>
      </template>
    </PageHead>
    <div class="px-6 py-4">
      <MiniStepper :steps="PIPELINE_STEPS" current="store" />
    </div>

    <!-- 主内容区域 -->
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
    <!-- 左侧功能区 -->
    <div class="w-80 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        向量存储
      </h2>

      <!-- 向量数据库选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">向量数据库</h3>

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

        <div class="space-y-2">
          <label class="text-xs text-gray-600">数据库实例</label>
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
        </div>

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

        <div class="space-y-2">
          <label class="text-xs text-gray-600">选择 Collection</label>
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
        </div>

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
          <div class="flex justify-between">
            <span class="text-gray-600">向量数量</span>
            <span class="text-gray-900">{{ selectedCollection.count !== null ? selectedCollection.count : '-' }}</span>
          </div>
        </div>
      </div>

      <!-- 嵌入文档选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">嵌入文档</h3>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">选择文档</label>
          <select
            v-model="selectedEmbeddedDocument"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleEmbeddedDocumentChange"
            :disabled="!selectedCollection || loadingEmbeddedDocs"
          >
            <option :value="null">{{ selectedCollection ? '请选择文档' : '请先选择 Collection' }}</option>
            <option
              v-for="doc in embeddedDocuments"
              :key="doc.id"
              :value="doc"
            >
              {{ doc.file_name || doc.doc_name }} ({{ doc.total_items || doc.total }} 个向量)
            </option>
          </select>
        </div>

        <!-- 已选文档信息 -->
        <div v-if="selectedEmbeddedDocument" class="bg-gray-50 rounded-md border border-gray-200 p-2 space-y-1.5 text-xs">
          <div class="flex justify-between">
            <span class="text-gray-600">嵌入模型</span>
            <span class="text-gray-900">{{ selectedEmbeddedDocument.embedding_model_display_name || selectedEmbeddedDocument.embedding_model_name }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">向量维度</span>
            <span class="text-gray-900">{{ selectedEmbeddedDocument.dimension || selectedEmbeddedDocument.embedding_params?.dimension }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">向量数量</span>
            <span class="text-gray-900">{{ selectedEmbeddedDocument.total_items || selectedEmbeddedDocument.total }}</span>
          </div>
        </div>

        <!-- 维度匹配提示 -->
        <div v-if="selectedEmbeddedDocument && !isDimensionMatched" class="bg-yellow-50 border border-yellow-200 rounded-md p-2 text-xs">
          <p class="font-semibold text-yellow-800">维度不匹配</p>
          <p class="text-yellow-700 mt-1">
            嵌入文档维度 ({{ selectedEmbeddedDocument.dimension || selectedEmbeddedDocument.embedding_params?.dimension }}) 与 Collection 维度 ({{ selectedCollection?.dimension }}) 不匹配
          </p>
        </div>
      </div>

      <!-- 操作按钮 -->
      <button
        class="w-full py-2.5 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        :disabled="!canStartVectorStore || loading || !isDimensionMatched"
        @click="handleStartVectorStore"
      >
        {{ loading ? '存储中...' : '开始向量存储' }}
      </button>
      <div v-if="loading" class="mt-3">
        <div class="flex items-center justify-between text-xs text-gray-500 mb-1">
          <span>存储进度</span>
          <span>
            {{ storeProgress.current }}/{{ storeProgress.total }}
            <span v-if="storeProgress.total">（{{ storeProgress.percent }}%）</span>
          </span>
        </div>
        <div class="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
          <div
            class="h-full bg-indigo-600 transition-all duration-300"
            :style="{ width: storeProgress.percent + '%' }"
          ></div>
        </div>
      </div>
      <p v-if="canStartVectorStore && !isDimensionMatched" class="text-xs text-red-600 text-center">
        请选择维度匹配的嵌入文档
      </p>
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!storeResult" class="text-center text-gray-500 py-12">
        <svg class="mx-auto h-24 w-24 text-gray-300 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
        </svg>
        <p class="text-lg font-medium">请选择向量数据库、Collection 和嵌入文档</p>
        <p class="text-sm mt-2">完成选择后点击"开始向量存储"按钮</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between border-b border-gray-200 pb-4">
          <div>
            <h3 class="text-xl font-bold text-gray-900">向量存储结果</h3>
            <p class="text-sm text-gray-500 mt-1">
              成功存储 {{ storeResult.metadata.stored_count }} 个向量
            </p>
          </div>
          <div class="flex items-center gap-4">
            <div class="text-right">
              <p class="text-sm text-gray-600">耗时</p>
              <p class="text-lg font-semibold text-indigo-600">{{ storeResult.metadata.duration }}秒</p>
            </div>
            <div class="text-right">
              <p class="text-sm text-gray-600">成功率</p>
              <p class="text-lg font-semibold text-green-600">{{ storeResult.metadata.success_rate }}%</p>
            </div>
          </div>
        </div>

        <!-- 存储信息卡片 -->
        <details class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl shadow-sm" :open="isMetadataExpanded">
          <summary class="cursor-pointer p-6 text-sm font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-50 select-none rounded-xl transition-colors">
            存储元数据信息
          </summary>
          <div class="p-6 pt-0 space-y-4">
            <div class="grid grid-cols-2 gap-4">
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600 flex items-center gap-2">
                  <svg class="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
                  </svg>
                  向量数据库
                </label>
                <p class="text-sm text-gray-900 mt-2 font-medium">{{ storeResult.metadata.vector_db }}</p>
              </div>
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600 flex items-center gap-2">
                  <svg class="w-4 h-4 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
                  </svg>
                  Collection
                </label>
                <p class="text-sm text-gray-900 mt-2 font-medium">{{ storeResult.metadata.collection_name }}</p>
              </div>
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600 flex items-center gap-2">
                  <svg class="w-4 h-4 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                  源文档
                </label>
                <p class="text-sm text-gray-900 mt-2 font-medium">{{ storeResult.metadata.source_file }}</p>
              </div>
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600 flex items-center gap-2">
                  <svg class="w-4 h-4 text-orange-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 21a4 4 0 01-4-4V5a2 2 0 012-2h4a2 2 0 012 2v12a4 4 0 01-4 4zm0 0h12a2 2 0 002-2v-4a2 2 0 00-2-2h-2.343M11 7.343l1.657-1.657a2 2 0 012.828 0l2.829 2.829a2 2 0 010 2.828l-8.486 8.485M7 17h.01" />
                  </svg>
                  向量维度
                </label>
                <p class="text-sm text-gray-900 mt-2 font-medium">{{ storeResult.metadata.dimension }}</p>
              </div>
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600">总向量数</label>
                <p class="text-sm text-gray-900 mt-2 font-medium">{{ storeResult.metadata.total_vectors }}</p>
              </div>
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600">成功存储</label>
                <p class="text-sm text-green-600 mt-2 font-semibold">{{ storeResult.metadata.stored_count }}</p>
              </div>
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600">存储时间</label>
                <p class="text-sm text-gray-900 mt-2 font-medium">{{ formatTimestamp(storeResult.metadata.timestamp) }}</p>
              </div>
              <div class="bg-white rounded-lg border border-gray-100 p-4">
                <label class="text-sm font-semibold text-gray-600">度量方式</label>
                <p class="text-sm text-gray-900 mt-2 font-medium uppercase">{{ storeResult.metadata.metric_type }}</p>
              </div>
            </div>
          </div>
        </details>

        <!-- 存储详情列表 -->
        <div v-if="totalDetailsCount > 0" class="space-y-4">
          <h4 class="text-lg font-semibold text-gray-900 flex items-center gap-2">
            <svg class="w-5 h-5 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
            </svg>
            存储详情
            <svg
              v-if="loadingDetails"
              class="animate-spin h-4 w-4 text-indigo-600 ml-2"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                class="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                stroke-width="4"
              ></circle>
              <path
                class="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
          </h4>

          <div class="border border-gray-200 rounded-xl overflow-hidden">
            <div class="overflow-x-auto">
              <table class="min-w-full divide-y divide-gray-200">
                <thead class="bg-gray-50">
                  <tr>
                    <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                      索引
                    </th>
                    <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                      向量 ID
                    </th>
                    <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                      内容预览
                    </th>
                    <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                      状态
                    </th>
                  </tr>
                </thead>
                <tbody class="bg-white divide-y divide-gray-200">
                  <tr
                    v-for="(detail, index) in paginatedDetails"
                    :key="index"
                    class="hover:bg-gray-50 transition-colors"
                  >
                    <td class="px-4 py-4 whitespace-nowrap">
                      <span class="text-sm font-medium text-gray-900">#{{ getDetailNumber(index) }}</span>
                    </td>
                    <td class="px-4 py-4 whitespace-nowrap">
                      <span class="text-sm font-mono text-gray-600">{{ detail.vector_id }}</span>
                    </td>
                    <td class="px-4 py-4">
                      <div class="text-sm text-gray-900 truncate max-w-md" :title="detail.content">
                        {{ detail.content }}
                      </div>
                    </td>
                    <td class="px-4 py-4 whitespace-nowrap">
                      <span
                        :class="detail.status === 'success' ? 'bg-green-100 text-green-800 border-green-200' : 'bg-red-100 text-red-800 border-red-200'"
                        class="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold border"
                      >
                        {{ detail.status === 'success' ? '成功' : '失败' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- 分页控制 -->
          <div
            v-if="totalDetailsCount > pageSize"
            class="flex items-center justify-between pt-4 px-2"
          >
            <div class="text-sm text-gray-600">
              显示第 <span class="font-semibold text-gray-900">{{ (currentPage - 1) * pageSize + 1 }}</span>
              至 <span class="font-semibold text-gray-900">{{ (currentPage - 1) * pageSize + storeResult.details.length }}</span>
              条，共 <span class="font-semibold text-gray-900">{{ totalDetailsCount }}</span> 条
            </div>
            <div class="flex items-center gap-2">
              <button
                class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-white transition-colors"
                :disabled="currentPage === 1 || loadingDetails"
                @click="loadEmbeddedDocumentDetails(currentPage - 1)"
              >
                上一页
              </button>
              <span class="text-sm text-gray-600 px-2">
                第 <span class="font-semibold text-indigo-600">{{ currentPage }}</span> / {{ totalPages }} 页
              </span>
              <button
                class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-white transition-colors"
                :disabled="currentPage === totalPages || loadingDetails"
                @click="loadEmbeddedDocumentDetails(currentPage + 1)"
              >
                下一页
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getVectorDatabases, type VectorDatabase } from '@/services/configuration/vectorDatabaseApi'
import { listCollections, type CollectionInfo } from '@/services/resource/collectionApi'
import { getEmbeddedDocuments, getEmbeddedDocumentDetail, type EmbeddedDocumentListItem } from '@/services/resource/embeddedDocumentApi'
import { startVectorStoreStream } from '@/services/pipeline/vectorStoreApi'
import { useToast } from '@/composables/useToast'
import PageHead from '@/components/ui/PageHead.vue'
import MiniStepper from '@/components/ui/MiniStepper.vue'

const PIPELINE_STEPS = [
  { id: 'load', title: '文档加载', path: '/pipeline/document-load' },
  { id: 'chunk', title: '文档切块', path: '/pipeline/document-chunk' },
  { id: 'embed', title: '文档嵌入', path: '/pipeline/document-embed' },
  { id: 'store', title: '向量存储', path: '/pipeline/vector-store' },
]

const toast = useToast()
const router = useRouter()

// 部署类型选项
const deploymentTypes = [
  { value: 'local' as const, label: '本地数据库' },
  { value: 'cloud' as const, label: '云端数据库' }
]

// 类型别名，用于兼容现有代码
type Collection = CollectionInfo
type EmbeddedDocument = EmbeddedDocumentListItem

interface StoreDetail {
  vector_id: string
  content: string
  status: 'success' | 'failed'
}

interface StoreResult {
  metadata: {
    vector_db: string
    collection_name: string
    source_file: string
    dimension: number
    total_vectors: number
    stored_count: number
    duration: number
    success_rate: number
    timestamp: string
    metric_type: string
  }
  details: StoreDetail[]
}

// 向量数据库相关
const deploymentType = ref<'local' | 'cloud' | null>(null)
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// 设置部署类型
const setDeploymentType = (type: 'local' | 'cloud') => {
  if (deploymentType.value === type) {
    deploymentType.value = null
  } else {
    deploymentType.value = type
  }
  handleDeploymentTypeChange()
}

// Collection 相关
const collections = ref<Collection[]>([])
const selectedCollection = ref<Collection | null>(null)
const loadingCollections = ref(false)

// 嵌入文档相关
const embeddedDocuments = ref<EmbeddedDocument[]>([])
const selectedEmbeddedDocument = ref<EmbeddedDocument | null>(null)
const loadingEmbeddedDocs = ref(false)

// 向量存储结果
const storeResult = ref<StoreResult | null>(null)
const loading = ref(false)
const storeProgress = ref({ current: 0, total: 0, percent: 0 })
let storeAbortController: AbortController | null = null
const loadingDetails = ref(false)
const totalDetailsCount = ref(0) // 嵌入文档总数（用于分页）

// 元数据折叠状态
const isMetadataExpanded = ref(false)

// 分页相关
const currentPage = ref(1)
const pageSize = ref(20)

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

// 维度是否匹配
const isDimensionMatched = computed(() => {
  if (!selectedCollection.value || !selectedEmbeddedDocument.value) return true
  const embeddingDimension = selectedEmbeddedDocument.value.dimension ||
                              selectedEmbeddedDocument.value.embedding_params?.dimension
  return selectedCollection.value.dimension === embeddingDimension
})

// 是否可以开始向量存储
const canStartVectorStore = computed(() => {
  return (
    selectedVectorDb.value !== null &&
    selectedCollection.value !== null &&
    selectedEmbeddedDocument.value !== null
  )
})

// 返回当前页的详情（直接返回后端分页数据）
const paginatedDetails = computed(() => {
  if (!storeResult.value?.details) return []
  return storeResult.value.details
})

// 计算总页数
const totalPages = computed(() => {
  if (totalDetailsCount.value === 0) return 1
  return Math.ceil(totalDetailsCount.value / pageSize.value)
})

// 获取详情编号（考虑分页）
const getDetailNumber = (index: number) => {
  return (currentPage.value - 1) * pageSize.value + index + 1
}

// 格式化时间戳
const formatTimestamp = (timestamp: string): string => {
  return new Date(timestamp).toLocaleString('zh-CN')
}

// 加载向量数据库列表
const loadVectorDatabases = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      // 只加载已启用的数据库
      vectorDbs.value = res.data.items.filter(db => db.enable)
    } else {
      toast.error(res.message || '加载向量数据库失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '加载向量数据库失败')
  } finally {
    loadingVectorDbs.value = false
  }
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
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '加载集合列表失败')
  } finally {
    loadingCollections.value = false
  }
}

// 加载嵌入文档列表
const loadEmbeddedDocuments = async () => {
  if (!selectedCollection.value) return

  loadingEmbeddedDocs.value = true
  embeddedDocuments.value = []
  try {
    const res = await getEmbeddedDocuments(1, 100)
    if (res.success && res.data) {
      // 过滤出维度匹配的文档
      // const collectionDimension = selectedCollection.value.dimension  // 未使用，保留以备将来使用
      embeddedDocuments.value = res.data.items.map(item => ({
        ...item,
        // 添加兼容字段
        file_name: item.doc_name,
        embedding_model_display_name: item.embedding_model_name,
        dimension: (typeof item.embedding_params?.dimension === 'number' ? item.embedding_params.dimension : undefined) || item.dimension,
        total_items: item.total
      }))
    } else {
      toast.error(res.message || '加载嵌入文档列表失败')
    }
  } catch (_error: unknown) {
    toast.error('加载嵌入文档列表失败')
  } finally {
    loadingEmbeddedDocs.value = false
  }
}

// 处理部署类型变更
const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddedDocument.value = null
  collections.value = []
  embeddedDocuments.value = []
  storeResult.value = null
  totalDetailsCount.value = 0
  currentPage.value = 1
}

// 处理向量数据库变更
const handleVectorDbChange = () => {
  selectedCollection.value = null
  selectedEmbeddedDocument.value = null
  embeddedDocuments.value = []
  storeResult.value = null
  totalDetailsCount.value = 0
  currentPage.value = 1
  // 加载集合列表
  loadCollections()
}

// 处理 Collection 变更
const handleCollectionChange = () => {
  selectedEmbeddedDocument.value = null
  storeResult.value = null
  totalDetailsCount.value = 0
  currentPage.value = 1
  // 加载嵌入文档列表
  loadEmbeddedDocuments()
}

// 处理嵌入文档变更
const handleEmbeddedDocumentChange = () => {
  storeResult.value = null
  totalDetailsCount.value = 0
  currentPage.value = 1
}

// 加载嵌入文档详情（分页）
const loadEmbeddedDocumentDetails = async (page: number = 1) => {
  if (!selectedEmbeddedDocument.value || !storeResult.value) return

  loadingDetails.value = true
  try {
    const response = await getEmbeddedDocumentDetail(
      selectedEmbeddedDocument.value.id,
      page,
      pageSize.value
    )

    if (response.success && response.data) {
      // 转换嵌入数据为详情列表格式
      const details: StoreDetail[] = response.data.embeddings.map((emb, index) => ({
        vector_id: emb.embedding_id || `embedding_${index}`,
        content: emb.content,
        status: 'success' as const
      }))

      // 更新 storeResult 的 details
      storeResult.value.details = details
      currentPage.value = page

      // 更新总数（从 API 分页信息中获取）
      if (response.pagination) {
        totalDetailsCount.value = response.pagination.total
      } else {
        // 如果没有分页信息，使用嵌入文档的总数
        totalDetailsCount.value = selectedEmbeddedDocument.value.total_items || selectedEmbeddedDocument.value.total || 0
      }
    } else {
      toast.error(response.message || '加载嵌入文档详情失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '加载嵌入文档详情失败')
  } finally {
    loadingDetails.value = false
  }
}

// 开始向量存储
const handleStartVectorStore = async () => {
  if (!canStartVectorStore.value || !isDimensionMatched.value) {
    return
  }

  if (!selectedVectorDb.value || !selectedCollection.value || !selectedEmbeddedDocument.value) {
    toast.error('请选择完整的配置信息')
    return
  }

  loading.value = true
  // 每次开始向量存储时，将元数据区域设置为折叠状态
  isMetadataExpanded.value = false
  storeProgress.value = { current: 0, total: 0, percent: 0 }

  const dimension = selectedEmbeddedDocument.value.dimension ||
    (typeof selectedEmbeddedDocument.value.embedding_params?.dimension === 'number'
      ? selectedEmbeddedDocument.value.embedding_params.dimension
      : undefined) || 0

  try {
    storeAbortController = new AbortController()
    let finalStored = 0
    let finalTotal = 0
    let finalFailed = 0
    let finalDuration = 0

    for await (const event of startVectorStoreStream(
      {
        file_path: selectedEmbeddedDocument.value.file_path,
        provider: selectedVectorDb.value.provider,
        vector_db_name: selectedVectorDb.value.vector_db_name,
        collection_name: selectedCollection.value.name,
        dimension,
        batch_size: 10,
      },
      storeAbortController.signal
    )) {
      if (event.type === 'batch') {
        const total = event.total_count || 0
        const current = event.stored_count
        storeProgress.value = {
          current,
          total,
          percent: total > 0 ? Math.round((current / total) * 100) : 0,
        }
      } else if (event.type === 'done') {
        finalStored = event.stored_count
        finalTotal = event.total_count
        finalFailed = event.failed_count
        finalDuration = event.duration
        storeProgress.value = {
          current: event.stored_count,
          total: event.total_count,
          percent: event.total_count > 0
            ? Math.round((event.stored_count / event.total_count) * 100)
            : 0,
        }
      } else if (event.type === 'error') {
        toast.error(event.message || '向量存储失败')
        return
      }
    }

    if (finalTotal === 0) {
      toast.error('向量存储未完成')
      return
    }

    const successRate = finalTotal > 0 ? Math.round((finalStored / finalTotal) * 10000) / 100 : 0
    storeResult.value = {
      metadata: {
        vector_db: selectedVectorDb.value.vector_db_display_name || selectedVectorDb.value.vector_db_name,
        collection_name: selectedCollection.value.name,
        source_file: selectedEmbeddedDocument.value.file_name || selectedEmbeddedDocument.value.doc_name,
        dimension,
        total_vectors: finalTotal,
        stored_count: finalStored,
        duration: finalDuration,
        success_rate: successRate,
        timestamp: new Date().toISOString(),
        metric_type: selectedCollection.value.metric_type || 'Cosine',
      },
      details: [],
    }

    currentPage.value = 1
    if (finalFailed > 0) {
      toast.error(`向量存储完成，但有 ${finalFailed} 条失败`)
    } else {
      toast.success(`向量存储成功！已存储 ${finalStored}/${finalTotal} 个向量`)
    }

    await loadEmbeddedDocumentDetails(1)
  } catch (error: any) {
    toast.error(error.response?.data?.detail || error.message || '向量存储失败')
  } finally {
    loading.value = false
    storeAbortController = null
  }
}

// 组件挂载时的初始化
onMounted(() => {
  loadVectorDatabases()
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
</style>
