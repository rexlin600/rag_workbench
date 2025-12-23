<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (26%) -->
    <div class="w-[26%] bg-gradient-to-br from-gray-50 to-gray-100 rounded-xl shadow-lg border border-gray-200 p-4 space-y-3 overflow-y-auto">
      <div class="flex items-center gap-3 pb-3 border-b border-gray-200 mb-3">
        <div class="p-2 bg-purple-100 rounded-lg">
          <svg
            class="h-6 w-6 text-purple-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 5a1 1 0 011-1h4a1 1 0 011 1v7a1 1 0 01-1 1H5a1 1 0 01-1-1V5zM14 5a1 1 0 011-1h4a1 1 0 011 1v7a1 1 0 01-1 1h-4a1 1 0 01-1-1V5zM4 16a1 1 0 011-1h4a1 1 0 011 1v3a1 1 0 01-1 1H5a1 1 0 01-1-1v-3zM14 16a1 1 0 011-1h4a1 1 0 011 1v3a1 1 0 01-1 1h-4a1 1 0 01-1-1v-3z"
            />
          </svg>
        </div>
        <h2 class="text-2xl font-bold bg-gradient-to-r from-gray-900 to-gray-700 bg-clip-text text-transparent">
          文档切块
        </h2>
      </div>

      <!-- 文件选择区域 -->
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
              d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
            />
          </svg>
          选择已加载文档
        </label>
        <div class="relative">
          <select
            v-model="selectedDocument"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleDocumentChange"
            :disabled="loadingDocuments"
          >
            <option :value="null">请选择文档</option>
            <option
              v-for="doc in documents"
              :key="doc.file_id"
              :value="doc"
            >
              {{ doc.file_name }}
            </option>
          </select>
          <div
            class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none"
          >
            <svg
              v-if="loadingDocuments"
              class="animate-spin h-5 w-5 text-gray-400"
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
              class="h-5 w-5 text-gray-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </div>
        </div>

        <!-- 已选文档信息 -->
        <div v-if="selectedDocument" class="bg-gray-50 rounded-lg border border-gray-200 p-3 space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">加载器</span>
            <span class="text-xs text-gray-900">{{ selectedDocument.loader_name }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">文档数量</span>
            <span class="text-xs text-gray-900">{{ selectedDocument.total_documents }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">文件大小</span>
            <span class="text-xs text-gray-900">{{ selectedDocument.file_size ? formatFileSize(selectedDocument.file_size) : '-' }}</span>
          </div>
        </div>
      </div>

      <!-- 切块策略选择 -->
      <div v-if="selectedDocument && chunkStrategies.length > 0" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-purple-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 5a1 1 0 011-1h4a1 1 0 011 1v7a1 1 0 01-1 1H5a1 1 0 01-1-1V5zM14 5a1 1 0 011-1h4a1 1 0 011 1v7a1 1 0 01-1 1h-4a1 1 0 01-1-1V5zM4 16a1 1 0 011-1h4a1 1 0 011 1v3a1 1 0 01-1 1H5a1 1 0 01-1-1v-3zM14 16a1 1 0 011-1h4a1 1 0 011 1v3a1 1 0 01-1 1h-4a1 1 0 01-1-1v-3z"
            />
          </svg>
          选择切块策略
        </label>
        <div class="relative">
          <select
            v-model="selectedChunkStrategy"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-purple-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleChunkStrategyChange"
          >
            <option
              v-for="strategy in chunkStrategies"
              :key="strategy.strategy_code"
              :value="strategy"
            >
              {{ strategy.display_name }}
            </option>
          </select>
          <div
            class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none"
          >
            <svg
              class="h-5 w-5 text-gray-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </div>
        </div>

        <!-- 切块策略描述 -->
        <p
          v-if="selectedChunkStrategy && selectedChunkStrategy.description"
          class="text-xs text-gray-500 leading-relaxed"
        >
          {{ selectedChunkStrategy.description }}
        </p>

        <!-- 切块策略参数编辑 -->
        <div
          v-if="
            selectedChunkStrategy &&
            selectedChunkStrategy.parameters &&
            Array.isArray(selectedChunkStrategy.parameters) &&
            selectedChunkStrategy.parameters.length > 0
          "
          class="bg-gray-50 rounded-lg border border-gray-200 p-3 space-y-2"
        >
          <div class="flex items-center justify-between">
            <button
              class="flex items-center gap-2 text-sm font-semibold text-gray-800 hover:text-purple-600 transition-colors"
              @click="showChunkStrategyParams = !showChunkStrategyParams"
            >
              <svg
                class="w-4 h-4 transition-transform duration-200"
                :class="{ 'rotate-90': showChunkStrategyParams }"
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
              <span>切块策略参数</span>
            </button>
            <button
              class="text-xs text-purple-600 hover:text-purple-700 hover:underline font-medium transition-colors"
              @click="resetChunkStrategyParams"
            >
              重置默认
            </button>
          </div>
          <div
            v-show="showChunkStrategyParams"
            class="max-h-64 overflow-y-auto pr-2 space-y-3"
          >
            <ParameterForm
              :parameters="(selectedChunkStrategy.parameters as ParameterDefinition[]) || []"
              :model-value="chunkStrategyParamsDict"
              @update:model-value="handleChunkStrategyParamsUpdate"
            />
          </div>
        </div>
      </div>

      <!-- 操作按钮 -->
      <div v-if="selectedDocument && selectedChunkStrategy" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4">
        <button
          class="w-full px-6 py-3 bg-gradient-to-r from-purple-600 to-purple-700 text-white rounded-lg font-semibold shadow-lg hover:from-purple-700 hover:to-purple-800 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200 transform hover:scale-[1.02] active:scale-[0.98]"
          :disabled="loading"
          @click="handleChunkDocument"
        >
          <span class="flex items-center justify-center gap-2">
            <svg
              v-if="loading"
              class="animate-spin h-5 w-5"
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
              class="h-5 w-5"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M13 10V3L4 14h7v7l9-11h-7z"
              />
            </svg>
            {{ loading ? "切块中..." : "开始切块" }}
          </span>
        </button>
      </div>
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!chunkResult" class="text-center text-gray-500 py-12">
        <p>请选择已加载文档并选择切块策略后开始切块</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">切块结果</h3>
            <p class="text-sm text-gray-500 mt-1">
              切块数量: {{ chunkResult.metadata.total_chunks }}
            </p>
          </div>
          <div class="text-sm text-gray-600">
            <span>文件: {{ chunkResult.metadata.file_name }}</span>
            <span class="ml-4"
              >耗时: {{ chunkResult.metadata.chunk_duration }}秒</span
            >
          </div>
        </div>

        <!-- 切块信息卡片 -->
        <div class="bg-white border border-gray-200 rounded-lg p-6 space-y-4">
          <div class="grid grid-cols-2 gap-4">
            <div>
              <label class="text-sm font-semibold text-gray-600">切块文件ID</label>
              <p class="text-sm text-gray-900 font-mono mt-1">{{ chunkResult.metadata.chunk_file_id }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">原始文件ID</label>
              <p class="text-sm text-gray-900 font-mono mt-1">{{ chunkResult.metadata.file_id }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">文件名</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.file_name }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">文件类型</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.file_type || '-' }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">文件大小</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.file_size ? formatFileSize(chunkResult.metadata.file_size) : '-' }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">加载器</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.loader_name }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">切块策略</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.chunk_strategy_name }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">文档数量</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.total_documents }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">切块数量</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.total_chunks }}</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">切块耗时</label>
              <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.chunk_duration }}秒</p>
            </div>
            <div>
              <label class="text-sm font-semibold text-gray-600">切块时间</label>
              <p class="text-sm text-gray-900 mt-1">{{ formatTimestamp(chunkResult.metadata.timestamp) }}</p>
            </div>
          </div>
        </div>

        <!-- 切块列表预览 -->
        <div v-if="chunkResult.chunks && chunkResult.chunks.length > 0" class="space-y-4">
          <h4 class="text-lg font-semibold text-gray-900">切块内容预览</h4>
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
                  <span>{{ chunkResult.metadata.file_name }}</span>
                  <span class="text-gray-400">·</span>
                  <span>字符 {{ chunk.metadata?.word_count || 0 }}</span>
                </div>
                <div class="text-xs text-gray-400">
                  {{ formatTimestamp(chunkResult.metadata.timestamp) }}
                </div>
              </div>
            </div>
          </div>

          <!-- 数据预览弹窗 -->
          <div
            v-if="showPreviewModal && previewChunk"
            class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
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
            v-if="chunkResult.chunks.length > pageSize"
            class="flex items-center justify-center gap-2 pt-4"
          >
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="currentPage === 1"
              @click="currentPage--"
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
                v-for="page in visiblePages"
                :key="page"
                class="px-3 py-1.5 border rounded-md text-sm"
                :class="
                  page === currentPage
                    ? 'bg-blue-600 text-white border-blue-600'
                    : 'border-gray-300 hover:bg-gray-50'
                "
                @click="currentPage = page"
              >
                {{ page }}
              </button>
              <span v-if="showEllipsis" class="px-2 text-gray-500">...</span>
              <button
                v-if="totalPages > 1"
                class="px-3 py-1.5 border border-gray-300 rounded-md text-sm hover:bg-gray-50"
                :class="
                  currentPage === totalPages
                    ? 'bg-blue-600 text-white border-blue-600'
                    : ''
                "
                @click="currentPage = totalPages"
              >
                {{ totalPages }}
              </button>
            </div>

            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="currentPage === totalPages"
              @click="currentPage++"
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
              v-model="pageSize"
              class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
              @change="currentPage = 1"
            >
              <option :value="10">10条/页</option>
              <option :value="20">20条/页</option>
              <option :value="50">50条/页</option>
              <option :value="100">100条/页</option>
            </select>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  getChunkStrategiesByCodes,
  type ChunkingStrategy,
} from "@/api/chunkStrategyApi";
import {
  getLoadedDocuments,
  type LoadedDocumentListItem,
} from "@/api/loadedDocumentApi";
import { chunkDocument } from "@/api/chunkDocumentApi";
import ParameterForm from "@/components/ui/ParameterForm.vue";
import { useToast } from "@/composables/useToast";
import type { ParameterDefinition } from "@/types/parameter";
import { formatFileSize } from "@/utils/formatters";
import {
  convertParamsToBackendFormat,
  extractDefaultValues,
} from "@/utils/parameterConverter";
import { computed, onMounted, ref } from "vue";
import { getDocumentLoaderByCode, type DocumentLoader } from "@/api/documentLoaderApi";

