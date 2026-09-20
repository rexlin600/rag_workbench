<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="集合管理"
      subtitle="管理向量数据库中的集合及向量数据，支持新建集合、向集合写入向量与数据探查"
    >
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="handleRefresh"
            :disabled="isRefreshing"
            class="btn flex items-center gap-1.5"
          >
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': isRefreshing }" />
            <span>{{ isRefreshing ? '刷新中...' : '刷新' }}</span>
          </button>
          <button
            @click="handleCreateCollection"
            class="btn btn-primary flex items-center gap-1.5"
          >
            <Plus class="w-4 h-4" />
            <span>新增集合</span>
          </button>
        </div>
      </template>
    </PageHead>

    <!-- 部署模式 Tab 切换 -->
    <div class="px-6 pt-2 pb-0 shrink-0">
      <div class="flex items-center gap-1 border-b border-gray-200">
        <button
          type="button"
          class="flex items-center gap-2 px-5 py-3 text-sm font-medium border-b-2 -mb-px transition-colors cursor-pointer"
          :class="activeTab === 'local' ? 'border-indigo-600 text-indigo-600 font-semibold' : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'"
          @click="activeTab = 'local'"
        >
          <HardDrive class="w-4 h-4" />
          <span>本地数据库</span>
        </button>
        <button
          type="button"
          class="flex items-center gap-2 px-5 py-3 text-sm font-medium border-b-2 -mb-px transition-colors cursor-pointer"
          :class="activeTab === 'cloud' ? 'border-indigo-600 text-indigo-600 font-semibold' : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'"
          @click="activeTab = 'cloud'"
        >
          <Cloud class="w-4 h-4" />
          <span>云端数据库</span>
        </button>
      </div>
    </div>

    <!-- 主内容区域：全宽集合列表 -->
    <div class="flex flex-col flex-1 min-h-0 px-6 py-4">
      <!-- 运行中写入任务提示条 -->
      <div
        v-if="storeLoading && storeProgress && storeProgress.total > 0"
        class="mb-3 p-3 bg-indigo-50 border border-indigo-200 rounded-lg flex items-center justify-between gap-4 cursor-pointer hover:bg-indigo-100/60 transition-colors shrink-0"
        @click="showStoreDialog = true"
      >
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="relative flex h-3 w-3 shrink-0">
            <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
            <span class="relative inline-flex rounded-full h-3 w-3 bg-indigo-600"></span>
          </span>
          <span class="text-sm font-medium text-indigo-900 truncate">
            向量写入任务执行中 ({{ storeProgress.current }}/{{ storeProgress.total }})
          </span>
          <span class="text-xs font-semibold text-indigo-700 bg-indigo-100 px-2 py-0.5 rounded-full shrink-0">
            {{ storeProgress.percent }}%
          </span>
        </div>
        <div class="flex items-center gap-3 shrink-0">
          <div class="w-32 bg-indigo-200 rounded-full h-2 overflow-hidden">
            <div
              class="bg-indigo-600 h-2 rounded-full transition-all duration-300"
              :style="{ width: storeProgress.percent + '%' }"
            ></div>
          </div>
          <span class="text-xs text-indigo-700 hover:text-indigo-900 font-medium">查看进度</span>
        </div>
      </div>

      <!-- 集合列表 -->
      <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden">
        <CollectionList
          ref="listRef"
          :deployment-type="activeTab"
          @store-vector="handleRowStoreVector"
          @view-vectors="handleRowViewVectors"
        />
      </div>
    </div>

    <!-- 向量写入弹窗（根据当前页面 Tab 决定部署类型，无需手动选本地/云端） -->
    <Dialog
      v-model:visible="showStoreDialog"
      title="向集合写入向量"
      width="max-w-6xl"
    >
      <div class="grid grid-cols-1 gap-4 py-1 md:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] md:max-h-[68vh]">
        <div class="space-y-4 min-w-0 md:overflow-y-auto md:pr-1">
        <!-- 部署类型环境提示（只读展示） -->
        <div class="flex items-center justify-between bg-gray-50 border border-gray-200 rounded-md px-3 py-2 text-xs">
          <span class="text-gray-600">目标部署环境</span>
          <span class="inline-flex items-center gap-1.5 font-medium px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
            <HardDrive v-if="activeTab === 'local'" class="w-3.5 h-3.5" />
            <Cloud v-else class="w-3.5 h-3.5" />
            <span>{{ activeTab === 'local' ? '本地数据库' : '云端数据库' }}</span>
          </span>
        </div>

        <!-- 向量数据库选择 -->
        <div class="space-y-2">
          <label class="text-sm font-semibold text-gray-700">向量数据库实例</label>
          <select
            v-model="selectedVectorDb"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleVectorDbChange"
            :disabled="loadingVectorDbs || isLockedTarget"
          >
            <option :value="null">请选择数据库</option>
            <option
              v-for="db in filteredVectorDbs"
              :key="db.id"
              :value="db"
            >
              {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
            </option>
          </select>

          <!-- 已选数据库信息 -->
          <div v-if="selectedVectorDb" class="bg-gray-50 rounded-md border border-gray-200 p-2 space-y-1 text-xs">
            <div class="flex justify-between">
              <span class="text-gray-600">提供商</span>
              <span class="text-gray-900 font-medium">{{ selectedVectorDb.provider_display_name }}</span>
            </div>
            <div class="flex justify-between">
              <span class="text-gray-600">实例名称</span>
              <span class="text-gray-900 font-medium">{{ selectedVectorDb.vector_db_display_name }}</span>
            </div>
          </div>
        </div>

        <!-- Collection 选择 -->
        <div class="space-y-2 pt-3 border-t border-gray-100">
          <label class="text-sm font-semibold text-gray-700">目标 Collection</label>
          <select
            v-model="selectedCollection"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleCollectionChange"
            :disabled="!selectedVectorDb || loadingCollections || isLockedTarget"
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
          <div v-if="selectedCollection" class="bg-gray-50 rounded-md border border-gray-200 p-2.5 space-y-1.5 text-xs">
            <div class="flex justify-between">
              <span class="text-gray-600">向量维度</span>
              <span class="text-gray-900 font-medium">{{ selectedCollection.dimension }}</span>
            </div>
            <div class="flex justify-between">
              <span class="text-gray-600">度量方式</span>
              <span class="text-gray-900 uppercase font-medium">{{ selectedCollection.metric_type || '-' }}</span>
            </div>
            <div class="flex justify-between">
              <span class="text-gray-600">向量数量</span>
              <span class="text-gray-900 font-medium">{{ selectedCollection.count !== null ? selectedCollection.count : '-' }}</span>
            </div>
          </div>
        </div>

        <!-- 嵌入文档选择 -->
        <div class="space-y-2 pt-3 border-t border-gray-100">
          <label class="text-sm font-semibold text-gray-700">来源嵌入文档</label>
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

          <!-- 已选文档信息 -->
          <div v-if="selectedEmbeddedDocument" class="bg-gray-50 rounded-md border border-gray-200 p-2.5 space-y-1.5 text-xs">
            <div class="flex justify-between">
              <span class="text-gray-600">嵌入模型</span>
              <span class="text-gray-900 font-medium">{{ selectedEmbeddedDocument.embedding_model_display_name || selectedEmbeddedDocument.embedding_model_name }}</span>
            </div>
            <div class="flex justify-between">
              <span class="text-gray-600">向量维度</span>
              <span class="text-gray-900 font-medium">{{ selectedEmbeddedDocument.dimension || selectedEmbeddedDocument.embedding_params?.dimension }}</span>
            </div>
            <div class="flex justify-between">
              <span class="text-gray-600">向量数量</span>
              <span class="text-gray-900 font-medium">{{ selectedEmbeddedDocument.total_items || selectedEmbeddedDocument.total }}</span>
            </div>
          </div>

          <!-- 维度匹配提示 -->
          <div v-if="selectedEmbeddedDocument && !isDimensionMatched" class="bg-yellow-50 border border-yellow-200 rounded-md p-2.5 text-xs">
            <p class="font-semibold text-yellow-800">维度不匹配</p>
            <p class="text-yellow-700 mt-1">
              嵌入文档维度 ({{ selectedEmbeddedDocument.dimension || selectedEmbeddedDocument.embedding_params?.dimension }}) 与 Collection 维度 ({{ selectedCollection?.dimension }}) 不匹配
            </p>
          </div>
        </div>

        </div>

        <div class="space-y-4 min-w-0 md:overflow-y-auto md:pl-1">
          <div class="rounded-lg border border-indigo-100 bg-indigo-50/50 p-3 space-y-2 text-xs">
            <div class="flex items-center justify-between">
              <span class="font-semibold text-indigo-950">写入确认</span>
              <span :class="isDimensionMatched && selectedEmbeddedDocument ? 'text-emerald-700' : 'text-gray-500'">
                {{ selectedEmbeddedDocument ? (isDimensionMatched ? '维度匹配' : '维度不匹配') : '等待选择来源' }}
              </span>
            </div>
            <div class="grid grid-cols-[72px_minmax(0,1fr)] gap-y-1 text-gray-600">
              <span>目标集合</span><span class="truncate font-medium text-gray-900">{{ selectedCollection?.name || '未选择' }}</span>
              <span>集合维度</span><span class="font-medium text-gray-900">{{ selectedCollection?.dimension ?? '-' }}</span>
              <span>来源文档</span><span class="truncate font-medium text-gray-900">{{ selectedEmbeddedDocument ? (selectedEmbeddedDocument.file_name || selectedEmbeddedDocument.doc_name) : '未选择' }}</span>
              <span>待写入向量</span><span class="font-medium text-gray-900">{{ selectedEmbeddedDocument ? (selectedEmbeddedDocument.total_items || selectedEmbeddedDocument.total) : '-' }}</span>
            </div>
          </div>

        <!-- 列映射：结构化 record → 集合 Schema -->
        <div v-if="selectedCollection && selectedEmbeddedDocument" class="space-y-2 pt-3 border-t border-gray-100">
          <label class="text-sm font-semibold text-gray-700">列映射配置</label>
          <p v-if="mappableSchemaFields.length === 0" class="text-[11px] leading-5 text-gray-500">
            当前集合没有可映射的自定义列。列投射只适用于 JSON / JSONL / CSV / Excel（按行）加载后「按记录切分」的嵌入结果。
          </p>
          <p v-else-if="recordKeys.length === 0" class="text-[11px] leading-5 text-amber-800 bg-amber-50 border border-amber-200 rounded-md p-2">
            这份嵌入文档没有结构化 record，无法映射列。请用 JSON / JSONL / CSV / Excel（按行）加载，切块选「按记录切分」，再重新嵌入。
          </p>
          <div v-else class="space-y-2">
            <p class="text-[11px] leading-5 text-gray-500">
              把记录字段写入集合列。未映射的列不写；空值不会写入，避免过滤时误伤。
            </p>
            <div class="border border-gray-200 rounded-md overflow-hidden max-h-48 overflow-y-auto">
              <div class="grid grid-cols-[1fr_1fr_auto] gap-1 px-3 py-1.5 bg-gray-50 text-[11px] text-gray-500 font-medium">
                <span>集合列</span>
                <span>记录字段</span>
                <span>填充</span>
              </div>
              <div
                v-for="field in mappableSchemaFields"
                :key="field.name"
                class="grid grid-cols-[1fr_1fr_auto] gap-2 px-3 py-1.5 items-center border-t border-gray-100 text-xs"
              >
                <span class="font-mono text-gray-800 truncate" :title="field.type">
                  {{ field.name }}
                </span>
                <select
                  v-model="fieldMap[field.name]"
                  class="w-full min-w-0 px-1.5 py-1 border border-gray-300 rounded text-xs"
                >
                  <option value="">不映射</option>
                  <option v-for="key in recordKeys" :key="key" :value="key">{{ key }}</option>
                </select>
                <span class="text-gray-500 w-12 text-right">{{ fillRateLabel(field.name) }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 存储进度条 -->
        <div v-if="storeLoading && storeProgress" class="space-y-2 p-3 bg-indigo-50/50 rounded-lg border border-indigo-100">
          <div class="flex items-center justify-between text-xs text-gray-600 font-medium">
            <span>存储进度</span>
            <span>
              {{ storeProgress.current }}/{{ storeProgress.total }}
              <span v-if="storeProgress.total">（{{ storeProgress.percent }}%）</span>
            </span>
          </div>
          <div class="w-full h-2 bg-gray-200 rounded-full overflow-hidden">
            <div
              class="h-full bg-indigo-600 transition-all duration-300"
              :style="{ width: storeProgress.percent + '%' }"
            ></div>
          </div>
          <p class="text-[11px] leading-4 text-gray-500">离开或关闭弹窗不会中断任务，后台会继续处理。</p>
        </div>

        <p v-if="canStartVectorStore && !isDimensionMatched" class="text-xs text-red-600 text-center font-medium">
          请选择维度匹配的嵌入文档
        </p>
        </div>
      </div>

      <template #footer>
        <button
          class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
          @click="showStoreDialog = false"
        >
          取消
        </button>
        <button
          class="btn btn-primary"
          :disabled="!canStartVectorStore || storeLoading || !isDimensionMatched"
          @click="handleStartVectorStore"
        >
          {{ storeLoading ? '写入中...' : '开始写入向量' }}
        </button>
      </template>
    </Dialog>

    <!-- 查看向量数据弹窗 -->
    <Dialog
      v-model:visible="showVectorsModal"
      :title="viewingCollection ? `向量数据 - ${viewingCollection.name}` : '向量数据'"
      width="max-w-6xl"
    >
      <div class="h-[68vh] flex flex-col">
        <VectorDataList
          v-if="showVectorsModal"
          :deployment-type="activeTab"
          :initial-vector-db="viewingVectorDb"
          :initial-collection="viewingCollection?.name"
        />
      </div>
      <template #footer>
        <button
          class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
          @click="showVectorsModal = false"
        >
          关闭
        </button>
      </template>
    </Dialog>

    <!-- 写入完成提示弹窗 -->
    <Dialog v-model:visible="showResultDialog" title="写入完成">
      <p class="text-sm text-gray-700">{{ resultSummary }}</p>
      <p class="text-xs text-gray-500 mt-2">集合中的向量数量已更新，可在列表中点击「查看向量」查看数据。</p>
      <template #footer>
        <button class="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg" @click="showResultDialog = false">知道了</button>
      </template>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { Plus, RefreshCw, HardDrive, Cloud } from 'lucide-vue-next'
import CollectionList from '@/components/pipeline/lists/CollectionList.vue'
import VectorDataList from '@/components/pipeline/lists/VectorDataList.vue'
import PageHead from '@/components/ui/PageHead.vue'
import Dialog from '@/components/ui/Dialog.vue'
import { useToast } from '@/composables/useToast'
import { getVectorDatabases, type VectorDatabase } from '@/services/ai-config/vectorDatabaseApi'
import { listCollections, type CollectionInfo } from '@/services/pipeline/collectionApi'
import { getEmbeddedDocuments, getEmbeddedDocumentDetail, type EmbeddedDocumentListItem } from '@/services/pipeline/embeddedDocumentApi'
import { startVectorStoreStream } from '@/services/pipeline/vectorStoreApi'
import { useResumePipelineJob } from '@/composables/useResumePipelineJob'

const toast = useToast()
const listRef = ref<{ refresh: () => Promise<void>; openCreateModal: () => void; selectedVectorDb: VectorDatabase | null; filteredVectorDbs: VectorDatabase[] } | null>(null)
const activeTab = ref<'local' | 'cloud'>('local')
const isRefreshing = ref(false)

// 刷新当前列表
const handleRefresh = async () => {
  isRefreshing.value = true
  try {
    await listRef.value?.refresh()
  } finally {
    isRefreshing.value = false
  }
}

// 新建集合
const handleCreateCollection = () => {
  listRef.value?.openCreateModal()
}

// ----------------------------------------------------
// 查看向量数据弹窗
// ----------------------------------------------------
const showVectorsModal = ref(false)
const viewingVectorDb = ref<VectorDatabase | null>(null)
const viewingCollection = ref<CollectionInfo | null>(null)

const handleRowViewVectors = (payload: { collection: CollectionInfo; vectorDb: VectorDatabase | null }) => {
  viewingVectorDb.value = payload.vectorDb
  viewingCollection.value = payload.collection
  showVectorsModal.value = true
}

// ----------------------------------------------------
// 向量写入逻辑与弹窗
// ----------------------------------------------------
const showStoreDialog = ref(false)
const showResultDialog = ref(false)
const resultSummary = ref('')
const isLockedTarget = ref(false)

const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

const collections = ref<CollectionInfo[]>([])
const selectedCollection = ref<CollectionInfo | null>(null)
const loadingCollections = ref(false)

const embeddedDocuments = ref<EmbeddedDocumentListItem[]>([])
const selectedEmbeddedDocument = ref<EmbeddedDocumentListItem | null>(null)
const loadingEmbeddedDocs = ref(false)

const storeLoading = ref(false)
const storeProgress = ref({ current: 0, total: 0, percent: 0 })
let storeAbortController: AbortController | null = null
let storeFinal = { stored: 0, total: 0, failed: 0, duration: 0 }
// 失败批次信息（用于完成时的汇总提示）
let storeLastBatchError = ''
let storeBatchErrorSeen = false

const RESERVED_SCHEMA_FIELDS = new Set([
  'id', 'content', 'vector', 'embedding_id', 'word_count', 'token_count',
  'dimension', 'ref_chunk_id', 'chunk_level', 'parent_id',
])
const fieldMap = ref<Record<string, string>>({})
const recordKeys = ref<string[]>([])
const recordSamples = ref<Array<Record<string, unknown>>>([])
const loadingFieldMap = ref(false)

// 数据库按当前 Tab 严格过滤，弹窗不需让用户重复选择本地/云端
const filteredVectorDbs = computed(() => {
  return vectorDbs.value.filter(db => {
    if (activeTab.value === 'local') return db.is_local === true
    return db.is_local === false
  })
})

const isDimensionMatched = computed(() => {
  if (!selectedCollection.value || !selectedEmbeddedDocument.value) return true
  const embeddingDimension = selectedEmbeddedDocument.value.dimension ||
                              selectedEmbeddedDocument.value.embedding_params?.dimension
  return selectedCollection.value.dimension === embeddingDimension
})

const canStartVectorStore = computed(() => {
  return (
    selectedVectorDb.value !== null &&
    selectedCollection.value !== null &&
    selectedEmbeddedDocument.value !== null
  )
})

const mappableSchemaFields = computed(() => {
  const schema = selectedCollection.value?.fields_schema || {}
  return Object.entries(schema)
    .filter(([name]) => !RESERVED_SCHEMA_FIELDS.has(name))
    .map(([name, type]) => ({ name, type }))
})

const schemaTypes = computed(() => {
  const types: Record<string, string> = {}
  for (const field of mappableSchemaFields.value) {
    types[field.name] = field.type
  }
  return types
})

const activeFieldMap = computed(() => {
  const mapped: Record<string, string> = {}
  for (const [dest, src] of Object.entries(fieldMap.value)) {
    if (src) mapped[dest] = src
  }
  return mapped
})

const fillRateLabel = (dest: string) => {
  const src = fieldMap.value[dest]
  if (!src || recordSamples.value.length === 0) return '—'
  const hit = recordSamples.value.filter((record) => {
    const value = record[src]
    return value !== undefined && value !== null && value !== ''
  }).length
  return `${Math.round((hit / recordSamples.value.length) * 100)}%`
}

const resetFieldMapState = () => {
  fieldMap.value = {}
  recordKeys.value = []
  recordSamples.value = []
}

const loadRecordPreview = async () => {
  resetFieldMapState()
  if (!selectedEmbeddedDocument.value) return
  loadingFieldMap.value = true
  try {
    const response = await getEmbeddedDocumentDetail(selectedEmbeddedDocument.value.id, 1, 50)
    if (!response.success || !response.data) return
    const keys = new Set<string>()
    const samples: Array<Record<string, unknown>> = []
    for (const item of response.data.embeddings || []) {
      const record = item.record
      if (!record || typeof record !== 'object') continue
      samples.push(record)
      Object.keys(record).forEach((key) => keys.add(key))
    }
    recordKeys.value = Array.from(keys).sort()
    recordSamples.value = samples
    const nextMap: Record<string, string> = {}
    for (const field of mappableSchemaFields.value) {
      nextMap[field.name] = keys.has(field.name) ? field.name : ''
    }
    fieldMap.value = nextMap
  } catch {
    resetFieldMapState()
  } finally {
    loadingFieldMap.value = false
  }
}

const loadVectorDatabases = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      vectorDbs.value = res.data.items.filter(db => db.enable)
    }
  } catch (error: any) {
    toast.error('获取向量数据库失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingVectorDbs.value = false
  }
}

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
    }
  } catch (error: any) {
    toast.error('获取集合列表失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingCollections.value = false
  }
}

