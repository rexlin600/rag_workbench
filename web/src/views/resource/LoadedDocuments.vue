<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">加载文档管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理已加载的文档</p>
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
                  文件名
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  加载器
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  切块策略
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  切块数量
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  加载耗时
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  加载时间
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
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="documents.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="doc in documents"
                :key="doc.file_id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ doc.file_name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                    {{ doc.loader_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-800">
                    {{ doc.chunk_strategy_code }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.total_chunks }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.load_duration }}秒
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  {{ formatDateTime(doc.timestamp) }}
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="viewDocumentDetail(doc.file_id)"
                      :disabled="loadingDetail"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      查看详情
                    </button>
                    <button
                      @click="confirmDelete(doc)"
                      :disabled="deletingIds.includes(doc.file_id)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      <svg
                        v-if="deletingIds.includes(doc.file_id)"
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
            <h3 class="text-lg font-semibold text-gray-900">
              {{ documentDetail.metadata.file_name }}
            </h3>
            <p class="text-sm text-gray-500 mt-1">
              共 {{ documentDetail.chunks.length }} 个切块
            </p>
          </div>
          <button
            class="p-1 text-gray-400 hover:text-gray-600 transition-colors"
            @click="closeDetailModal"
          >
            <svg
              class="w-5 h-5"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>
        </div>

        <!-- 弹窗内容 -->
        <div class="flex-1 overflow-y-auto p-6 space-y-6">
          <!-- 顶部统计信息 -->
          <div class="flex items-center justify-between">
            <div>
              <h3 class="text-xl font-bold text-gray-900">切片内容预览</h3>
              <p class="text-sm text-gray-500 mt-1">
                共 {{ documentDetail.chunks.length }} 个切片
              </p>
            </div>
            <div class="text-sm text-gray-600">
              <span>文件: {{ documentDetail.metadata.file_name }}</span>
              <span class="ml-4"
                >耗时: {{ documentDetail.metadata.load_duration }}秒</span
              >
            </div>
          </div>

          <!-- 切块网格列表 -->
          <div class="grid grid-cols-2 gap-2">
            <div
              v-for="(chunk, index) in paginatedChunks"
              :key="chunk.metadata?.chunk_id || index"
              class="bg-white border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow relative group"
            >
              <!-- 顶部：Chunk编号和操作按钮 -->
              <div class="flex items-center justify-between mb-3">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">
                    #{{ getChunkNumber(index) }}
                  </span>
                  <span class="text-xs text-gray-500 font-mono">
                    ID: {{ chunk.metadata?.chunk_id || '-' }}
                  </span>
                </div>
                <button
                  class="p-1.5 text-gray-400 hover:text-blue-600 transition-colors"
                  title="数据预览"
                  @click="viewChunkPreview(chunk)"
                >
                  <svg
                    class="w-4 h-4"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                    />
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"
                    />
                  </svg>
                </button>
              </div>

              <!-- 内容区域 -->
              <div class="mb-4">
                <p class="text-sm text-gray-900 line-clamp-4 leading-relaxed">
                  {{ chunk.content }}
                </p>
              </div>

              <!-- 底部信息 -->
              <div
                class="flex items-center justify-between pt-3 border-t border-gray-100"
              >
                <div class="flex items-center gap-2 text-xs text-gray-500">
                  <svg
                    class="w-4 h-4 text-blue-500"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                    />
                  </svg>
                  <span>{{ documentDetail.metadata.file_name }}</span>
                  <span class="text-gray-400">·</span>
                  <span>字符 {{ chunk.metadata?.word_count || 0 }}</span>
                </div>
                <div class="text-xs text-gray-400">
                  {{ formatDateTime(documentDetail.metadata.timestamp) }}
                </div>
              </div>
            </div>
          </div>

          <!-- 数据预览弹窗 -->
          <div
            v-if="showPreviewModal && previewChunk"
            class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[60]"
            @click.self="closePreviewModal"
          >
            <div
              class="bg-white rounded-lg shadow-xl max-w-4xl w-full mx-4 max-h-[90vh] flex flex-col"
              @click.stop
            >
              <!-- 弹窗头部 -->
              <div class="flex items-center justify-between p-4 border-b border-gray-200">
                <h3 class="text-lg font-semibold text-gray-900">数据预览</h3>
                <button
                  class="p-1 text-gray-400 hover:text-gray-600 transition-colors"
                  @click="closePreviewModal"
                >
                  <svg
                    class="w-5 h-5"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M6 18L18 6M6 6l12 12"
                    />
                  </svg>
                </button>
              </div>

              <!-- 弹窗内容 -->
              <div class="flex-1 overflow-y-auto p-6 space-y-6">
                <!-- 1. 元数据表格 -->
                <div>
                  <h4 class="text-sm font-semibold text-gray-700 mb-2">元数据</h4>
                  <div
                    v-if="previewChunk"
                    class="rounded-lg border border-gray-200 shadow-sm bg-white overflow-hidden"
                  >
                    <table class="w-full divide-y divide-gray-200 text-xs">
                      <thead class="bg-gradient-to-r from-blue-50 to-indigo-50">
                        <tr>
                          <th
                            v-for="key in getMetadataKeys()"
                            :key="key"
                            class="px-2 py-1.5 text-left font-semibold text-gray-700 border-r border-gray-200 last:border-r-0"
                          >
                            {{ getMetadataLabel(key) }}
                          </th>
                        </tr>
                      </thead>
                      <tbody class="bg-white divide-y divide-gray-200">
                        <tr class="hover:bg-blue-50/50 transition-colors">
                          <td
                            v-for="key in getMetadataKeys()"
                            :key="key"
                            class="px-2 py-1.5 text-xs break-words border-r border-gray-100 last:border-r-0 align-top"
                            :class="getCellClass(key)"
                          >
                            {{ formatCellValue(getMetadataValue(previewChunk, key)) }}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <div
                    v-else
                    class="text-center py-4 text-gray-500 text-xs bg-gray-50 rounded-lg border border-gray-200"
                  >
                    暂无元数据
                  </div>
                </div>

                <!-- 2. 内容 -->
                <div>
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">内容</h4>
                  <div class="bg-gray-50 rounded-lg p-4 border border-gray-200">
                    <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words font-sans leading-relaxed">{{ previewChunk?.content || '' }}</pre>
                  </div>
                </div>
              </div>

              <!-- 弹窗底部 -->
              <div class="flex items-center justify-end gap-3 p-4 border-t border-gray-200">
                <button
                  class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
                  @click="closePreviewModal"
                >
                  关闭
                </button>
              </div>
            </div>
          </div>

          <!-- 分页控制 -->
          <div
            v-if="documentDetail.chunks.length > chunkPageSize"
            class="flex items-center justify-center gap-2 pt-4"
          >
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="chunkCurrentPage === 1"
              @click="chunkCurrentPage--"
            >
              <svg
                class="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M15 19l-7-7 7-7"
                />
              </svg>
            </button>

            <div class="flex items-center gap-1">
              <button
                v-for="page in chunkVisiblePages"
                :key="page"
                class="px-3 py-1.5 border rounded-md text-sm"
                :class="
                  page === chunkCurrentPage
                    ? 'bg-blue-600 text-white border-blue-600'
                    : 'border-gray-300 hover:bg-gray-50'
                "
                @click="chunkCurrentPage = page"
              >
                {{ page }}
              </button>
            </div>

            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="chunkCurrentPage === chunkTotalPages"
              @click="chunkCurrentPage++"
            >
              <svg
                class="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M9 5l7 7-7 7"
                />
              </svg>
            </button>

            <select
              v-model="chunkPageSize"
              class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
              @change="chunkCurrentPage = 1"
            >
              <option :value="10">10条/页</option>
              <option :value="20">20条/页</option>
              <option :value="50">50条/页</option>
              <option :value="100">100条/页</option>
            </select>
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
  </div>
