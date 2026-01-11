<template>
  <div class="flex flex-col h-full">
    <!-- 页面顶部通栏 -->
    <div class="bg-gray-50 border-b border-gray-200 px-6 py-3 flex items-center justify-between">
      <div class="flex items-center gap-2 text-sm text-gray-600">
        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
        </svg>
        <span>资源管理</span>
        <svg class="w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
        </svg>
        <span class="font-medium text-gray-900">向量存储管理</span>
      </div>
      <button
        @click="router.push({ name: 'VectorStore' })"
        class="inline-flex items-center gap-2 px-4 py-2 text-sm font-semibold text-blue-700 bg-gradient-to-r from-blue-50 to-indigo-50 border border-blue-300 rounded-lg hover:from-blue-100 hover:to-indigo-100 hover:border-blue-400 hover:text-blue-800 transition-all shadow-sm"
      >
        向量存储
        <svg class="w-4 h-4 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
        </svg>
      </button>
    </div>

    <!-- 主内容区域 -->
    <div class="flex-1 overflow-y-auto p-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">向量存储列表</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理向量数据库中存储的向量数据</p>
        </div>
      </div>

      <!-- 向量数据库选择 - 横向布局 -->
      <div class="bg-gradient-to-r from-gray-50 to-blue-50/30 rounded-lg border border-gray-200 p-4 mb-4">
        <div class="flex items-end gap-4">
          <!-- 部署类型选择 -->
          <div class="w-48">
            <label class="block text-xs font-semibold text-indigo-700 mb-1.5 flex items-center gap-1.5">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z" />
              </svg>
              部署类型
            </label>
            <div class="relative">
              <select
                v-model="deploymentType"
                class="w-full px-4 py-2.5 pr-10 border-2 rounded-lg text-sm font-medium transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-1 appearance-none cursor-pointer"
                :class="deploymentType
                  ? 'border-indigo-300 bg-indigo-50/50 text-indigo-900 focus:ring-indigo-500 focus:border-indigo-500'
                  : 'border-gray-300 bg-white text-gray-600 focus:ring-indigo-400 focus:border-indigo-400'"
                @change="handleDeploymentTypeChange"
                :disabled="loadingVectorDbs"
              >
                <option :value="null">请选择部署类型</option>
                <option value="local">🏠 本地数据库</option>
                <option value="cloud">☁️ 云端数据库</option>
              </select>
              <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none">
                <svg class="w-4 h-4 transition-colors" :class="deploymentType ? 'text-indigo-600' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                </svg>
              </div>
            </div>
          </div>

          <!-- 数据库选择 -->
          <div class="w-80">
            <label class="block text-xs font-semibold text-blue-700 mb-1.5 flex items-center gap-1.5">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
              </svg>
              数据库实例
            </label>
            <div class="relative">
              <select
                v-model="selectedVectorDb"
                class="w-full px-4 py-2.5 pr-10 border-2 rounded-lg text-sm font-medium transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-1 disabled:cursor-not-allowed appearance-none cursor-pointer"
                :class="selectedVectorDb
                  ? 'border-blue-300 bg-blue-50/50 text-blue-900 focus:ring-blue-500 focus:border-blue-500'
                  : 'border-gray-300 bg-white text-gray-600 focus:ring-blue-400 focus:border-blue-400 disabled:bg-gray-100 disabled:text-gray-400'"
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
              <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none">
                <svg class="w-4 h-4 transition-colors" :class="[
                  selectedVectorDb ? 'text-blue-600' : 'text-gray-400',
                  (loadingVectorDbs || !deploymentType) && 'opacity-50'
                ]" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                </svg>
              </div>
            </div>
          </div>

          <!-- 集合选择 -->
          <div class="w-80">
            <label class="block text-xs font-semibold text-purple-700 mb-1.5 flex items-center gap-1.5">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
              </svg>
              选择集合
            </label>
            <div class="relative">
              <select
                v-model="selectedCollection"
                class="w-full px-4 py-2.5 pr-10 border-2 rounded-lg text-sm font-medium transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-1 disabled:cursor-not-allowed appearance-none cursor-pointer"
                :class="selectedCollection
                  ? 'border-purple-300 bg-purple-50/50 text-purple-900 focus:ring-purple-500 focus:border-purple-500'
                  : 'border-gray-300 bg-white text-gray-600 focus:ring-purple-400 focus:border-purple-400 disabled:bg-gray-100 disabled:text-gray-400'"
                @change="handleCollectionChange"
                :disabled="loadingCollections || !selectedVectorDb"
              >
                <option :value="null">{{ selectedVectorDb ? '请选择集合' : '请先选择数据库' }}</option>
                <option
                  v-for="col in collections"
                  :key="col.name"
                  :value="col.name"
                >
                  {{ col.name }} ({{ col.count?.toLocaleString() || 0 }} 条)
                </option>
              </select>
              <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none">
                <svg class="w-4 h-4 transition-colors" :class="[
                  selectedCollection ? 'text-purple-600' : 'text-gray-400',
                  (loadingCollections || !selectedVectorDb) && 'opacity-50'
                ]" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                </svg>
              </div>
            </div>
          </div>

          <!-- 刷新按钮 -->
          <button
            @click="loadVectorData"
            :disabled="loading || !selectedCollection"
            class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 gap-2 whitespace-nowrap"
          >
            <svg
              v-if="loading"
              class="animate-spin h-4 w-4"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <svg v-else class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            {{ loading ? '刷新中...' : '刷新列表' }}
          </button>
        </div>
      </div>

      <!-- 数据列表 -->
      <div v-if="!selectedCollection" class="text-center py-16 bg-gray-50 rounded-lg">
        <svg class="mx-auto h-16 w-16 text-gray-300 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
        </svg>
        <p class="text-gray-500 text-lg">请选择数据库和集合后查看向量数据</p>
      </div>

      <div v-else>
        <!-- 统计信息 -->
        <div class="flex items-center justify-between mb-4">
          <div>
            <h3 class="text-lg font-semibold text-gray-900">向量数据列表</h3>
            <p class="text-sm text-gray-500 mt-1">
              {{ selectedVectorDb.provider_display_name }} - {{ selectedVectorDb.vector_db_display_name }} - {{ selectedCollection }}
            </p>
          </div>
          <div class="flex items-center gap-2">
            <span class="text-sm text-gray-600">
              共 <span class="font-bold text-gray-900">{{ vectorDataPagination.total.toLocaleString() }}</span> 条数据
            </span>
          </div>
        </div>

        <!-- 表格 -->
        <div v-if="loading && vectorDataItems.length === 0" class="flex justify-center py-12">
          <svg class="animate-spin h-8 w-8 text-blue-600" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
        </div>

        <div v-else-if="vectorDataItems.length === 0" class="text-center py-16 bg-gray-50 rounded-lg">
          <svg class="mx-auto h-16 w-16 text-gray-300 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" />
          </svg>
          <p v-if="isDashVector" class="text-red-600 text-lg mb-2">
            DashVector 官方暂不支持分页查询功能
          </p>
          <p v-else class="text-gray-500 text-lg">暂无向量数据</p>
          <p v-if="isDashVector" class="text-sm text-gray-500 mt-2">
            请前往 <a href="https://dashvector.console.aliyun.com/" target="_blank" rel="noopener noreferrer" class="text-blue-600 hover:text-blue-700 underline">阿里云 DashVector 控制台</a> 查询数据
          </p>
        </div>

        <div v-else class="border border-gray-200 rounded-lg overflow-hidden">
          <div class="overflow-x-auto">
            <table class="min-w-full divide-y divide-gray-200">
              <thead class="bg-gray-50">
                <tr>
                  <th class="px-4 py-3 text-left">
                    <input type="checkbox" v-model="selectAll" @change="toggleSelectAll" class="rounded border-gray-300">
                  </th>
                  <th class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">ID</th>
                  <th class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">内容</th>
                  <th class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">向量</th>
                  <th class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">自定义字段</th>
                  <th class="px-4 py-3 text-right text-xs font-semibold text-gray-700 uppercase tracking-wider">操作</th>
                </tr>
              </thead>
              <tbody class="bg-white divide-y divide-gray-200">
                <tr v-for="item in vectorDataItems" :key="item.id" class="hover:bg-gray-50">
                  <td class="px-4 py-4">
                    <input type="checkbox" v-model="selectedIds" :value="item.id" class="rounded border-gray-300">
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="text-sm font-mono text-gray-900">{{ item.id }}</span>
                  </td>
                  <td class="px-4 py-4">
                    <div class="max-w-xs truncate text-sm text-gray-700" :title="item.content">
                      {{ item.content }}
                    </div>
                  </td>
                  <td class="px-4 py-4">
                    <div class="flex items-center gap-2">
                      <span class="text-sm font-mono text-gray-600" :title="`维度: ${item.vector?.length || 0}`">
                        {{ formatVector(item.vector) }}
                      </span>
                      <button
                        @click="copyVector(item.vector)"
                        class="text-gray-400 hover:text-gray-600 transition-colors"
                        title="复制向量"
                      >
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                        </svg>
                      </button>
                    </div>
                  </td>
                  <td class="px-4 py-4">
                    <div v-if="Object.keys(item.custom_fields || {}).length > 0" class="flex flex-wrap gap-1">
                      <span
                        v-for="(value, key) in item.custom_fields"
                        :key="key"
                        class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-purple-50 text-purple-700 border border-purple-200"
                      >
                        {{ key }}: {{ formatValue(value) }}
                      </span>
                    </div>
                    <span v-else class="text-sm text-gray-400">-</span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap text-right text-sm font-medium">
                    <button
                      @click="viewDetail(item)"
                      class="text-blue-600 hover:text-blue-900 mr-3"
                    >
                      详情
                    </button>
                    <button
                      @click="deleteItem(item.id)"
                      class="text-red-600 hover:text-red-900"
                    >
                      删除
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 批量操作栏 -->
        <div v-if="selectedIds.length > 0" class="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg flex items-center justify-between">
          <span class="text-sm text-red-700">已选择 {{ selectedIds.length }} 项</span>
          <button
            @click="batchDelete"
            class="px-4 py-2 bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-700 transition-colors"
          >
            批量删除
          </button>
        </div>

        <!-- 分页 -->
        <div v-if="vectorDataItems.length > 0" class="flex items-center justify-between mt-4 px-2">
          <div class="text-sm text-gray-600">
            显示第 <span class="font-semibold text-gray-900">{{ (vectorDataPagination.page - 1) * vectorDataPagination.page_size + 1 }}</span>
            至 <span class="font-semibold text-gray-900">{{ Math.min(vectorDataPagination.page * vectorDataPagination.page_size, vectorDataPagination.total || vectorDataItems.length) }}</span>
            条，共 <span class="font-semibold text-gray-900">{{ (vectorDataPagination.total || vectorDataItems.length).toLocaleString() }}</span> 条
          </div>
          <div class="flex items-center gap-2">
            <button
              class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              :disabled="vectorDataPagination.page === 1 || (vectorDataPagination.total_pages > 0 && vectorDataPagination.page >= vectorDataPagination.total_pages)"
              @click="handlePageChange(vectorDataPagination.page - 1)"
            >
              上一页
            </button>
            <span class="text-sm text-gray-600 px-2">
              第 <span class="font-semibold text-blue-600">{{ vectorDataPagination.page }}</span>
              <span v-if="vectorDataPagination.total_pages > 0">/ {{ vectorDataPagination.total_pages }} 页</span>
              <span v-else>页</span>
            </span>
            <button
              class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              :disabled="(vectorDataPagination.total_pages > 0 && vectorDataPagination.page >= vectorDataPagination.total_pages) || vectorDataItems.length < vectorDataPagination.page_size"
              @click="handlePageChange(vectorDataPagination.page + 1)"
            >
              下一页
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteDialog"
      :title="deleteDialogTitle"
      :message="deleteDialogMessage"
      :loading="deleting"
      @confirm="handleDeleteConfirm"
      @cancel="deleteTarget = null; selectedIdsForDelete = []"
    />

    <!-- 详情弹窗 -->
    <div v-if="showDetailModal" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50" @click.self="showDetailModal = false">
      <div class="bg-white rounded-lg shadow-xl max-w-3xl w-full mx-4 max-h-[90vh] overflow-y-auto">
        <div class="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
          <h3 class="text-lg font-semibold text-gray-900">向量数据详情</h3>
          <button @click="showDetailModal = false" class="text-gray-400 hover:text-gray-600">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div class="p-6" v-if="currentItem">
          <div class="space-y-4">
            <div>
              <label class="block text-xs font-semibold text-gray-500 uppercase">ID</label>
              <p class="text-sm text-gray-900 font-mono">{{ currentItem.id }}</p>
            </div>
            <div>
              <label class="block text-xs font-semibold text-gray-500 uppercase">内容</label>
              <p class="text-sm text-gray-900 whitespace-pre-wrap">{{ currentItem.content }}</p>
            </div>
            <div>
              <label class="block text-xs font-semibold text-gray-500 uppercase">向量维度</label>
              <p class="text-sm text-gray-900">{{ currentItem.vector?.length || 0 }}</p>
            </div>
            <div v-if="Object.keys(currentItem.custom_fields || {}).length > 0">
              <label class="block text-xs font-semibold text-gray-500 uppercase mb-2">自定义字段</label>
              <div class="grid grid-cols-2 gap-2">
                <div v-for="(value, key) in currentItem.custom_fields" :key="key" class="bg-gray-50 p-2 rounded">
                  <span class="text-xs text-gray-500">{{ key }}:</span>
                  <span class="text-sm text-gray-900 ml-2">{{ formatValue(value) }}</span>
                </div>
              </div>
            </div>
            <div v-if="Object.keys(currentItem.metadata || {}).length > 0">
              <label class="block text-xs font-semibold text-gray-500 uppercase mb-2">元数据</label>
              <div class="bg-gray-50 p-3 rounded max-h-40 overflow-y-auto">
                <pre class="text-xs text-gray-700">{{ JSON.stringify(currentItem.metadata, null, 2) }}</pre>
              </div>
            </div>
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
import { queryVectorData, deleteVectorData, type VectorData } from '@/services/vectorDataApi'
import { useToast } from '@/composables/useToast'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'