const loadEmbeddedDocuments = async () => {
  if (!selectedCollection.value) return
  loadingEmbeddedDocs.value = true
  embeddedDocuments.value = []
  try {
    const res = await getEmbeddedDocuments(1, 100)
    if (res.success && res.data) {
      embeddedDocuments.value = res.data.items.map(item => ({
        ...item,
        file_name: item.doc_name,
        embedding_model_display_name: item.embedding_model_name,
        dimension: (typeof item.embedding_params?.dimension === 'number' ? item.embedding_params.dimension : undefined) || item.dimension,
        total_items: item.total
      }))
    }
  } catch (_error: unknown) {
    toast.error('获取嵌入文档列表失败')
  } finally {
    loadingEmbeddedDocs.value = false
  }
}

const handleVectorDbChange = () => {
  selectedCollection.value = null
  selectedEmbeddedDocument.value = null
  embeddedDocuments.value = []
  resetFieldMapState()
  loadCollections()
}

const handleCollectionChange = () => {
  selectedEmbeddedDocument.value = null
  resetFieldMapState()
  loadEmbeddedDocuments()
}

const handleEmbeddedDocumentChange = () => {
  loadRecordPreview()
}

// 行内点击「写入向量」时，锁定当前 collection 作为写入目标
const handleOpenStoreModal = async (targetCollection: CollectionInfo) => {
  await loadVectorDatabases()
  isLockedTarget.value = true
  const currentDb = listRef.value?.selectedVectorDb
  if (currentDb) {
    const found = filteredVectorDbs.value.find(db => db.id === currentDb.id || (db.provider === currentDb.provider && db.vector_db_name === currentDb.vector_db_name))
    selectedVectorDb.value = found || currentDb
  } else if (filteredVectorDbs.value.length > 0) {
    selectedVectorDb.value = filteredVectorDbs.value[0]
  }
  await loadCollections()
  const foundCol = collections.value.find(c => c.name === targetCollection.name)
  selectedCollection.value = foundCol || targetCollection
  handleCollectionChange()
  showStoreDialog.value = true
}