</template>

<script setup lang="ts">
import {
  deleteLoadedDocument,
  getLoadedDocumentDetail,
  getLoadedDocuments,
  type LoadedDocumentDetail,
  type LoadedDocumentListItem,
} from '@/api/loadedDocumentApi'
import { useToast } from '@/composables/useToast'
import { formatDateTime } from '@/utils/formatters'
import { computed, onMounted, ref, watch } from 'vue'

const toast = useToast()

// 文档列表
const documents = ref<LoadedDocumentListItem[]>([])
const loading = ref(false)
const loadingDetail = ref(false)

// 分页
const currentPage = ref(1)
const pageSize = ref(20)
const pagination = ref({
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 0,
})

// 详情弹窗
const showDetailModal = ref(false)
const documentDetail = ref<LoadedDocumentDetail | null>(null)

// 切块分页
const chunkCurrentPage = ref(1)
const chunkPageSize = ref(20)

// 预览的chunk数据
const previewChunk = ref<any>(null)
const showPreviewModal = ref(false)

// 删除
const deletingIds = ref<string[]>([])

// 计算切块分页后的chunks
const paginatedChunks = computed(() => {
  if (!documentDetail.value?.chunks) return []
  const start = (chunkCurrentPage.value - 1) * chunkPageSize.value
  const end = start + chunkPageSize.value
  return documentDetail.value.chunks.slice(start, end)
})

