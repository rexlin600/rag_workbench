<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">集合资源管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理向量数据库中的集合资源</p>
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

          <!-- 刷新按钮 -->
          <button
            @click="loadCollections"
            :disabled="loading || !selectedVectorDb"
            class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 gap-2 whitespace-nowrap"
          >
            <svg
              v-if="loading"
              class="animate-spin h-4 w-4"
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
            <svg
              v-else
              class="h-4 w-4"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
              />
            </svg>
            刷新列表
          </button>
        </div>
      </div>

      <!-- 集合列表表格 - 始终显示表头 -->
      <div class="rounded-md border border-gray-200 overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">集合名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">描述</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">向量维度</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">度量方式</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">数据类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">向量数量</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">运行状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="!selectedVectorDb" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  请选择向量数据库
                </td>
              </tr>
              <tr v-else-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="collections.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="col in collections"
                :key="col.name"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50"
              >
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ col.name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">
                  <span class="truncate max-w-xs block" :title="col.description || ''">
                    {{ col.description || '-' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                    {{ col.dimension }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-800">
                    {{ col.metric_type || '-' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                    {{ col.vector_type || 'FLOAT' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ col.count !== null ? col.count.toLocaleString() : '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span :class="getStatusClass(col.status)" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium">
                    {{ col.status || '-' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openDetail(col.name)"
                      :disabled="loadingDetail"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      详情
                    </button>
                    <button
                      @click="confirmDelete(col)"
                      :disabled="deletingIds.includes(col.name)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      <svg
                        v-if="deletingIds.includes(col.name)"
                        class="animate-spin h-4 w-4 mr-1"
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
                      删除
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 分页 -->
      <div
        v-if="pagination && pagination.total_pages > 0"
        class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4"
      >
        <div class="text-sm text-gray-700">
          显示第 {{ (pagination.page - 1) * pagination.page_size + 1 }} 到
          {{ Math.min(pagination.page * pagination.page_size, pagination.total) }}
          条，共 {{ pagination.total }} 条
        </div>
        <div class="flex items-center gap-2">
          <button
            @click="changePage(pagination.page - 1)"
            :disabled="pagination.page <= 1 || loading"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages || loading"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 详情弹窗 -->
    <div
      v-if="showDetailModal && collectionDetail"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
      @click.self="closeDetailModal"
    >
      <div class="bg-white rounded-lg shadow-xl max-w-4xl w-full mx-4 max-h-[90vh] flex flex-col" @click.stop>
        <!-- 弹窗头部 -->
        <div class="flex items-center justify-between p-4 border-b border-gray-200">
          <div>
            <h3 class="text-lg font-semibold text-gray-900">集合详情</h3>
            <p class="text-sm text-gray-500 mt-1">集合名称: {{ collectionDetail.name }}</p>
          </div>
          <button class="p-1 text-gray-400 hover:text-gray-600 transition-colors" @click="closeDetailModal">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <!-- 弹窗内容 -->
        <div class="flex-1 overflow-y-auto p-6 space-y-6">
          <!-- 基本信息 -->
          <div class="bg-gradient-to-br from-blue-50 to-indigo-50 border border-blue-200 rounded-xl p-5 space-y-3">
            <h4 class="text-base font-bold text-gray-900 flex items-center gap-2">
              <svg class="w-5 h-5 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              基本信息
            </h4>
            <div class="grid grid-cols-2 gap-4">
              <div class="bg-white/70 rounded-lg p-3 border border-blue-100">
                <p class="text-xs text-gray-600 mb-1">集合名称</p>
                <p class="text-sm font-semibold text-gray-900">{{ collectionDetail.name }}</p>
              </div>
              <div class="bg-white/70 rounded-lg p-3 border border-blue-100">
                <p class="text-xs text-gray-600 mb-1">运行状态</p>
                <span :class="getStatusClass(collectionDetail.status)" class="text-xs font-medium px-2.5 py-1 rounded-full inline-block">
                  {{ collectionDetail.status || '-' }}
                </span>
              </div>
              <div class="bg-white/70 rounded-lg p-3 border border-blue-100">
                <p class="text-xs text-gray-600 mb-1">向量维度</p>
                <p class="text-sm font-semibold text-gray-900 font-mono">{{ collectionDetail.dimension }}</p>
              </div>
              <div class="bg-white/70 rounded-lg p-3 border border-blue-100">
                <p class="text-xs text-gray-600 mb-1">度量方式</p>
                <p class="text-sm font-semibold text-gray-900 font-mono uppercase">{{ collectionDetail.metric_type || '-' }}</p>
              </div>
              <div class="bg-white/70 rounded-lg p-3 border border-blue-100">
                <p class="text-xs text-gray-600 mb-1">向量数据类型</p>
                <p class="text-sm font-semibold text-gray-900 font-mono uppercase">{{ collectionDetail.vector_type || 'FLOAT' }}</p>
              </div>
              <div class="bg-white/70 rounded-lg p-3 border border-blue-100">
                <p class="text-xs text-gray-600 mb-1">向量数量</p>
                <p class="text-sm font-semibold text-gray-900 font-mono">{{ collectionDetail.count !== null ? collectionDetail.count.toLocaleString() : '-' }}</p>
              </div>
              <div class="bg-white/70 rounded-lg p-3 border border-blue-100 col-span-2">
                <p class="text-xs text-gray-600 mb-1">创建时间</p>
                <p class="text-sm font-semibold text-gray-900">{{ collectionDetail.created_at || '-' }}</p>
              </div>
            </div>
          </div>

          <!-- 描述信息 -->
          <div v-if="collectionDetail.description" class="bg-gradient-to-br from-green-50 to-emerald-50 border border-green-200 rounded-xl p-5 space-y-3">
            <h4 class="text-base font-bold text-gray-900 flex items-center gap-2">
              <svg class="w-5 h-5 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              描述信息
            </h4>
            <div class="bg-white/70 rounded-lg p-3 border border-green-100">
              <p class="text-sm text-gray-700 whitespace-pre-wrap">{{ collectionDetail.description }}</p>
            </div>
          </div>

          <!-- Schema 信息 -->
          <div v-if="collectionDetail.fields_schema && Object.keys(collectionDetail.fields_schema).length > 0" class="bg-gradient-to-br from-purple-50 to-pink-50 border border-purple-200 rounded-xl p-5 space-y-3">
            <h4 class="text-base font-bold text-gray-900 flex items-center gap-2">
              <svg class="w-5 h-5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
              </svg>
              Schema 定义
            </h4>
            <div class="bg-white/70 rounded-lg border border-purple-100 overflow-hidden">
              <table class="min-w-full divide-y divide-purple-100">
                <thead class="bg-purple-100/50">
                  <tr>
                    <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">字段名称</th>
                    <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">数据类型</th>
                  </tr>
                </thead>
                <tbody class="bg-white/50 divide-y divide-purple-100">
                  <tr v-for="(type, name) in collectionDetail.fields_schema" :key="name">
                    <td class="px-4 py-3 whitespace-nowrap text-sm font-medium text-gray-900">{{ name }}</td>
                    <td class="px-4 py-3 whitespace-nowrap text-sm text-gray-600 font-mono">{{ type }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- 参数信息 -->
          <div v-if="collectionDetail.parameters && Object.keys(collectionDetail.parameters).length > 0" class="bg-gradient-to-br from-orange-50 to-amber-50 border border-orange-200 rounded-xl p-5 space-y-3">
            <h4 class="text-base font-bold text-gray-900 flex items-center gap-2">
              <svg class="w-5 h-5 text-orange-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
              </svg>
              参数配置
            </h4>
            <div class="bg-white/70 rounded-lg p-3 border border-orange-100">
              <pre class="text-sm font-mono whitespace-pre-wrap break-words text-gray-800">{{ JSON.stringify(collectionDetail.parameters, null, 2) }}</pre>
            </div>
          </div>
        </div>

        <!-- 弹窗底部 -->
        <div class="flex items-center justify-end gap-3 p-4 border-t border-gray-200">
          <button
            class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            @click="closeDetailModal"
          >
            关闭
          </button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteDialog"
      :title="deleteTarget?.name || ''"
      message="确定要删除该集合吗？此操作不可恢复，集合中的所有数据将被永久删除。"
      :loading="deletingIds.includes(deleteTarget?.name || '')"
      @confirm="handleDeleteConfirm"
      @cancel="deleteTarget = null"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { getVectorDatabases, type VectorDatabase } from '@/api/vectorDatabaseApi'
import { listCollections, getCollection, deleteCollection, type CollectionInfo } from '@/api/collectionApi'
import { useToast } from '@/composables/useToast'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'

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

// 列表状态
const collections = ref<CollectionInfo[]>([])
const loading = ref(false)
const loadingDetail = ref(false)
const deletingIds = ref<string[]>([])
const showDeleteDialog = ref(false)
const deleteTarget = ref<CollectionInfo | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)
const pagination = ref({
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 0,
})

// 详情弹窗状态
const showDetailModal = ref(false)
const collectionDetail = ref<CollectionInfo | null>(null)

// 获取提供商颜色类
const getStatusClass = (status: string | null): string => {
  if (!status) return 'bg-gray-100 text-gray-600'
  const s = status.toLowerCase()
  if (s === 'loaded' || s === 'running' || s === 'online') return 'bg-green-100 text-green-700'
  if (s === 'loading' || s === 'creating') return 'bg-yellow-100 text-yellow-700'
  if (s === 'error' || s === 'offline') return 'bg-red-100 text-red-700'
  return 'bg-blue-100 text-blue-700'
}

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

// 切换部署类型
const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
  collections.value = []
  pagination.value = {
    page: 1,
    page_size: 20,
    total: 0,
    total_pages: 0,
  }
}

// 切换数据库
const handleVectorDbChange = () => {
  currentPage.value = 1
  if (selectedVectorDb.value) {
    loadCollections()
  } else {
    collections.value = []
    pagination.value = {
      page: 1,
      page_size: 20,
      total: 0,
      total_pages: 0,
    }
  }
}

// 加载列表
const loadCollections = async () => {
  if (!selectedVectorDb.value) return

  loading.value = true
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      currentPage.value,
      pageSize.value
    )
    if (res.success && res.data) {
      collections.value = res.data.items
      pagination.value = res.data.pagination
    } else {
      toast.error(res.message || '加载集合列表失败')
    }
  } catch (error: any) {
    console.error('加载集合列表失败:', error)
    toast.error(error.response?.data?.detail || '加载集合列表失败')
    collections.value = []
    pagination.value = {
      page: 1,
      page_size: 20,
      total: 0,
      total_pages: 0,
    }
  } finally {
    loading.value = false
  }
}

const changePage = (page: number) => {
  currentPage.value = page
  loadCollections()
}

// 查看详情
const openDetail = async (name: string) => {
  if (!selectedVectorDb.value) return

  loadingDetail.value = true
  try {
    const res = await getCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      name
    )
    if (res.success && res.data) {
      collectionDetail.value = res.data
      showDetailModal.value = true
    } else {
      toast.error(res.message || '获取集合详情失败')
    }
  } catch (error: any) {
    console.error('获取集合详情失败:', error)
    toast.error(error.response?.data?.detail || '获取集合详情失败')
  } finally {
    loadingDetail.value = false
  }
}

// 关闭详情
const closeDetailModal = () => {
  showDetailModal.value = false
  collectionDetail.value = null
}

// 确认删除
const confirmDelete = (col: CollectionInfo) => {
  deleteTarget.value = col
  showDeleteDialog.value = true
}

// 删除确认回调
const handleDeleteConfirm = async () => {
  if (!deleteTarget.value || !selectedVectorDb.value) return
  await handleDelete(deleteTarget.value.name)
}

// 删除集合
const handleDelete = async (name: string) => {
  if (!selectedVectorDb.value) return

  deletingIds.value.push(name)
  try {
    const res = await deleteCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      name
    )
    if (res.success) {
      toast.success('删除成功')
      loadCollections()
      showDeleteDialog.value = false
      deleteTarget.value = null
    } else {
      toast.error(res.message || '删除失败')
    }
  } catch (error: any) {
    console.error('删除集合失败:', error)
    toast.error(error.response?.data?.detail || '删除集合失败')
  } finally {
    deletingIds.value = deletingIds.value.filter((id) => id !== name)
  }
}

// 初始化
onMounted(() => {
  loadVectorDbs()
})
</script>
