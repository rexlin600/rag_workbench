<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (26%) -->
    <div class="w-[26%] bg-gradient-to-br from-white to-gray-50 rounded-xl shadow-lg border border-gray-100 p-6 space-y-6 overflow-y-auto">
      <div class="flex items-center gap-3 pb-4 border-b border-gray-200">
        <div class="p-2 bg-blue-100 rounded-lg">
          <svg
            class="h-6 w-6 text-blue-600"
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
        </div>
        <h2 class="text-2xl font-bold bg-gradient-to-r from-gray-900 to-gray-700 bg-clip-text text-transparent">
          文档加载
        </h2>
      </div>

      <!-- 文件上传区域 -->
      <div class="space-y-4">
        <div v-if="!uploadedFile">
          <label class="block text-sm font-semibold text-gray-800 mb-3">
            <span class="flex items-center gap-2">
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
                  d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"
                />
              </svg>
              上传文件
            </span>
          </label>
          <div
            class="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-blue-400 hover:bg-gradient-to-br hover:from-blue-50 hover:to-white transition-all duration-200 cursor-pointer group"
            @click="triggerFileInput"
            @dragover.prevent
            @drop.prevent="handleDrop"
          >
            <input
              ref="fileInputRef"
              type="file"
              class="hidden"
              @change="handleFileSelect"
            />
            <div class="flex flex-col items-center justify-center gap-3">
              <div class="p-3 bg-gray-100 rounded-full group-hover:bg-blue-100 transition-colors">
                <svg
                  class="h-6 w-6 text-gray-500 group-hover:text-blue-600 transition-colors"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"
                  />
                </svg>
              </div>
              <span class="text-sm font-medium text-gray-700 group-hover:text-blue-700">
                点击或拖拽上传
              </span>
            </div>
          </div>
        </div>

        <!-- 文件信息预览 -->
        <div v-else class="space-y-2">
          <div class="flex items-center justify-between">
            <label class="text-sm font-semibold text-gray-800 flex items-center gap-2">
              <svg
                class="h-4 w-4 text-green-600"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
                />
              </svg>
              已选文件
            </label>
            <button
              class="text-xs text-red-600 hover:text-red-700 hover:underline transition-colors font-medium"
              @click="clearFile"
            >
              清除
            </button>
          </div>
          <div
            class="p-4 rounded-lg border-2 shadow-sm flex items-center gap-3 transition-all hover:shadow-md"
            :class="getFileExtensionColorClass(uploadedFile.extension)"
          >
            <div class="flex-shrink-0 p-2 bg-white rounded-lg shadow-sm">
              <svg
                class="h-6 w-6 text-gray-600"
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
            </div>
            <div class="flex-1 min-w-0">
              <p
                class="text-sm font-semibold text-gray-900 truncate"
                :title="uploadedFile.name"
              >
                {{ uploadedFile.name }}
              </p>
              <div class="flex items-center gap-2 mt-1 text-xs text-gray-600">
                <span class="font-medium">{{ formatFileSize(uploadedFile.size) }}</span>
                <span class="text-gray-400">·</span>
                <span>{{ fileTypeInfo?.display_name || "未知类型" }}</span>
              </div>
            </div>
            <span
              class="px-2.5 py-1 rounded-md text-xs font-bold flex-shrink-0 shadow-sm"
              :class="getFileExtensionColorClass(uploadedFile.extension)"
            >
              {{ uploadedFile.extension.toUpperCase() }}
            </span>
          </div>
        </div>

        <!-- 加载器选择 -->
        <div v-if="loaders.length > 0" class="space-y-3">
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
                d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"
              />
            </svg>
            选择加载器
          </label>
          <div class="relative">
            <select
              v-model="selectedLoader"
              class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
              @change="handleLoaderChange"
            >
              <option
                v-for="loader in loaders"
                :key="loader.loader_code"
                :value="loader"
              >
                {{ loader.display_name }}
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

          <!-- 加载器参数编辑 -->
          <div
            v-if="selectedLoader && selectedLoader.parameters && Array.isArray(selectedLoader.parameters) && selectedLoader.parameters.length > 0"
            class="bg-gray-50 rounded-lg border border-gray-200 p-4 space-y-3"
          >
            <div class="flex items-center justify-between">
              <button
                class="flex items-center gap-2 text-sm font-semibold text-gray-800 hover:text-blue-600 transition-colors"
                @click="showLoaderParams = !showLoaderParams"
              >
                <svg
                  class="w-4 h-4 transition-transform duration-200"
                  :class="{ 'rotate-90': showLoaderParams }"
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
                <span>加载器参数</span>
              </button>
              <button
                class="text-xs text-blue-600 hover:text-blue-700 hover:underline font-medium transition-colors"
                @click="resetLoaderParams"
              >
                重置默认
              </button>
            </div>
            <div
              v-show="showLoaderParams"
              class="max-h-96 overflow-y-auto pr-2 space-y-4"
            >
              <ParameterForm
                :parameters="(selectedLoader.parameters as ParameterDefinition[]) || []"
                :model-value="loaderParamsDict"
                @update:model-value="handleLoaderParamsUpdate"
              />
            </div>
          </div>
        </div>

        <!-- 切块策略选择 -->
        <div v-if="chunkStrategies.length > 0" class="space-y-3">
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

          <!-- 切块策略参数编辑 -->
          <div
            v-if="
              selectedChunkStrategy &&
              selectedChunkStrategy.parameters &&
              Array.isArray(selectedChunkStrategy.parameters) &&
              selectedChunkStrategy.parameters.length > 0
            "
            class="bg-gray-50 rounded-lg border border-gray-200 p-4 space-y-3"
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
              class="max-h-96 overflow-y-auto pr-2 space-y-4"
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
        <div v-if="uploadedFile && selectedLoader && selectedChunkStrategy">
          <button
            class="w-full px-6 py-3 bg-gradient-to-r from-blue-600 to-blue-700 text-white rounded-lg font-semibold shadow-lg hover:from-blue-700 hover:to-blue-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200 transform hover:scale-[1.02] active:scale-[0.98]"
            :disabled="loading"
            @click="handleLoadDocument"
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
              {{ loading ? "加载中..." : "开始加载" }}
            </span>
          </button>
        </div>
      </div>
    </div>

    <!-- 右侧数据预览区 (80%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!loadResult" class="text-center text-gray-500 py-12">
        <p>请上传文件并选择加载器和切块策略后开始加载</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">切片内容预览</h3>
            <p class="text-sm text-gray-500 mt-1">
              共 {{ loadResult.chunks.length }} 个切片
            </p>
          </div>
          <div class="text-sm text-gray-600">
            <span>文件: {{ loadResult.metadata.file_name }}</span>
            <span class="ml-4"
              >耗时: {{ loadResult.metadata.load_duration }}秒</span
            >
          </div>
        </div>

        <!-- 切块网格列表 -->
        <div class="grid grid-cols-2 gap-4">
          <div
            v-for="(chunk, index) in paginatedChunks"
            :key="chunk.chunk_id"
            class="bg-white border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow relative group"
          >
            <!-- 顶部：Chunk编号和操作按钮 -->
            <div class="flex items-center justify-between mb-3">
              <div class="flex items-center gap-2">
                <span class="text-sm font-semibold text-gray-900">
                  #{{ getChunkNumber(index) }}
                </span>
                <span class="text-xs text-gray-500 font-mono">
                  ID: {{ chunk.chunk_id }}
                </span>
              </div>
              <div
                class="flex items-center gap-2 opacity-0 group-hover:opacity-100 transition-opacity"
              >
                <button
                  class="p-1.5 text-gray-400 hover:text-blue-600 transition-colors"
                  title="查看原文"
                  @click="viewOriginalChunk(chunk)"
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
                <button
                  class="p-1.5 text-gray-400 hover:text-green-600 transition-colors"
                  title="编辑"
                  @click="editChunk(chunk)"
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
                      d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
                    />
                  </svg>
                </button>
                <button
                  class="p-1.5 text-gray-400 hover:text-red-600 transition-colors"
                  title="删除"
                  @click="deleteChunk(chunk)"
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
                      d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                    />
                  </svg>
                </button>
              </div>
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
                <span>{{ loadResult.metadata.file_name }}</span>
                <span class="text-gray-400">·</span>
                <span>字符 {{ chunk.metadata.word_count || 0 }}</span>
              </div>
              <div class="text-xs text-gray-400">
                {{ formatTimestamp(loadResult.metadata.timestamp) }}
              </div>
            </div>
          </div>
        </div>

        <!-- 分页控制 -->
        <div
          v-if="loadResult.chunks.length > pageSize"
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
</template>

<script setup lang="ts">
import {
  getChunkStrategiesByCodes,
  type ChunkingStrategy,
} from "@/api/chunkStrategyApi";
import {
  getDocumentLoadersByFileType,
  type DocumentLoader,
} from "@/api/documentLoaderApi";
import { getFileTypeByExtension, type FileType } from "@/api/fileTypeApi";
import { loadDocument } from "@/api/loadDocumentApi";
import ParameterForm from "@/components/ui/ParameterForm.vue";
import { useToast } from "@/composables/useToast";
import type { ParameterDefinition } from "@/types/parameter";
import { formatFileSize } from "@/utils/formatters";
import {
  convertParamsToBackendFormat,
  extractDefaultValues,
} from "@/utils/parameterConverter";
import { computed, ref } from "vue";

const toast = useToast();

// 文件上传相关
const fileInputRef = ref<HTMLInputElement | null>(null);
const uploadedFile = ref<{
  name: string;
  size: number;
  extension: string;
  file: File;
} | null>(null);

// 文件类型信息
const fileTypeInfo = ref<FileType | null>(null);

// 加载器相关
const loaders = ref<DocumentLoader[]>([]);
const selectedLoader = ref<DocumentLoader | null>(null);
const loadingLoaders = ref(false);

// 切块策略相关
const chunkStrategies = ref<ChunkingStrategy[]>([]);
const selectedChunkStrategy = ref<ChunkingStrategy | null>(null);
const loadingChunkStrategies = ref(false);

// 参数编辑相关
const loaderParamsDict = ref<Record<string, any>>({});
const chunkStrategyParamsDict = ref<Record<string, any>>({});
const showLoaderParams = ref<boolean>(true); // 默认展开
const showChunkStrategyParams = ref<boolean>(true); // 默认展开

// 加载结果
const loadResult = ref<any>(null);
const loading = ref(false);

// 分页相关
const currentPage = ref(1);
const pageSize = ref(20);

// 计算分页后的chunks
const paginatedChunks = computed(() => {
  if (!loadResult.value?.chunks) return [];
  const start = (currentPage.value - 1) * pageSize.value;
  const end = start + pageSize.value;
  return loadResult.value.chunks.slice(start, end);
});

// 计算总页数
const totalPages = computed(() => {
  if (!loadResult.value?.chunks) return 1;
  return Math.ceil(loadResult.value.chunks.length / pageSize.value);
});

// 计算可见的页码
const visiblePages = computed(() => {
  const pages: (number | string)[] = [];
  const total = totalPages.value;
  const current = currentPage.value;

  if (total <= 7) {
    // 如果总页数少于7页，显示所有页码
    for (let i = 1; i <= total; i++) {
      pages.push(i);
    }
  } else {
    // 显示当前页附近的页码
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

// 查看原文
const viewOriginalChunk = (chunk: any) => {
  // TODO: 实现查看原文功能
  toast.info("查看原文功能待实现");
};

// 编辑chunk
const editChunk = (chunk: any) => {
  // TODO: 实现编辑功能
  toast.info("编辑功能待实现");
};

// 删除chunk
const deleteChunk = (chunk: any) => {
  // TODO: 实现删除功能
  toast.info("删除功能待实现");
};

// 触发文件选择
const triggerFileInput = () => {
  fileInputRef.value?.click();
};

// 处理文件选择
const handleFileSelect = (event: Event) => {
  const target = event.target as HTMLInputElement;
  const file = target.files?.[0];
  if (file) {
    processFile(file);
  }
};

// 处理拖拽
const handleDrop = (event: DragEvent) => {
  const file = event.dataTransfer?.files[0];
  if (file) {
    processFile(file);
  }
};

// 处理文件
const processFile = async (file: File) => {
  const extension = file.name.split(".").pop()?.toLowerCase() || "";

  uploadedFile.value = {
    name: file.name,
    size: file.size,
    extension: extension,
    file: file,
  };

  // 重置状态
  fileTypeInfo.value = null;
  loaders.value = [];
  selectedLoader.value = null;
  chunkStrategies.value = [];
  selectedChunkStrategy.value = null;
  loadResult.value = null;

  // 根据扩展名获取文件类型
  try {
    const response = await getFileTypeByExtension(extension);
    if (response.success && response.data) {
      fileTypeInfo.value = response.data;

      // 根据文件类型代码获取加载器列表
      await loadLoadersByFileType(response.data.type_code);
    } else {
      toast.warning(`未找到支持扩展名 "${extension}" 的文件类型`);
    }
  } catch (error: any) {
    console.error("获取文件类型失败:", error);
    toast.error(error.response?.data?.detail || "获取文件类型失败");
  }
};

// 根据文件类型代码加载加载器列表
const loadLoadersByFileType = async (fileTypeCode: string) => {
  loadingLoaders.value = true;
  try {
    const response = await getDocumentLoadersByFileType(fileTypeCode);
    if (response.success && response.data) {
      loaders.value = response.data;
      // 默认选中第一个
      if (response.data.length > 0) {
        selectedLoader.value = response.data[0];
        await handleLoaderChange();
      } else {
        toast.warning("该文件类型没有可用的加载器");
      }
    }
  } catch (error: any) {
    console.error("加载加载器列表失败:", error);
    toast.error(error.response?.data?.detail || "加载加载器列表失败");
  } finally {
    loadingLoaders.value = false;
  }
};

// 处理加载器变更
const handleLoaderChange = async () => {
  if (!selectedLoader.value) {
    chunkStrategies.value = [];
    selectedChunkStrategy.value = null;
    loaderParamsDict.value = {};
    showLoaderParams.value = false;
    return;
  }

  // 初始化加载器参数：从参数定义中提取默认值
  if (selectedLoader.value.parameters && Array.isArray(selectedLoader.value.parameters) && selectedLoader.value.parameters.length > 0) {
    loaderParamsDict.value = extractDefaultValues(
      selectedLoader.value.parameters as ParameterDefinition[]
    );
    showLoaderParams.value = true; // 有参数时自动展开
  } else {
    loaderParamsDict.value = {};
    showLoaderParams.value = false; // 无参数时隐藏
  }

  const supportedStrategies = selectedLoader.value.supported_chunk_strategy;
  if (!supportedStrategies || supportedStrategies.length === 0) {
    chunkStrategies.value = [];
    selectedChunkStrategy.value = null;
    toast.warning("该加载器没有支持的切块策略");
    return;
  }

  // 根据策略代码列表获取切块策略
  loadingChunkStrategies.value = true;
  try {
    const response = await getChunkStrategiesByCodes(supportedStrategies);
    if (response.success && response.data) {
      chunkStrategies.value = response.data;
      // 默认选中第一个
      if (response.data.length > 0) {
        selectedChunkStrategy.value = response.data[0];
        handleChunkStrategyChange();
      }
    }
  } catch (error: any) {
    console.error("加载切块策略列表失败:", error);
    toast.error(error.response?.data?.detail || "加载切块策略列表失败");
  } finally {
    loadingChunkStrategies.value = false;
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
    showChunkStrategyParams.value = true; // 有参数时自动展开
  } else {
    chunkStrategyParamsDict.value = {};
    showChunkStrategyParams.value = false; // 无参数时隐藏
  }
};

// 重置加载器参数
const resetLoaderParams = () => {
  if (selectedLoader.value?.parameters) {
    loaderParamsDict.value = extractDefaultValues(
      selectedLoader.value.parameters as ParameterDefinition[]
    );
    toast.success("已重置为默认参数");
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

// 处理加载器参数更新
const handleLoaderParamsUpdate = (value: Record<string, any>) => {
  loaderParamsDict.value = value;
};

// 处理切块策略参数更新
const handleChunkStrategyParamsUpdate = (value: Record<string, any>) => {
  chunkStrategyParamsDict.value = value;
};

// 清除文件
const clearFile = () => {
  uploadedFile.value = null;
  fileTypeInfo.value = null;
  loaders.value = [];
  selectedLoader.value = null;
  chunkStrategies.value = [];
  selectedChunkStrategy.value = null;
  loadResult.value = null;
  loaderParamsDict.value = {};
  chunkStrategyParamsDict.value = {};
};

// 获取文件扩展名的颜色类
const getFileExtensionColorClass = (ext: string): string => {
  const extLower = ext.toLowerCase();
  const colorMap: Record<string, string> = {
    pdf: "bg-red-100 text-red-700 border-red-200",
    doc: "bg-blue-100 text-blue-700 border-blue-200",
    docx: "bg-blue-100 text-blue-700 border-blue-200",
    xls: "bg-green-100 text-green-700 border-green-200",
    xlsx: "bg-green-100 text-green-700 border-green-200",
    ppt: "bg-orange-100 text-orange-700 border-orange-200",
    pptx: "bg-orange-100 text-orange-700 border-orange-200",
    txt: "bg-gray-100 text-gray-700 border-gray-200",
    md: "bg-gray-100 text-gray-700 border-gray-200",
    csv: "bg-green-100 text-green-700 border-green-200",
    json: "bg-purple-100 text-purple-700 border-purple-200",
    xml: "bg-indigo-100 text-indigo-700 border-indigo-200",
    yaml: "bg-purple-100 text-purple-700 border-purple-200",
    yml: "bg-purple-100 text-purple-700 border-purple-200",
  };

  return colorMap[extLower] || "bg-gray-100 text-gray-700 border-gray-200";
};

// 格式化时间戳
const formatTimestamp = (timestamp: string): string => {
  return new Date(timestamp).toLocaleString("zh-CN");
};

// 处理文档加载
const handleLoadDocument = async () => {
  if (
    !uploadedFile.value ||
    !selectedLoader.value ||
    !selectedChunkStrategy.value
  ) {
    return;
  }

  // 转换加载器参数（使用通用工具函数）
  let loaderParams: Record<string, any> | undefined;
  if (
    Object.keys(loaderParamsDict.value).length > 0 &&
    selectedLoader.value?.parameters
  ) {
    loaderParams = convertParamsToBackendFormat(
      loaderParamsDict.value,
      selectedLoader.value.parameters as ParameterDefinition[]
    );
    // 如果转换后为空对象，则设为 undefined
    if (Object.keys(loaderParams).length === 0) {
      loaderParams = undefined;
    }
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
    const response = await loadDocument({
      file: uploadedFile.value.file,
      loader_id: selectedLoader.value.loader_code,
      chunk_strategy: selectedChunkStrategy.value.strategy_code,
      loader_params: loaderParams,
      chunk_strategy_params: chunkStrategyParams,
    });

    if (response.success && response.data) {
      loadResult.value = response.data;
      // 重置分页到第一页
      currentPage.value = 1;
      toast.success("文档加载成功");
    } else {
      toast.error(response.message || "文档加载失败");
    }
  } catch (error: any) {
    console.error("文档加载失败:", error);
    toast.error(error.response?.data?.detail || "文档加载失败");
  } finally {
    loading.value = false;
  }
};
</script>