// 计算切块总页数
const chunkTotalPages = computed(() => {
  if (!documentDetail.value?.chunks) return 1
  return Math.ceil(documentDetail.value.chunks.length / chunkPageSize.value)
})

// 计算切块可见的页码
const chunkVisiblePages = computed(() => {
  const pages: number[] = []
  const total = chunkTotalPages.value
  const current = chunkCurrentPage.value

  if (total <= 7) {
    for (let i = 1; i <= total; i++) {
      pages.push(i)
    }
  } else {
    if (current <= 3) {
      for (let i = 1; i <= 5; i++) {
        pages.push(i)
      }
    } else if (current >= total - 2) {
      for (let i = total - 4; i <= total; i++) {
        pages.push(i)
      }
    } else {
      for (let i = current - 2; i <= current + 2; i++) {
        pages.push(i)
      }
    }
  }

  return pages
})

// 获取chunk编号（考虑分页）
const getChunkNumber = (index: number) => {
  return (chunkCurrentPage.value - 1) * chunkPageSize.value + index + 1
}

// 查看chunk数据预览
const viewChunkPreview = (chunk: any) => {
  previewChunk.value = chunk
  showPreviewModal.value = true
}

// 关闭预览弹窗
const closePreviewModal = () => {
  showPreviewModal.value = false
  previewChunk.value = null
}

// 获取元数据的键列表（固定显示：文件类型、索引、ID、字符数）
const getMetadataKeys = (): string[] => {
  return ['file_type', 'chunk_index', 'chunk_id', 'word_count']
}

// 获取元数据值（根据固定字段）
const getMetadataValue = (chunk: any, key: string): any => {
  if (!chunk || !chunk.metadata) {
    return null
  }

  switch (key) {
    case 'file_type':
      if (documentDetail.value?.metadata?.file_name) {
        const fileName = documentDetail.value.metadata.file_name
        const extension = fileName.split('.').pop()?.toUpperCase() || ''
        return extension || '-'
      }
      return '-'
    case 'chunk_index':
      return chunk.metadata.chunk_index ?? '-'
    case 'chunk_id':
      return chunk.metadata.chunk_id || chunk.chunk_id || '-'
    case 'word_count':
      return chunk.metadata.word_count ?? '-'
    default:
      return chunk.metadata[key] ?? '-'
  }
}

// 格式化单元格值
const formatCellValue = (value: any): string => {
  if (value === null || value === undefined) {
    return '-'
  }
  if (typeof value === 'object') {
    return JSON.stringify(value)
  }
  return String(value)
}

// 获取元数据字段的中文标签
const getMetadataLabel = (key: string): string => {
  const labelMap: Record<string, string> = {
    file_type: '文件类型',
    chunk_index: '索引',
    chunk_id: 'ID',
    word_count: '字符数',
  }
  return labelMap[key] || key
}

// 获取单元格样式类（根据列名添加颜色）
const getCellClass = (key: string): string => {
  switch (key) {
    case 'file_type':
      return 'bg-yellow-50 text-yellow-800 font-semibold'
    case 'chunk_index':
      return 'bg-indigo-50 text-indigo-800 font-mono'
    case 'chunk_id':
      return 'bg-blue-50 font-mono text-blue-800'
    case 'word_count':
      return 'bg-green-50 text-green-800 font-mono'
    default:
      return 'bg-white text-gray-900'
  }
}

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
  } catch (error: any) {
    console.error('加载文档列表失败:', error)
    toast.error(error.response?.data?.detail || '加载文档列表失败')
  } finally {
    loading.value = false
  }
}

// 查看文档详情
const viewDocumentDetail = async (fileId: string) => {
  loadingDetail.value = true
  try {
    const response = await getLoadedDocumentDetail(fileId)
    if (response.success && response.data) {
      documentDetail.value = response.data
      // 重置切块分页
      chunkCurrentPage.value = 1
      showDetailModal.value = true
    } else {
      toast.error('加载文档详情失败')
    }
  } catch (error: any) {
    console.error('加载文档详情失败:', error)
    toast.error(error.response?.data?.detail || '加载文档详情失败')
  } finally {
    loadingDetail.value = false
  }
}

// 关闭详情弹窗
const closeDetailModal = () => {
  showDetailModal.value = false
  documentDetail.value = null
}

// 确认删除
const confirmDelete = (doc: LoadedDocumentListItem) => {
  if (confirm(`确定要删除文档 "${doc.file_name}" 吗？此操作不可恢复。`)) {
    handleDelete(doc.file_id)
  }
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
    } else {
      toast.error(response.message || '删除失败')
    }
  } catch (error: any) {
    console.error('删除文档失败:', error)
    toast.error(error.response?.data?.detail || '删除文档失败')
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