const handleRowStoreVector = (payload: { collection: CollectionInfo; vectorDb: VectorDatabase | null }) => {
  handleOpenStoreModal(payload.collection)
}

const applyStoreStreamEvent = (event: {
  type?: string
  total_count?: number
  stored_count?: number
  failed_count?: number
  failed_in_batch?: number
  duration?: number
  message?: string
  error?: string
  batch_index?: number
}) => {
  if (event.type === 'started') {
    // 任务已启动：立刻显示 0/N 初始进度，点击后无需等首批写入完成
    storeProgress.value = { current: 0, total: event.total_count || 0, percent: 0 }
    return
  }
  if (event.type === 'batch') {
    const total = event.total_count || 0
    const current = event.stored_count || 0
    storeProgress.value = {
      current,
      total,
      percent: total > 0 ? Math.round((current / total) * 100) : 0,
    }
    if (event.error) {
      storeLastBatchError = event.error
      // 首次失败立即提示，后续批次静默累积，最终在 done 汇总
      if (!storeBatchErrorSeen) {
        storeBatchErrorSeen = true
        toast.warning(`第 ${event.batch_index ?? '?'} 批写入失败：${event.error}`, 6000)
      }
    }
    return
  }
  if (event.type === 'done') {
    storeFinal = {
      stored: event.stored_count || 0,
      total: event.total_count || 0,
      failed: event.failed_count || 0,
      duration: event.duration || 0,
    }
    storeProgress.value = {
      current: storeFinal.stored,
      total: storeFinal.total,
      percent: storeFinal.total > 0 ? Math.round((storeFinal.stored / storeFinal.total) * 100) : 0,
    }
    storeLoading.value = false
    showStoreDialog.value = false
    if (storeFinal.failed > 0) {
      const reason = storeLastBatchError ? `，最近错误：${storeLastBatchError}` : ''
      toast.error(`写入向量完成：成功 ${storeFinal.stored}/${storeFinal.total}，失败 ${storeFinal.failed} 条${reason}`, 8000)
    } else {
      const duration = storeFinal.duration > 0 ? `，耗时 ${storeFinal.duration}s` : ''
      toast.success(`写入向量成功：已存储 ${storeFinal.stored}/${storeFinal.total} 个向量${duration}`)
    }
    resultSummary.value = `已存储 ${storeFinal.stored}/${storeFinal.total} 个向量`
    showResultDialog.value = true
    listRef.value?.refresh()
    return
  }
  if (event.type === 'error') {
    storeLoading.value = false
    toast.error(event.message || '写入向量失败')
  }
}

