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
        <span class="font-medium text-gray-900">加载文档管理</span>
      </div>
      <button
        @click="router.push({ name: 'DocumentLoad' })"
        class="inline-flex items-center gap-2 px-4 py-2 text-sm font-semibold text-blue-700 bg-gradient-to-r from-blue-50 to-indigo-50 border border-blue-300 rounded-lg hover:from-blue-100 hover:to-indigo-100 hover:border-blue-400 hover:text-blue-800 transition-all shadow-sm"
      >
        文档加载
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
          <h2 class="text-xl font-bold text-gray-900">加载文档列表</h2>
          <p class="text-gray-600 text-sm mt-0.5">查看和管理已加载的文档</p>
        </div>
        <button
          @click="loadDocuments"
          :disabled="loading"
          class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9 gap-2"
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
          刷新
        </button>
      </div>

      <!-- 表格 -->
      <div class="rounded-md border border-gray-200 overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  ID
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  文件名
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  文件类型
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  文件大小
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  加载器
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  加载耗时
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  元数据
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  文件大小
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  操作
                </th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="9" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="documents.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="9" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="doc in documents"
                :key="doc.doc_id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  <div class="flex items-center gap-2">
                    <span>{{ formatId(doc.id, expandedIds.has(`${doc.doc_id}_id`)) }}</span>
                    <button
                      @click="toggleIdVisibility(`${doc.doc_id}_id`)"
                      class="p-1 text-gray-400 hover:text-gray-600 transition-colors rounded-md hover:bg-gray-100"
                      :title="expandedIds.has(`${doc.doc_id}_id`) ? '隐藏完整ID' : '显示完整ID'"
                    >
                      <Eye v-if="!expandedIds.has(`${doc.doc_id}_id`)" class="w-4 h-4" />
                      <EyeOff v-else class="w-4 h-4" />
                    </button>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ doc.doc_name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.doc_category || '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.doc_size ? formatFileSize(doc.doc_size) : '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                    {{ doc.loading_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.loading_duration }}秒
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  <div class="flex items-center gap-2">
                    <span class="font-mono">**</span>
                    <button
                      @click="viewMetadata(doc)"
                      class="p-1 text-gray-400 hover:text-gray-600 transition-colors rounded-md hover:bg-gray-100"
                      title="查看元数据"
                    >
                      <Eye class="w-4 h-4" />
                    </button>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.result_file_size ? formatFileSize(doc.result_file_size) : '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="viewDocumentDetail(doc.doc_id)"
                      :disabled="loadingDetail"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      详情
                    </button>
                    <button
                      @click="confirmDelete(doc)"
                      :disabled="deletingIds.includes(doc.doc_id)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      <svg
                        v-if="deletingIds.includes(doc.doc_id)"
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
            :disabled="pagination.page <= 1"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 元数据查看弹窗 -->
    <div
      v-if="showMetadataModal && currentMetadata"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
      @click.self="closeMetadataModal"
    >
      <div class="bg-white rounded-lg shadow-xl max-w-2xl w-full mx-4 max-h-[80vh] flex flex-col" @click.stop>
        <div class="flex items-center justify-between p-4 border-b border-gray-200">
          <h3 class="text-lg font-semibold text-gray-900">元数据信息</h3>
          <button class="p-1 text-gray-400 hover:text-gray-600 transition-colors" @click="closeMetadataModal">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div class="flex-1 overflow-y-auto p-6 bg-gray-50">
          <pre class="text-sm font-mono whitespace-pre-wrap break-words bg-white p-4 rounded-lg border border-gray-200 text-gray-800" v-html="safeSyntaxHighlightJson(currentMetadata)"></pre>
        </div>
        <div class="flex items-center justify-end gap-3 p-4 border-t border-gray-200 bg-white rounded-b-lg">
          <button
            class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            @click="closeMetadataModal"
          >
            关闭
          </button>
        </div>
      </div>
    </div>

    <!-- 详情弹窗 -->
    <div
      v-if="showDetailModal && documentDetail"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
      @click.self="closeDetailModal"
    >
      <div
        class="bg-white rounded-lg shadow-xl max-w-6xl w-full mx-4 max-h-[90vh] flex flex-col"
        @click.stop
      >
        <!-- 弹窗头部 -->
        <div class="flex items-center justify-between p-4 border-b border-gray-200">
          <div>
            <h3 class="text-lg font-semibold text-gray-900">加载文档详情</h3>
            <p class="text-sm text-gray-500 mt-1">文件: {{ documentDetail.metadata.doc_name }}</p>
          </div>
          <button class="p-1 text-gray-400 hover:text-gray-600 transition-colors" @click="closeDetailModal">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <!-- 弹窗内容 -->
        <div class="flex-1 overflow-y-auto p-6 space-y-6">
          <!-- 文档内容 -->
          <div v-if="paginatedDetailDocuments && paginatedDetailDocuments.length > 0" class="space-y-4">
            <div class="grid grid-cols-2 gap-3">
              <div
                v-for="(doc, index) in paginatedDetailDocuments"
                :key="index"
                class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-4 hover:shadow-md transition-shadow relative group"
              >
                <!-- 顶部：文档编号、徽章和眼睛图标 -->
                <div class="flex items-center justify-between mb-3">
                  <div class="flex items-center gap-2">
                    <span class="text-sm font-semibold text-gray-900">
                      #{{ getDetailDocumentNumber(index) }}
                    </span>
                    <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                      文件大小 {{ formatFileSize((doc as LoadedDocumentListItem).doc_size || 0) }}
                    </span>
                    <span class="text-xs px-2 py-0.5 rounded-full bg-gray-50 text-gray-700 border border-gray-100">
                      ID: {{ (doc as LoadedDocumentListItem).doc_id }}
                    </span>
                  </div>
                  <button
                    @click="toggleDocumentMetadata(index)"
                    class="p-1.5 text-gray-400 hover:text-gray-600 transition-colors rounded-md hover:bg-gray-100"
                    :title="isDocumentMetadataExpanded(index) ? '隐藏元数据' : '显示元数据'"
                  >
                    <Eye v-if="!isDocumentMetadataExpanded(index)" class="w-4 h-4" />
                    <EyeOff v-else class="w-4 h-4" />
                  </button>
                </div>

                <!-- 元数据信息（点击眼睛图标后显示，默认折叠） -->
                <div v-if="isDocumentMetadataExpanded(index)" class="mb-3">
                  <details class="bg-gray-50 border border-gray-200 rounded-lg">
                    <summary class="cursor-pointer p-3 text-xs font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-100 select-none">
                      元数据信息
                    </summary>
                    <div class="p-3 pt-0 space-y-2 text-xs max-h-64 overflow-y-auto">
                      <div
                        v-for="(value, key) in getDocumentMetadata(doc)"
                        :key="key"
                        class="flex items-start gap-2"
                      >
                        <span class="font-semibold text-gray-600 min-w-[120px]">{{ key }}:</span>
                        <span class="text-gray-900 break-words flex-1">
                          <span v-if="typeof value === 'object' && value !== null" class="font-mono whitespace-pre-wrap">
                            {{ JSON.stringify(value, null, 2) }}
                          </span>
                          <span v-else class="font-mono">{{ value }}</span>
                        </span>
                      </div>
                    </div>
                  </details>
                </div>

                <!-- 内容区域 -->
                <div>
                  <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words leading-relaxed max-h-48 overflow-y-auto bg-white/70 rounded-lg border border-gray-100 p-3">{{ (doc as LoadedDocumentListItem).doc_name }}</pre>
                </div>
              </div>
            </div>

            <!-- 分页控制 -->
            <div
              v-if="detailDocumentTotal > detailDocumentPageSize"
              class="flex items-center justify-center gap-2 pt-4"
            >
              <button
                class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="detailDocumentCurrentPage === 1"
                @click="changeDetailDocumentPage(detailDocumentCurrentPage - 1)"
              >
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
                </svg>
              </button>
              <span class="text-sm text-gray-700">
                第 {{ detailDocumentCurrentPage }} / {{ detailDocumentTotalPages }} 页
              </span>
              <button
                class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="detailDocumentCurrentPage >= detailDocumentTotalPages"
                @click="changeDetailDocumentPage(detailDocumentCurrentPage + 1)"
              >
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                </svg>
              </button>
              <select
                v-model="detailDocumentPageSize"
                class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
                @change="changeDetailDocumentPage(1)"
              >
                <option :value="5">5条/页</option>
                <option :value="10">10条/页</option>
                <option :value="20">20条/页</option>
              </select>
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
      :title="deleteTarget?.doc_name || ''"
      message="确定要删除该文档吗？此操作不可恢复。"
      :loading="deletingIds.includes(deleteTarget?.doc_id || '')"
      @confirm="handleDeleteConfirm"
      @cancel="deleteTarget = null"
    />
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  deleteLoadedDocument,
  getLoadedDocumentDetail,
  getLoadedDocuments,
  type LoadedDocumentDetail,
  type LoadedDocumentListItem,
} from '@/services/loadedDocumentApi'
import type { ApiError } from '@/types/api'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import { useToast } from '@/composables/useToast'
import { formatFileSize, syntaxHighlightJson } from '@/utils/formatters'
import { Eye, EyeOff } from 'lucide-vue-next'
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