const toast = useToast();

// 已加载文档相关
const documents = ref<LoadedDocumentListItem[]>([]);
const selectedDocument = ref<LoadedDocumentListItem | null>(null);
const loadingDocuments = ref(false);

// 加载器信息（从选中的文档获取）
const loaderInfo = ref<DocumentLoader | null>(null);

// 切块策略相关
const chunkStrategies = ref<ChunkingStrategy[]>([]);
const selectedChunkStrategy = ref<ChunkingStrategy | null>(null);
const loadingChunkStrategies = ref(false);

// 参数编辑相关
const chunkStrategyParamsDict = ref<Record<string, any>>({});
const showChunkStrategyParams = ref<boolean>(false); // 默认折叠

// 切块结果
const chunkResult = ref<any>(null);
const loading = ref(false);

// 分页相关
const currentPage = ref(1);
const pageSize = ref(20);

// 计算分页后的chunks
const paginatedChunks = computed(() => {
  if (!chunkResult.value?.chunks) return [];
  const start = (currentPage.value - 1) * pageSize.value;
  const end = start + pageSize.value;
  return chunkResult.value.chunks.slice(start, end);
});

// 计算总页数
const totalPages = computed(() => {
  if (!chunkResult.value?.chunks) return 1;
  return Math.ceil(chunkResult.value.chunks.length / pageSize.value);
});