const toast = useToast()
const router = useRouter()

// 向量数据库相关
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)
const deploymentType = ref<'local' | 'cloud' | null>(null)

const filteredVectorDbs = computed(() => {
  if (!deploymentType.value) return []
  return vectorDbs.value.filter(db => {
    if (deploymentType.value === 'local') return db.is_local === true
    return db.is_local === false
  })
})

// 判断当前选择的向量数据库是否是 DashVector
const isDashVector = computed(() => {
  return selectedVectorDb.value?.vector_db_name?.toLowerCase() === 'dashvector'
})

// 集合相关
const collections = ref<CollectionInfo[]>([])
const selectedCollection = ref<string | null>(null)
const loadingCollections = ref(false)

// 向量数据相关
const vectorDataItems = ref<VectorData[]>([])
const loading = ref(false)
const vectorDataPagination = ref({
  page: 1,
  page_size: 10,
  total: 0,
  total_pages: 0
})

// 选择相关
const selectedIds = ref<number[]>([])
const selectAll = ref(false)

// 详情弹窗
const showDetailModal = ref(false)
const currentItem = ref<VectorData | null>(null)

// 删除确认弹窗
const showDeleteDialog = ref(false)
const deleteDialogTitle = ref('')
const deleteDialogMessage = ref('')
const deleting = ref(false)
const deleteTarget = ref<'single' | 'batch' | null>(null)
const selectedIdsForDelete = ref<number[]>([])