const toast = useToast()
const router = useRouter()

// 元数据查看
const showMetadataModal = ref(false)
const currentMetadata = ref<unknown>(null)

const viewMetadata = (doc: LoadedDocumentListItem) => {
  currentMetadata.value = doc
  showMetadataModal.value = true
}

const closeMetadataModal = () => {
  showMetadataModal.value = false
  currentMetadata.value = null
}

// ID 展开状态（存储已展开的ID键）
const expandedIds = ref<Set<string>>(new Set())

// 格式化ID显示（前4位 + 4个* + 后6位）
const formatId = (id: string, isExpanded: boolean): string => {
  if (!id) return '-'
  if (isExpanded || id.length <= 10) return id
  if (id.length < 10) return id
  return `${id.substring(0, 4)}****${id.substring(id.length - 6)}`
}

// 切换ID可见性
const toggleIdVisibility = (key: string) => {
  if (expandedIds.value.has(key)) {
    expandedIds.value.delete(key)
  } else {
    expandedIds.value.add(key)
  }
}

// 文档列表
const documents = ref<LoadedDocumentListItem[]>([])
const loading = ref(false)
const loadingDetail = ref(false)

// 分页
const currentPage = ref(1)
const pageSize = ref(10)
const pagination = ref({
  page: 1,
  page_size: 10,
  total: 0,
  total_pages: 0,
})