// 计算可见的页码
const visiblePages = computed(() => {
  const pages: (number | string)[] = [];
  const total = totalPages.value;
  const current = currentPage.value;

  if (total <= 7) {
    for (let i = 1; i <= total; i++) {
      pages.push(i);
    }
  } else {
    if (current <= 3) {
      for (let i = 1; i <= 5; i++) {
        pages.push(i);
      }
    } else if (current >= total - 2) {
      for (let i = total - 4; i <= total; i++) {
        pages.push(i);
      }
    } else {
      for (let i = current - 2; i <= current + 2; i++) {
        pages.push(i);
      }
    }
  }

  return pages.filter((p) => typeof p === "number") as number[];
});

// 是否显示省略号
const showEllipsis = computed(() => {
  return totalPages.value > 7 && currentPage.value < totalPages.value - 3;
});

// 获取chunk编号（考虑分页）
const getChunkNumber = (index: number) => {
  return (currentPage.value - 1) * pageSize.value + index + 1;
};

// 预览的chunk数据
const previewChunk = ref<any>(null);
const showPreviewModal = ref(false);

// 查看chunk数据预览
const viewChunkPreview = (chunk: any) => {
  previewChunk.value = chunk;
  showPreviewModal.value = true;
};

// 关闭预览弹窗
const closePreviewModal = () => {
  showPreviewModal.value = false;
  previewChunk.value = null;
};

