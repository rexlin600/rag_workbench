<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">嵌入文档管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理已嵌入的文档</p>
        </div>
        <button
          @click="loadEmbeddedDocuments"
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
                  嵌入提供商
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  嵌入模型
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  向量维度
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  嵌入数量
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  嵌入耗时
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  嵌入时间
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  元数据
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
                <td colspan="10" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="embeddedDocuments.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="10" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="doc in embeddedDocuments"
                :key="doc.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  <div class="flex items-center gap-2">
                    <span>{{ formatId(doc.id, expandedIds.has(`${doc.id}_id`)) }}</span>
                    <button
                      @click="toggleIdVisibility(`${doc.id}_id`)"
                      class="p-1 text-gray-400 hover:text-gray-600 transition-colors rounded-md hover:bg-gray-100"
                      :title="expandedIds.has(`${doc.id}_id`) ? '隐藏完整ID' : '显示完整ID'"
                    >
                      <Eye v-if="!expandedIds.has(`${doc.id}_id`)" class="w-4 h-4" />
                      <EyeOff v-else class="w-4 h-4" />
                    </button>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ doc.doc_name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getProviderColorClass(doc.provider_code)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ doc.provider_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getModelNameColorClass(doc.embedding_model_name)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium font-mono"
                  >
                    {{ doc.embedding_model_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.embedding_params?.dimension || '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.total }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ doc.embedding_duration }}秒
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  {{ formatDateTime(doc.timestamp) }}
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
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openDetail(doc.id)"
                      :disabled="loadingDetail"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      详情
                    </button>
                    <button
                      @click="confirmDelete(doc)"
                      :disabled="deletingIds.includes(doc.id)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      <svg
                        v-if="deletingIds.includes(doc.id)"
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
      v-if="showDetailModal && embedDetail"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
      @click.self="closeDetailModal"
    >
      <div class="bg-white rounded-lg shadow-xl max-w-6xl w-full mx-4 max-h-[90vh] flex flex-col" @click.stop>
        <!-- 弹窗头部 -->
        <div class="flex items-center justify-between p-4 border-b border-gray-200">
          <div>
            <h3 class="text-lg font-semibold text-gray-900">嵌入文档详情</h3>
            <p class="text-sm text-gray-500 mt-1">文件: {{ embedDetail.metadata.doc_name }}</p>
          </div>
          <button class="p-1 text-gray-400 hover:text-gray-600 transition-colors" @click="closeDetailModal">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <!-- 弹窗内容 -->
        <div class="flex-1 overflow-y-auto p-6 space-y-6">
          <!-- 嵌入向量 -->
          <div v-if="paginatedDetailEmbeddings && paginatedDetailEmbeddings.length > 0" class="space-y-4">
            <div class="grid grid-cols-2 gap-3">
              <div
                v-for="(item, index) in paginatedDetailEmbeddings"
                :key="item.embedding_id || index"
                class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-4 hover:shadow-md transition-shadow relative group"
              >
                <!-- 顶部：编号、徽章和眼睛图标 -->
                <div class="flex items-center justify-between mb-3">
                  <div class="flex items-center gap-2">
                    <span class="text-sm font-semibold text-gray-900">
                      #{{ getDetailEmbeddingNumber(index) }}
                    </span>
                    <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                      维度 {{ item.dimension || embedDetail.metadata.embedding.embedding_params?.dimension || '-' }}
                    </span>
                    <span class="text-xs px-2 py-0.5 rounded-full bg-green-50 text-green-700 border border-green-100">
                      字符 {{ item.word_count || 0 }}
                    </span>
                    <span class="text-xs px-2 py-0.5 rounded-full bg-gray-50 text-gray-700 border border-gray-100">
                      ID: {{ item.embedding_id }}
                    </span>
                  </div>
                  <button
                    @click="toggleEmbeddingMetadata(index)"
                    class="p-1.5 text-gray-400 hover:text-gray-600 transition-colors rounded-md hover:bg-gray-100"
                    :title="isEmbeddingMetadataExpanded(index) ? '隐藏元数据' : '显示元数据'"
                  >
                    <Eye v-if="!isEmbeddingMetadataExpanded(index)" class="w-4 h-4" />
                    <EyeOff v-else class="w-4 h-4" />
                  </button>
                </div>

                <!-- 元数据信息（点击眼睛图标后显示，默认折叠） -->
                <div v-if="isEmbeddingMetadataExpanded(index)" class="mb-3">
                  <details class="bg-gray-50 border border-gray-200 rounded-lg">
                    <summary class="cursor-pointer p-3 text-xs font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-100 select-none">
                      元数据信息
                    </summary>
                    <div class="p-3 pt-0 space-y-2 text-xs max-h-64 overflow-y-auto">
                      <!-- 基本信息 -->
                      <div class="flex items-start gap-2">
                        <span class="font-semibold text-gray-600 min-w-[120px]">embedding_id:</span>
                        <span class="text-gray-900 break-words flex-1 font-mono">{{ item.embedding_id }}</span>
                      </div>
                      <div class="flex items-start gap-2">
                        <span class="font-semibold text-gray-600 min-w-[120px]">word_count:</span>
                        <span class="text-gray-900 break-words flex-1 font-mono">{{ item.word_count }}</span>
                      </div>
                      <!-- Schema信息 -->
                      <div
                        v-for="(value, key) in (item.schema || {})"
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
                      <!-- 如果没有schema，显示提示 -->
                      <div v-if="!item.schema || Object.keys(item.schema).length === 0" class="text-gray-500 italic">
                        暂无Schema信息
                      </div>
                    </div>
                  </details>
                </div>

                <!-- 内容区域 -->
                <div>
                  <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words leading-relaxed max-h-48 overflow-y-auto bg-white/70 rounded-lg border border-gray-100 p-3">{{ item.content }}</pre>
                </div>

                <!-- 向量数据 -->
                <div v-if="item.embedding && item.embedding.length > 0" class="mt-3">
                  <details class="bg-indigo-50 border border-indigo-100 rounded-lg group/vector">
                    <summary class="cursor-pointer p-3 text-xs font-semibold text-indigo-700 hover:text-indigo-900 hover:bg-indigo-100 select-none flex justify-between items-center transition-colors">
                      <span class="flex items-center gap-2">
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.384-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z" />
                        </svg>
                        向量数据 ({{ item.embedding.length }}维)
                      </span>
                      <svg class="w-4 h-4 transform group-open/vector:rotate-180 transition-transform text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                      </svg>
                    </summary>
                    <div class="p-3 pt-0">
                      <div class="text-xs font-mono break-all text-gray-600 bg-white p-3 rounded border border-indigo-100 max-h-48 overflow-y-auto shadow-inner leading-relaxed">
                        [{{ item.embedding.join(', ') }}]
                      </div>
                    </div>
                  </details>
                </div>
              </div>
            </div>

            <!-- 分页控制 -->
            <div
              v-if="detailTotal > detailPageSize"
              class="flex items-center justify-center gap-2 pt-4"
            >
              <button
                class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="detailCurrentPage === 1"
                @click="changeDetailPage(detailCurrentPage - 1)"
              >
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
                </svg>
              </button>
              <span class="text-sm text-gray-700">
                第 {{ detailCurrentPage }} / {{ detailTotalPages }} 页
              </span>
              <button
                class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                :disabled="detailCurrentPage >= detailTotalPages"
                @click="changeDetailPage(detailCurrentPage + 1)"
              >
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                </svg>
              </button>
              <select
                v-model.number="detailPageSize"
                class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
                @change="changeDetailPage(1)"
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
          <pre class="text-sm font-mono whitespace-pre-wrap break-words bg-white p-4 rounded-lg border border-gray-200 text-gray-800" v-html="syntaxHighlightJson(currentMetadata)"></pre>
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

    <!-- 删除确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteDialog"
      :title="deleteTarget?.doc_name || ''"
      message="确定要删除该嵌入文档吗？此操作不可恢复。"
      :loading="deletingIds.includes(deleteTarget?.id || '')"
      @confirm="handleDeleteConfirm"
      @cancel="deleteTarget = null"
    />
  </div>
</template>

<script setup lang="ts">
import {
  deleteEmbeddedDocument,
  getEmbeddedDocumentDetail,
  getEmbeddedDocuments,
  type EmbeddedDocumentDetail,
  type EmbeddedDocumentListItem,
} from '@/api/embeddedDocumentApi'
import { useToast } from '@/composables/useToast'
import { formatDateTime, formatFileSize, syntaxHighlightJson } from '@/utils/formatters'
import { computed, onMounted, ref, watch } from 'vue'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import { Eye, EyeOff } from 'lucide-vue-next'

const toast = useToast()

// 元数据查看
const showMetadataModal = ref(false)
const currentMetadata = ref<any>(null)

const viewMetadata = (doc: EmbeddedDocumentListItem) => {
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

// 列表状态
const embeddedDocuments = ref<EmbeddedDocumentListItem[]>([])
const loading = ref(false)
const loadingDetail = ref(false)
const deletingIds = ref<string[]>([])
const showDeleteDialog = ref(false)
const deleteTarget = ref<EmbeddedDocumentListItem | null>(null)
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
const embedDetail = ref<EmbeddedDocumentDetail | null>(null)

// 详情分页
const detailCurrentPage = ref(1)
const detailPageSize = ref(10)
const detailTotalPages = ref(1)
const detailTotal = ref(0)

// 嵌入向量元数据展开状态（使用 Set 存储展开的向量索引）
const expandedEmbeddingMetadata = ref<Set<number>>(new Set())

// 详情嵌入向量列表（从后端分页获取）
const paginatedDetailEmbeddings = ref<any[]>([])

// 计算详情总页数（基于后端返回的总数）
const detailTotalPagesComputed = computed(() => detailTotalPages.value)

const getDetailEmbeddingNumber = (index: number) => {
  return (detailCurrentPage.value - 1) * detailPageSize.value + index + 1
}

// 切换嵌入向量元数据展开状态
const toggleEmbeddingMetadata = (index: number) => {
  const globalIndex = (detailCurrentPage.value - 1) * detailPageSize.value + index
  if (expandedEmbeddingMetadata.value.has(globalIndex)) {
    expandedEmbeddingMetadata.value.delete(globalIndex)
  } else {
    expandedEmbeddingMetadata.value.add(globalIndex)
  }
}

// 检查嵌入向量元数据是否展开
const isEmbeddingMetadataExpanded = (index: number): boolean => {
  const globalIndex = (detailCurrentPage.value - 1) * detailPageSize.value + index
  return expandedEmbeddingMetadata.value.has(globalIndex)
}

// 获取提供商颜色类
const getProviderColorClass = (provider: string): string => {
  const colors = [
    'bg-blue-100 text-blue-800',
    'bg-green-100 text-green-800',
    'bg-purple-100 text-purple-800',
    'bg-pink-100 text-pink-800',
    'bg-indigo-100 text-indigo-800',
    'bg-yellow-100 text-yellow-800',
    'bg-red-100 text-red-800',
    'bg-teal-100 text-teal-800',
    'bg-orange-100 text-orange-800',
    'bg-cyan-100 text-cyan-800',
  ]
  let hash = 0
  for (let i = 0; i < provider.length; i++) {
    hash = provider.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

// 获取模型名称的颜色类
const getModelNameColorClass = (name: string): string => {
  const colors = [
    'bg-blue-100 text-blue-800',
    'bg-green-100 text-green-800',
    'bg-purple-100 text-purple-800',
    'bg-pink-100 text-pink-800',
    'bg-indigo-100 text-indigo-800',
    'bg-yellow-100 text-yellow-800',
    'bg-red-100 text-red-800',
    'bg-teal-100 text-teal-800',
    'bg-orange-100 text-orange-800',
    'bg-cyan-100 text-cyan-800',
  ]
  let hash = 0
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

// 加载列表
const loadEmbeddedDocuments = async () => {
  loading.value = true
  try {
    const res = await getEmbeddedDocuments(currentPage.value, pageSize.value)
    if (res.success && res.data) {
      embeddedDocuments.value = res.data.items
      pagination.value = res.data.pagination
    } else {
      toast.error(res.message || '加载嵌入文档列表失败')
    }
  } catch (error: any) {
    console.error('加载嵌入文档列表失败:', error)
    toast.error(error.response?.data?.detail || '加载嵌入文档列表失败')
  } finally {
    loading.value = false
  }
}

const changePage = (page: number) => {
  currentPage.value = page
  loadEmbeddedDocuments()
}

// 加载详情嵌入向量数据（支持分页）
const loadDetailEmbeddings = async (embed_file_id: string, page: number = 1) => {
  loadingDetail.value = true
  try {
    const res = await getEmbeddedDocumentDetail(embed_file_id, page, detailPageSize.value)
    if (res.success && res.data) {
      // 更新 metadata（只在第一次加载时）
      if (!embedDetail.value || embedDetail.value.metadata.id !== embed_file_id) {
        embedDetail.value = {
          metadata: res.data.metadata,
          embeddings: [], // 不再存储所有嵌入向量，只存储当前页
        }
      }
      
      // 更新当前页的嵌入向量数据
      paginatedDetailEmbeddings.value = res.data.embeddings || []
      
      // 更新总数和总页数（从 API 返回的分页信息中获取）
      if (res.pagination) {
        detailTotal.value = res.pagination.total
        detailTotalPages.value = res.pagination.total_pages
      } else if (res.data.metadata?.embedding?.total !== undefined) {
        // 如果没有分页信息，使用 metadata 中的 total
        detailTotal.value = res.data.metadata.embedding.total
        detailTotalPages.value = Math.ceil(detailTotal.value / detailPageSize.value)
      }
    } else {
      toast.error(res.message || '获取详情失败')
    }
  } catch (error: any) {
    console.error('获取嵌入文档详情失败:', error)
    toast.error(error.response?.data?.detail || '获取嵌入文档详情失败')
  } finally {
    loadingDetail.value = false
  }
}

// 查看详情
const openDetail = async (embed_file_id: string) => {
  // 重置分页
  detailCurrentPage.value = 1
  detailPageSize.value = 10
  // 重置元数据展开状态
  expandedEmbeddingMetadata.value.clear()
  // 加载第一页数据
  await loadDetailEmbeddings(embed_file_id, 1)
  showDetailModal.value = true
}

// 监听详情分页变化
watch([detailCurrentPage, detailPageSize], ([newPage, newPageSize]) => {
  if (embedDetail.value && showDetailModal.value) {
    loadDetailEmbeddings(embedDetail.value.metadata.id, newPage)
  }
})

// 切换详情嵌入向量分页
const changeDetailPage = (page: number) => {
  if (page >= 1 && page <= detailTotalPages.value) {
    detailCurrentPage.value = page
  }
}

// 确认删除
const confirmDelete = (doc: EmbeddedDocumentListItem) => {
  deleteTarget.value = doc
  showDeleteDialog.value = true
}

// 删除确认回调
const handleDeleteConfirm = async () => {
  if (!deleteTarget.value) return
  await handleDelete(deleteTarget.value.id)
}

// 删除文档
const handleDelete = async (embed_file_id: string) => {
  deletingIds.value.push(embed_file_id)
  try {
    const res = await deleteEmbeddedDocument(embed_file_id)
    if (res.success) {
      toast.success('删除成功')
      loadEmbeddedDocuments()
      // 关闭弹窗
      showDeleteDialog.value = false
      deleteTarget.value = null
    } else {
      toast.error(res.message || '删除失败')
    }
  } catch (error: any) {
    console.error('删除嵌入文档失败:', error)
    toast.error(error.response?.data?.detail || '删除嵌入文档失败')
  } finally {
    deletingIds.value = deletingIds.value.filter((id) => id !== embed_file_id)
  }
}

// 关闭详情
const closeDetailModal = () => {
  showDetailModal.value = false
  embedDetail.value = null
  // 重置元数据展开状态
  expandedEmbeddingMetadata.value.clear()
}

// 监控分页变更
watch(pageSize, () => {
  currentPage.value = 1
  loadEmbeddedDocuments()
})

// 初始化
onMounted(() => {
  loadEmbeddedDocuments()
})
</script>