// 详情弹窗
const showDetailModal = ref(false)
const documentDetail = ref<LoadedDocumentDetail | null>(null)

// 详情文档分页
const detailDocumentCurrentPage = ref(1)
const detailDocumentPageSize = ref(10)
const detailDocumentTotalPages = ref(1)
const detailDocumentTotal = ref(0)

// 详情文档列表（从后端分页获取或流式获取）
const paginatedDetailDocuments = ref<unknown[]>([])

// 文档元数据展开状态（使用 Set 存储展开的文档索引）
const expandedDocumentMetadata = ref<Set<number>>(new Set())

// 获取详情文档编号（考虑分页）
const getDetailDocumentNumber = (index: number) => {
  return (detailDocumentCurrentPage.value - 1) * detailDocumentPageSize.value + index + 1
}

// 切换文档元数据展开状态
const toggleDocumentMetadata = (index: number) => {
  const globalIndex = (detailDocumentCurrentPage.value - 1) * detailDocumentPageSize.value + index
  if (expandedDocumentMetadata.value.has(globalIndex)) {
    expandedDocumentMetadata.value.delete(globalIndex)
  } else {
    expandedDocumentMetadata.value.add(globalIndex)
  }
}

// 检查文档元数据是否展开
const isDocumentMetadataExpanded = (index: number): boolean => {
  const globalIndex = (detailDocumentCurrentPage.value - 1) * detailDocumentPageSize.value + index
  return expandedDocumentMetadata.value.has(globalIndex)
}

// 获取文档元数据（包括基本信息和metadata字段）
const getDocumentMetadata = (doc: unknown): Record<string, unknown> => {
  const metadata: Record<string, unknown> = {
    doc_id: (doc as LoadedDocumentListItem).doc_id,
    doc_name: (doc as LoadedDocumentListItem).doc_name,
    doc_size: (doc as LoadedDocumentListItem).doc_size,
    timestamp: (doc as LoadedDocumentListItem).timestamp,
    loading_code: (doc as LoadedDocumentListItem).loading_code,
    loading_name: (doc as LoadedDocumentListItem).loading_name,
    loading_duration: (doc as LoadedDocumentListItem).loading_duration,
  }

  return metadata
}

// 安全的 JSON 语法高亮（防止大对象导致卡顿）
const MAX_JSON_LENGTH = 10000  // 最大处理的 JSON 长度

const safeSyntaxHighlightJson = (data: unknown): string => {
  if (!data) return ''

  try {
    const jsonStr = typeof data === 'string' ? data : JSON.stringify(data, null, 2)

    // 如果 JSON 字符串太长，直接返回纯文本（不进行语法高亮）
    if (jsonStr.length > MAX_JSON_LENGTH) {
      return jsonStr + `\n\n... (JSON 过长，已省略语法高亮，共 ${jsonStr.length.toLocaleString()} 字符) ...`
    }

    // 否则进行语法高亮
    return syntaxHighlightJson(data)
  } catch (_e) {
    return String(data)
  }
}

// 切换详情文档分页
const changeDetailDocumentPage = (page: number) => {
  if (page >= 1 && page <= detailDocumentTotalPages.value) {
    detailDocumentCurrentPage.value = page
  }
}

// 删除
const deletingIds = ref<string[]>([])
const showDeleteDialog = ref(false)
const deleteTarget = ref<LoadedDocumentListItem | null>(null)

// 加载文档列表
const loadDocuments = async () => {
  loading.value = true
  try {
    const response = await getLoadedDocuments(currentPage.value, pageSize.value)
    if (response.success && response.data) {
      documents.value = response.data.items
      pagination.value = response.data.pagination
    } else {
      toast.error('加载文档列表失败')
    }
  } catch (error: unknown) {
    const apiError = error as ApiError
    toast.error(apiError.response?.data?.detail || apiError.message || '加载文档列表失败')
  } finally {
    loading.value = false
  }
}