// 获取元数据的键列表
const getMetadataKeys = (): string[] => {
  if (!previewChunk.value?.metadata) return [];
  return Object.keys(previewChunk.value.metadata).slice(0, 10); // 最多显示10个字段
};

// 获取元数据值
const getMetadataValue = (chunk: any, key: string): any => {
  if (!chunk || !chunk.metadata) {
    return null;
  }
  return chunk.metadata[key] ?? '-';
};

// 格式化单元格值
const formatCellValue = (value: any): string => {
  if (value === null || value === undefined) {
    return '-';
  }
  if (typeof value === 'object') {
    return JSON.stringify(value);
  }
  return String(value);
};

// 获取元数据字段的中文标签
const getMetadataLabel = (key: string): string => {
  const labelMap: Record<string, string> = {
    'file_id': '文件ID',
    'chunk_file_id': '切块文件ID',
    'chunk_index': '索引',
    'chunk_id': 'ID',
    'word_count': '字符数',
    'page_number': '页码',
    'page_range': '页码范围',
  };
  return labelMap[key] || key;
};

// 获取单元格样式类
const getCellClass = (key: string): string => {
  switch (key) {
    case 'chunk_index':
      return 'bg-indigo-50 text-indigo-800 font-mono';
    case 'chunk_id':
      return 'bg-blue-50 font-mono text-blue-800';
    case 'word_count':
      return 'bg-green-50 text-green-800 font-mono';
    case 'page_number':
      return 'bg-yellow-50 text-yellow-800 font-semibold';
    default:
      return 'bg-white text-gray-900';
  }
};

// 格式化时间戳
const formatTimestamp = (timestamp: string): string => {
  return new Date(timestamp).toLocaleString("zh-CN");
};

// 加载已加载文档列表
const loadDocuments = async () => {
  loadingDocuments.value = true;
  try {
    const response = await getLoadedDocuments(1, 100); // 获取前100条
    if (response.success && response.data) {
      documents.value = response.data.items;
    } else {
      toast.error("加载文档列表失败");
    }
  } catch (error: any) {
    console.error("加载文档列表失败:", error);
    toast.error(error.response?.data?.detail || "加载文档列表失败");
  } finally {
    loadingDocuments.value = false;
  }
};

