<template>
  <div class="flex flex-col h-full">
    <!-- 页面顶部通栏 -->
    <div class="bg-gray-50 border-b border-gray-200 px-6 py-3 flex items-center justify-between">
      <div class="flex items-center gap-2 text-sm text-gray-600">
        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
        </svg>
        <span>文档加工</span>
        <svg class="w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
        </svg>
        <span class="font-medium text-gray-900">集合功能</span>
      </div>
      <button
        @click="router.push({ name: 'CollectionManage' })"
        class="inline-flex items-center gap-2 px-4 py-2 text-sm font-semibold text-blue-700 bg-gradient-to-r from-blue-50 to-indigo-50 border border-blue-300 rounded-lg hover:from-blue-100 hover:to-indigo-100 hover:border-blue-400 hover:text-blue-800 transition-all shadow-sm"
      >
        集合资源管理
        <svg class="w-4 h-4 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
        </svg>
      </button>
    </div>

    <!-- 主内容区域 -->
    <div class="flex gap-4 flex-1 min-h-0">
    <!-- 左侧功能区 -->
    <div class="w-80 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        集合管理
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

        <!-- 新增集合按钮 -->
        <button
          class="w-full py-2.5 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          @click="showCreateModal = true"
          :disabled="!selectedVectorDb"
        >
          新增集合
        </button>
      </div>

      <!-- 使用 CreateCollectionWizard 组件 -->
      <CreateCollectionWizard
        v-if="showCreateModal && selectedVectorDb"
        :vectorDb="selectedVectorDb"
        @close="showCreateModal = false"
        @created="handleCollectionCreated"
      />
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!selectedVectorDb" class="text-center text-gray-500 py-12">
        <p>请选择向量数据库后查看集合列表</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">集合列表</h3>
            <p class="text-sm text-gray-500 mt-1">
              {{ selectedVectorDb.provider_display_name }} - {{ selectedVectorDb.vector_db_display_name }}
            </p>
          </div>
          <button
            class="flex items-center gap-2 px-4 py-2 text-sm font-medium text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-lg transition-all duration-200 border border-indigo-200 hover:border-indigo-300 shadow-sm hover:shadow disabled:opacity-50 disabled:cursor-not-allowed"
            @click="fetchCollections"
            :disabled="loadingCollections"
            title="刷新列表"
          >
            <svg :class="{'animate-spin': loadingCollections}" class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            <span>{{ loadingCollections ? '刷新中...' : '刷新' }}</span>
          </button>
        </div>

        <!-- 集合列表 -->
        <div v-if="loadingCollections && collections.length === 0" class="flex justify-center py-12">
          <svg class="animate-spin h-8 w-8 text-indigo-600" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
        </div>

        <div v-else-if="collections.length === 0" class="text-center py-12 text-gray-500 bg-gray-50 rounded-xl border-2 border-dashed border-gray-200">
          <p>暂无集合数据</p>
        </div>

        <!-- 表格形式的集合列表 -->
        <div v-else class="border border-gray-200 rounded-xl overflow-hidden">
          <div class="overflow-x-auto">
            <table class="min-w-full divide-y divide-gray-200">
              <thead class="bg-gray-50">
                <tr>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    集合名称
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    索引模式
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    向量维度
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    度量方式
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    数据类型
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    向量数量
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    运行状态
                  </th>
                </tr>
              </thead>
              <tbody class="bg-white divide-y divide-gray-200">
                <tr
                  v-for="col in collections"
                  :key="col.name"
                  class="hover:bg-gray-50 transition-colors"
                >
                  <td class="px-4 py-4 whitespace-nowrap">
                    <div class="flex items-center gap-2">
                      <div class="p-1.5 bg-blue-50 rounded-lg">
                        <svg class="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
                        </svg>
                      </div>
                      <span class="text-sm font-medium text-gray-900">{{ col.name }}</span>
                    </div>
                  </td>
                  <td class="px-4 py-4">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono bg-amber-100 text-amber-800">
                      {{ col.index_type || '-' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono bg-blue-50 text-blue-700 border border-blue-200">
                      {{ col.dimension }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono uppercase bg-purple-50 text-purple-700 border border-purple-200">
                      {{ col.metric_type || '-' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono uppercase bg-green-50 text-green-700 border border-green-200">
                      {{ col.vector_type || 'FLOAT' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono bg-orange-50 text-orange-700 border border-orange-200">
                      {{ col.count !== null ? col.count.toLocaleString() : '-' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span :class="getStatusClass(col.status)" class="text-xs font-medium px-2.5 py-1 rounded-full inline-block">
                      {{ col.status || '-' }}
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 分页控制 -->
        <div v-if="collectionsPagination.total > 0" class="flex items-center justify-between pt-4 px-2">
          <div class="text-sm text-gray-600">
            显示第 <span class="font-semibold text-gray-900">{{ (collectionsPagination.page - 1) * collectionsPagination.page_size + 1 }}</span>
            至 <span class="font-semibold text-gray-900">{{ Math.min(collectionsPagination.page * collectionsPagination.page_size, collectionsPagination.total) }}</span>
            条，共 <span class="font-semibold text-gray-900">{{ collectionsPagination.total }}</span> 条
          </div>
          <div class="flex items-center gap-2">
            <button
              class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-white transition-colors"
              :disabled="collectionsPagination.page === 1"
              @click="handlePageChange(collectionsPagination.page - 1)"
            >
              上一页
            </button>
            <span class="text-sm text-gray-600 px-2">
              第 <span class="font-semibold text-indigo-600">{{ collectionsPagination.page }}</span> / {{ collectionsPagination.total_pages }} 页
            </span>
            <button
              class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-white transition-colors"
              :disabled="collectionsPagination.page === collectionsPagination.total_pages"
              @click="handlePageChange(collectionsPagination.page + 1)"
            >
              下一页
            </button>
          </div>
        </div>
      </div>
    </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'
import { useToast } from '@/composables/useToast'
import CreateCollectionWizard from '@/components/collection/CreateCollectionWizard.vue'

const toast = useToast()
const router = useRouter()

// 部署类型选项
const deploymentTypes = [
  { value: 'local' as const, label: '本地数据库' },
  { value: 'cloud' as const, label: '云端数据库' }
]

// 向量数据库列表
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// 部署类型选择
const deploymentType = ref<'local' | 'cloud' | null>(null)

// 设置部署类型
const setDeploymentType = (type: 'local' | 'cloud') => {
  if (deploymentType.value === type) {
    deploymentType.value = null
  } else {
    deploymentType.value = type
  }
  handleDeploymentTypeChange()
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

// 集合列表相关
const collections = ref<CollectionInfo[]>([])
const loadingCollections = ref(false)
const collectionsPagination = reactive({
  page: 1,
  page_size: 10,
  total: 0,
  total_pages: 0
})

// 新增集合弹窗
const showCreateModal = ref(false)

// 加载向量数据库
const loadVectorDbs = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success) {
      // 过滤掉未启用的
      vectorDbs.value = res.data.items.filter(db => db.enable)
    }
  } catch (error: any) {
    toast.error('获取向量数据库失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingVectorDbs.value = false
  }
}

// 切换部署类型
const handleDeploymentTypeChange = () => {
  // 重置选择的数据库
  selectedVectorDb.value = null
  collections.value = []
  collectionsPagination.page = 1
  collectionsPagination.total = 0
  collectionsPagination.total_pages = 0
}

// 切换数据库
const handleVectorDbChange = () => {
  collectionsPagination.page = 1
  if (selectedVectorDb.value) {
    fetchCollections()
  } else {
    collections.value = []
    collectionsPagination.total = 0
    collectionsPagination.total_pages = 0
  }
}

// 获取集合列表
const fetchCollections = async () => {
  if (!selectedVectorDb.value) return

  loadingCollections.value = true
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      collectionsPagination.page,
      collectionsPagination.page_size
    )
    if (res.success) {
      collections.value = res.data.items
      Object.assign(collectionsPagination, res.data.pagination)
    }
  } catch (error: any) {
    const errorMsg = error.response?.data?.detail || error.message
    toast.error(errorMsg)
    collections.value = []
    collectionsPagination.total = 0
    collectionsPagination.total_pages = 0
  } finally {
    loadingCollections.value = false
  }
}

// 分页切换
const handlePageChange = (newPage: number) => {
  collectionsPagination.page = newPage
  fetchCollections()
}

// 集合创建成功回调
const handleCollectionCreated = () => {
  showCreateModal.value = false
  // 刷新列表
  fetchCollections()
}

// 状态样式
const getStatusClass = (status: string | null) => {
  if (!status) return 'bg-gray-100 text-gray-600'
  const s = status.toLowerCase()
  if (s === 'loaded' || s === 'running' || s === 'online') return 'bg-green-100 text-green-700'
  if (s === 'loading' || s === 'creating') return 'bg-yellow-100 text-yellow-700'
  if (s === 'error' || s === 'offline') return 'bg-red-100 text-red-700'
  return 'bg-blue-100 text-blue-700'
}

onMounted(() => {
  loadVectorDbs()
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