// 加载详情文档数据（支持分页）
const loadDetailDocuments = async (fileId: string, page: number = 1) => {
  loadingDetail.value = true
  try {
    const response = await getLoadedDocumentDetail(fileId, page, detailDocumentPageSize.value)
    if (response.success && response.data) {
      // 更新 metadata（只在第一次加载时）
      if (!documentDetail.value || documentDetail.value.metadata.doc_id !== fileId) {
        documentDetail.value = {
          metadata: response.data.metadata,
          documents: [], // 不再存储所有文档，只存储当前页
        }
      }
      
      // 更新当前页的文档数据
      paginatedDetailDocuments.value = response.data.documents || []
      
      // 更新总数和总页数（从 API 返回的分页信息中获取）
      if (response.pagination) {
        detailDocumentTotal.value = response.pagination.total
        detailDocumentTotalPages.value = response.pagination.total_pages
      } else {
        // 如果没有分页信息，使用当前页的文档数量作为估算
        detailDocumentTotal.value = response.data.documents?.length || 0
        detailDocumentTotalPages.value = Math.max(1, Math.ceil(
          detailDocumentTotal.value / detailDocumentPageSize.value
        ))
      }
    } else {
      toast.error('加载文档详情失败')
    }
  } catch (error: unknown) {
    const apiError = error as ApiError
    toast.error(apiError.response?.data?.detail || apiError.message || '加载文档详情失败')
  } finally {
    loadingDetail.value = false
  }
}

// 查看文档详情
const viewDocumentDetail = async (fileId: string) => {
  // 重置状态
  detailDocumentCurrentPage.value = 1
  paginatedDetailDocuments.value = []
  loadingDetail.value = true

  try {
    // 使用普通 API
    const response = await getLoadedDocumentDetail(fileId, 1, detailDocumentPageSize.value)
    if (response.success && response.data) {
      documentDetail.value = response.data
      paginatedDetailDocuments.value = response.data.documents || []

      // 更新总数和总页数
      if (response.pagination) {
        detailDocumentTotal.value = response.pagination.total
        detailDocumentTotalPages.value = response.pagination.total_pages
      } else {
        detailDocumentTotal.value = response.data.documents?.length || 0
        detailDocumentTotalPages.value = Math.max(1, Math.ceil(
          detailDocumentTotal.value / detailDocumentPageSize.value
        ))
      }

      showDetailModal.value = true
    } else {
      toast.error('加载文档详情失败')
    }
  } catch (error: unknown) {
    toast.error(error instanceof Error ? error.message : '加载文档详情失败')
  } finally {
    loadingDetail.value = false
  }
}

// 重置详情状态
const resetDetailState = () => {
  documentDetail.value = null
  detailDocumentCurrentPage.value = 1
  paginatedDetailDocuments.value = []
}

// 监听详情分页变化
watch([detailDocumentCurrentPage, detailDocumentPageSize], ([newPage]) => {
  if (documentDetail.value && showDetailModal.value) {
    loadDetailDocuments(documentDetail.value.metadata.doc_id, newPage)
  }
})

// 关闭详情弹窗
const closeDetailModal = () => {
  showDetailModal.value = false
  resetDetailState()
  // 重置元数据展开状态
  expandedDocumentMetadata.value.clear()
}

// 确认删除
const confirmDelete = (doc: LoadedDocumentListItem) => {
  deleteTarget.value = doc
  showDeleteDialog.value = true
}

// 删除确认回调
const handleDeleteConfirm = async () => {
  if (!deleteTarget.value) return
  await handleDelete(deleteTarget.value.doc_id)
}

// 删除文档
const handleDelete = async (fileId: string) => {
  deletingIds.value.push(fileId)
  try {
    const response = await deleteLoadedDocument(fileId)
    if (response.success) {
      toast.success('删除成功')
      // 重新加载列表
      await loadDocuments()
      // 关闭弹窗
      showDeleteDialog.value = false
      deleteTarget.value = null
    } else {
      toast.error(response.message || '删除失败')
    }
  } catch (error: unknown) {
    const apiError = error as ApiError
    toast.error(apiError.response?.data?.detail || apiError.message || '删除文档失败')
  } finally {
    deletingIds.value = deletingIds.value.filter((id) => id !== fileId)
  }
}

// 切换页码
const changePage = (page: number) => {
  if (page >= 1 && pagination.value && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadDocuments()
  }
}

// 监听页码变化
watch(currentPage, () => {
  loadDocuments()
})

// 组件挂载时加载数据
onMounted(() => {
  loadDocuments()
})
</script>