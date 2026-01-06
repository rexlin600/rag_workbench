<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (26%) -->
    <div class="w-[26%] bg-gradient-to-br from-gray-50 to-gray-100 rounded-xl shadow-lg border border-gray-200 p-4 space-y-3 overflow-y-auto">
      <div class="flex items-center gap-3 pb-3 border-b border-gray-200 mb-3">
        <div class="p-2 bg-indigo-100 rounded-lg">
          <svg
            class="h-6 w-6 text-indigo-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"
            />
          </svg>
        </div>
        <h2 class="text-2xl font-bold bg-gradient-to-r from-gray-900 to-gray-700 bg-clip-text text-transparent">
          集合管理
        </h2>
      </div>

      <!-- 向量数据库选择 -->
      <div class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-blue-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4"
            />
          </svg>
          选择向量数据库
        </label>

        <!-- 部署类型选择 -->
        <div class="relative">
          <label class="block text-xs font-medium text-gray-600 mb-1.5">部署类型</label>
          <select
            v-model="deploymentType"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleDeploymentTypeChange"
            :disabled="loadingVectorDbs"
          >
            <option :value="null">请选择部署类型</option>
            <option value="local">本地数据库</option>
            <option value="cloud">云端数据库</option>
          </select>
          <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none mt-6">
            <svg class="h-5 w-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </div>
        </div>

        <!-- 数据库选择 -->
        <div class="relative">
          <label class="block text-xs font-medium text-gray-600 mb-1.5">数据库实例</label>
          <select
            v-model="selectedVectorDb"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm disabled:bg-gray-50 disabled:text-gray-400 disabled:cursor-not-allowed"
            @change="handleVectorDbChange"
            :disabled="loadingVectorDbs || !deploymentType"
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
          <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none mt-6">
            <svg v-if="loadingVectorDbs" class="animate-spin h-5 w-5 text-gray-400" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <svg v-else class="h-5 w-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </div>
        </div>
      </div>

      <!-- 新增集合按钮 -->
      <div v-if="selectedVectorDb" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4">
        <button
          class="w-full px-6 py-3 bg-gradient-to-r from-indigo-600 to-indigo-700 text-white rounded-lg font-semibold shadow-lg hover:from-indigo-700 hover:to-indigo-800 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 transition-all duration-200 transform hover:scale-[1.02] active:scale-[0.98]"
          @click="showCreateModal = true"
        >
          <span class="flex items-center justify-center gap-2">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
            </svg>
            新增集合
          </span>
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
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'
import { useToast } from '@/composables/useToast'
import CreateCollectionWizard from '@/components/collection/CreateCollectionWizard.vue'

const toast = useToast()

// 向量数据库列表
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// 部署类型选择
const deploymentType = ref<'local' | 'cloud' | null>(null)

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