// 加载向量数据库
const loadVectorDbs = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success) {
      vectorDbs.value = res.data.items.filter(db => db.enable)
    }
  } catch (error: any) {
    toast.error('获取向量数据库失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingVectorDbs.value = false
  }
}

const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
  selectedCollection.value = null
  collections.value = []
  vectorDataItems.value = []
}

const handleVectorDbChange = async () => {
  selectedCollection.value = null
  collections.value = []
  vectorDataItems.value = []
  if (selectedVectorDb.value) {
    await loadCollections()
  }
}

const handleCollectionChange = () => {
  vectorDataItems.value = []
  vectorDataPagination.value.page = 1
  if (selectedCollection.value) {
    loadVectorData()
  }
}

// 加载集合列表
const loadCollections = async () => {
  if (!selectedVectorDb.value) return

  loadingCollections.value = true
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      1,
      100
    )
    if (res.success) {
      collections.value = res.data.items
    }
  } catch (error: any) {
    toast.error('获取集合列表失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingCollections.value = false
  }
}

// 加载向量数据
const loadVectorData = async () => {
  if (!selectedVectorDb.value || !selectedCollection.value) return

  loading.value = true
  try {
    const res = await queryVectorData(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      selectedCollection.value,
      vectorDataPagination.value.page,
      vectorDataPagination.value.page_size
    )
    if (res.success) {
      vectorDataItems.value = res.data.items || []
      vectorDataPagination.value = {
        ...vectorDataPagination.value,
        total: res.data.total || 0,
        page: res.data.page || 1,
        page_size: res.data.page_size || 10,
        total_pages: res.data.total_pages || 0
      }
    }
  } catch (error: any) {
    toast.error('查询向量数据失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loading.value = false
  }
}

const handlePageChange = (newPage: number) => {
  vectorDataPagination.value.page = newPage
  loadVectorData()
}

// 格式化值
const formatValue = (value: any): string => {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

// 格式化向量显示（只显示前几个值）
const formatVector = (vector: number[] | undefined): string => {
  if (!vector || !Array.isArray(vector) || vector.length === 0) {
    return '[]'
  }
  // 只显示前 5 个值
  const previewCount = 5
  const preview = vector.slice(0, previewCount).map(v => v.toFixed(4)).join(', ')
  if (vector.length > previewCount) {
    return `[${preview}, ...] (${vector.length}维)`
  }
  return `[${preview}]`
}

// 复制向量到剪贴板
const copyVector = async (vector: number[] | undefined) => {
  if (!vector || !Array.isArray(vector)) {
    toast.error('向量数据无效')
    return
  }
  try {
    await navigator.clipboard.writeText(JSON.stringify(vector))
    toast.success('向量已复制到剪贴板')
  } catch (error) {
    toast.error('复制失败，请重试')
  }
}

// 全选/取消全选
const toggleSelectAll = () => {
  if (selectAll.value) {
    selectedIds.value = vectorDataItems.value.map(item => item.id)
  } else {
    selectedIds.value = []
  }
}

// 查看详情
const viewDetail = (item: VectorData) => {
  currentItem.value = item
  showDetailModal.value = true
}

// 删除单个 - 显示确认弹窗
const deleteItem = (id: number) => {
  deleteTarget.value = 'single'
  selectedIdsForDelete.value = [id]
  deleteDialogTitle.value = `删除向量数据 #${id}`
  deleteDialogMessage.value = '确定要删除这条向量数据吗？此操作不可恢复。'
  showDeleteDialog.value = true
}

// 批量删除 - 显示确认弹窗
const batchDelete = () => {
  if (selectedIds.value.length === 0) return

  deleteTarget.value = 'batch'
  selectedIdsForDelete.value = [...selectedIds.value]
  deleteDialogTitle.value = `批量删除向量数据`
  deleteDialogMessage.value = `确定要删除选中的 ${selectedIds.value.length} 条向量数据吗？此操作不可恢复。`
  showDeleteDialog.value = true
}

// 删除确认回调
const handleDeleteConfirm = async () => {
  if (!selectedVectorDb.value || !selectedCollection.value) return
  if (selectedIdsForDelete.value.length === 0) return

  deleting.value = true
  try {
    const res = await deleteVectorData(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      selectedCollection.value,
      selectedIdsForDelete.value
    )
    if (res.success) {
      toast.success(res.message)
      // 清空选择
      selectedIds.value = []
      selectAll.value = false
      selectedIdsForDelete.value = []
      // 刷新列表
      loadVectorData()
    }
  } catch (error: any) {
    toast.error('删除失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    deleting.value = false
    showDeleteDialog.value = false
    deleteTarget.value = null
  }
}

onMounted(() => {
  loadVectorDbs()
})
</script>