const { resume: resumeStoreJob } = useResumePipelineJob(
  'store',
  applyStoreStreamEvent,
  (job) => {
    storeLoading.value = true
    const current = Number(job.progress?.current || 0)
    const total = Number(job.progress?.total || 0)
    storeProgress.value = {
      current,
      total,
      percent: total > 0 ? Math.round((current / total) * 100) : Number(job.progress?.value || 0),
    }
  },
)

const handleStartVectorStore = async () => {
  if (!canStartVectorStore.value || !isDimensionMatched.value) return
  if (!selectedVectorDb.value || !selectedCollection.value || !selectedEmbeddedDocument.value) {
    toast.error('请选择完整的配置信息')
    return
  }

  storeLoading.value = true
  storeProgress.value = { current: 0, total: 0, percent: 0 }

  const dimension = selectedEmbeddedDocument.value.dimension ||
    (typeof selectedEmbeddedDocument.value.embedding_params?.dimension === 'number'
      ? selectedEmbeddedDocument.value.embedding_params.dimension
      : undefined) || 0

  try {
    storeAbortController = new AbortController()
    storeFinal = { stored: 0, total: 0, failed: 0, duration: 0 }
    storeLastBatchError = ''
    storeBatchErrorSeen = false

    for await (const event of startVectorStoreStream(
      {
        file_path: selectedEmbeddedDocument.value.file_path,
        provider: selectedVectorDb.value.provider,
        vector_db_name: selectedVectorDb.value.vector_db_name,
        collection_name: selectedCollection.value.name,
        dimension,
        batch_size: 256,
        field_map: Object.keys(activeFieldMap.value).length > 0 ? activeFieldMap.value : undefined,
        schema_types: Object.keys(schemaTypes.value).length > 0 ? schemaTypes.value : undefined,
      },
      storeAbortController.signal
    )) {
      applyStoreStreamEvent(event)
      if (event.type === 'error') return
    }

    if (storeAbortController.signal.aborted) return
    if (storeFinal.total === 0) {
      toast.error('写入向量中断：进度流提前结束，任务会在后台继续，可稍后查看目标集合的向量数量确认结果', 6000)
      return
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || error.message || '写入向量失败')
  } finally {
    storeLoading.value = false
    storeAbortController = null
  }
}

watch(activeTab, () => {
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddedDocument.value = null
  collections.value = []
  embeddedDocuments.value = []
  resetFieldMapState()
})

onMounted(() => {
  loadVectorDatabases()
  void (async () => {
    try {
      await resumeStoreJob()
    } finally {
      storeLoading.value = false
    }
  })()
})

onBeforeUnmount(() => {
  storeAbortController?.abort()
})
</script>