// 处理文档变更
const handleDocumentChange = async () => {
  if (!selectedDocument.value) {
    chunkStrategies.value = [];
    selectedChunkStrategy.value = null;
    chunkStrategyParamsDict.value = {};
    showChunkStrategyParams.value = false;
    loaderInfo.value = null;
    return;
  }

  // 根据加载器ID获取加载器信息
  try {
    const response = await getDocumentLoaderByCode(selectedDocument.value.loader_id);
    if (response.success && response.data) {
      loaderInfo.value = response.data;
      const supportedStrategies = response.data.supported_chunk_strategy;
      if (!supportedStrategies || supportedStrategies.length === 0) {
        chunkStrategies.value = [];
        selectedChunkStrategy.value = null;
        toast.warning("该加载器没有支持的切块策略");
        return;
      }

      // 根据策略代码列表获取切块策略
      loadingChunkStrategies.value = true;
      try {
        const strategyResponse = await getChunkStrategiesByCodes(supportedStrategies);
        if (strategyResponse.success && strategyResponse.data) {
          chunkStrategies.value = strategyResponse.data;
          // 默认选中第一个
          if (strategyResponse.data.length > 0) {
            selectedChunkStrategy.value = strategyResponse.data[0];
            handleChunkStrategyChange();
          }
        }
      } catch (error: any) {
        console.error("加载切块策略列表失败:", error);
        toast.error(error.response?.data?.detail || "加载切块策略列表失败");
      } finally {
        loadingChunkStrategies.value = false;
      }
    } else {
      toast.warning("无法找到对应的加载器信息");
    }
  } catch (error: any) {
    console.error("获取加载器信息失败:", error);
    toast.error(error.response?.data?.detail || "获取加载器信息失败");
  }
};

// 处理切块策略变更
const handleChunkStrategyChange = () => {
  if (!selectedChunkStrategy.value) {
    chunkStrategyParamsDict.value = {};
    showChunkStrategyParams.value = false;
    return;
  }

  // 初始化切块策略参数：从参数定义中提取默认值
  if (selectedChunkStrategy.value.parameters && Array.isArray(selectedChunkStrategy.value.parameters) && selectedChunkStrategy.value.parameters.length > 0) {
    chunkStrategyParamsDict.value = extractDefaultValues(
      selectedChunkStrategy.value.parameters as ParameterDefinition[]
    );
    // 默认折叠，用户需要手动展开
  } else {
    chunkStrategyParamsDict.value = {};
    showChunkStrategyParams.value = false; // 无参数时隐藏
  }
};

// 重置切块策略参数
const resetChunkStrategyParams = () => {
  if (selectedChunkStrategy.value?.parameters) {
    chunkStrategyParamsDict.value = extractDefaultValues(
      selectedChunkStrategy.value.parameters as ParameterDefinition[]
    );
    toast.success("已重置为默认参数");
  }
};

// 处理切块策略参数更新
const handleChunkStrategyParamsUpdate = (value: Record<string, any>) => {
  chunkStrategyParamsDict.value = value;
};

// 处理文档切块
const handleChunkDocument = async () => {
  if (!selectedDocument.value || !selectedChunkStrategy.value) {
    return;
  }

  // 转换切块策略参数（使用通用工具函数）
  let chunkStrategyParams: Record<string, any> | undefined;
  if (
    Object.keys(chunkStrategyParamsDict.value).length > 0 &&
    selectedChunkStrategy.value?.parameters
  ) {
    chunkStrategyParams = convertParamsToBackendFormat(
      chunkStrategyParamsDict.value,
      selectedChunkStrategy.value.parameters as ParameterDefinition[]
    );
    // 如果转换后为空对象，则设为 undefined
    if (Object.keys(chunkStrategyParams).length === 0) {
      chunkStrategyParams = undefined;
    }
  }

  loading.value = true;
  try {
    const response = await chunkDocument({
      file_id: selectedDocument.value.file_id,
      chunk_strategy: selectedChunkStrategy.value.strategy_code,
      chunk_strategy_params: chunkStrategyParams,
    });

    if (response.success && response.data) {
      chunkResult.value = response.data;
      // 重置分页到第一页
      currentPage.value = 1;
      toast.success("文档切块成功");
    } else {
      toast.error(response.message || "文档切块失败");
    }
  } catch (error: any) {
    console.error("文档切块失败:", error);
    toast.error(error.response?.data?.detail || "文档切块失败");
  } finally {
    loading.value = false;
  }
};

// 组件挂载时加载文档列表
onMounted(() => {
  loadDocuments();
});
</script>
