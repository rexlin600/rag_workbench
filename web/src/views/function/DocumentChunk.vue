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
              :key="doc.doc_id"
              :value="doc"
            >
              {{ doc.doc_name }}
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
            <span class="text-xs text-gray-900">{{ selectedDocument.loading_name }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">文件大小</span>
            <span class="text-xs text-gray-900">{{ selectedDocument.doc_size ? formatFileSize(selectedDocument.doc_size) : '-' }}</span>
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

        <!-- 切块策略参数配置按钮 -->
        <div
          v-if="
            selectedChunkStrategy &&
            selectedChunkStrategy.parameters &&
            Array.isArray(selectedChunkStrategy.parameters) &&
            selectedChunkStrategy.parameters.length > 0
          "
          class="mt-2"
        >
          <button
            class="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-gray-50 hover:bg-gray-100 border-2 border-dashed border-gray-300 rounded-lg text-sm text-gray-700 font-medium transition-colors"
            @click="showParamsDialog = true"
          >
            <svg
              class="w-4 h-4 text-gray-500"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"
              />
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
              />
            </svg>
            配置策略参数
          </button>
          
          <!-- 参数概览 (可选，显示已修改的参数数量) -->
          <p v-if="modifiedParamsCount > 0" class="text-xs text-center text-purple-600 mt-1">
            已配置 {{ modifiedParamsCount }} 个自定义参数
          </p>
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
              切块数量: {{ chunkResult.metadata.chunk?.total || 0 }}
            </p>
          </div>
          <div class="text-sm text-gray-600">
            <span>文件: {{ chunkResult.metadata.doc_name }}</span>
            <span class="ml-4"
              >耗时: {{ chunkResult.metadata.chunk?.chunk_duration || 0 }}秒</span
            >
          </div>
        </div>

        <!-- 切块信息卡片 -->
        <details class="bg-white border border-gray-200 rounded-lg">
          <summary class="cursor-pointer p-6 text-sm font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-50 select-none">
            切块元数据信息
          </summary>
          <div class="p-6 pt-0 space-y-4">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="text-sm font-semibold text-gray-600">ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ chunkResult.metadata.id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">原始文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ chunkResult.metadata.doc_id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件名</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.doc_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件类型</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.doc_category || '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件大小</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.doc_size ? formatFileSize(chunkResult.metadata.doc_size) : '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块策略</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.chunk?.chunk_name || '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块数量</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.chunk?.total || 0 }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块耗时</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.chunk?.chunk_duration || 0 }}秒</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块时间</label>
                <p class="text-sm text-gray-900 mt-1">{{ formatTimestamp(chunkResult.metadata.timestamp) }}</p>
              </div>
            </div>
          </div>
        </details>

        <!-- 切块列表预览 -->
        <div v-if="chunkResult.chunks && chunkResult.chunks.length > 0" class="space-y-4">
          <h4 class="text-lg font-semibold text-gray-900">切块内容预览</h4>
          <div class="grid grid-cols-2 gap-3">
            <div
              v-for="(chunk, index) in paginatedChunks"
              :key="chunk.chunk_id || index"
              class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-4 hover:shadow-md transition-shadow relative group"
            >
              <!-- 顶部：Chunk编号、徽章和眼睛图标 -->
              <div class="flex items-center justify-between mb-3">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">
                    #{{ getChunkNumber(index) }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                    字符 {{ chunk.word_count || 0 }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-gray-50 text-gray-700 border border-gray-100">
                    ID: {{ chunk.chunk_id }}
                  </span>
                </div>
                <button
                  v-if="chunk.schema && Object.keys(chunk.schema).length > 0"
                  @click="toggleChunkMetadata(index)"
                  class="p-1.5 text-gray-400 hover:text-gray-600 transition-colors rounded-md hover:bg-gray-100"
                  :title="isChunkMetadataExpanded(index) ? '隐藏Schema' : '显示Schema'"
                >
                  <Eye v-if="!isChunkMetadataExpanded(index)" class="w-4 h-4" />
                  <EyeOff v-else class="w-4 h-4" />
                </button>
              </div>

              <!-- Schema信息（点击眼睛图标后显示，默认折叠） -->
              <div v-if="isChunkMetadataExpanded(index) && chunk.schema" class="mb-3">
                <details class="bg-gray-50 border border-gray-200 rounded-lg">
                  <summary class="cursor-pointer p-3 text-xs font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-100 select-none">
                    Schema信息
                  </summary>
                  <div class="p-3 pt-0 space-y-2 text-xs max-h-64 overflow-y-auto">
                    <div
                      v-for="(value, key) in chunk.schema"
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
                <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words leading-relaxed max-h-48 overflow-y-auto bg-white/70 rounded-lg border border-gray-100 p-3">{{ chunk.content }}</pre>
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
    <!-- 策略参数配置弹窗 -->
    <Dialog
      v-model:visible="showParamsDialog"
      :title="selectedChunkStrategy?.display_name + ' 参数配置'"
      width="max-w-3xl"
    >
      <div v-if="selectedChunkStrategy">
         <div class="mb-4 bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm text-blue-800">
            <p class="font-semibold">策略描述：</p>
            <p>{{ selectedChunkStrategy.description || '暂无描述' }}</p>
         </div>

         <ParameterForm
            :parameters="(selectedChunkStrategy.parameters as ParameterDefinition[]) || []"
            :model-value="chunkStrategyParamsDict"
            @update:model-value="handleChunkStrategyParamsUpdate"
          />
      </div>

      <template #footer>
         <button
            class="text-sm text-gray-600 hover:text-gray-800 hover:underline mr-auto"
            @click="resetChunkStrategyParams"
          >
            重置为默认值
          </button>
         <button
            class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-purple-500"
            @click="showParamsDialog = false"
          >
            取消
          </button>
          <button
            class="px-4 py-2 text-sm font-medium text-white bg-purple-600 rounded-lg hover:bg-purple-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-purple-500"
            @click="showParamsDialog = false"
          >
            确定
          </button>
      </template>
    </Dialog>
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
import Dialog from "@/components/ui/Dialog.vue";
import { useToast } from "@/composables/useToast";
import type { ParameterDefinition } from "@/types/parameter";
import { formatFileSize } from "@/utils/formatters";
import {
  convertParamsToBackendFormat,
  extractDefaultValues,
} from "@/utils/parameterConverter";
import { computed, onMounted, ref } from "vue";
import { getDocumentLoaderByCode, type DocumentLoader } from "@/api/documentLoaderApi";
import { Eye, EyeOff } from "lucide-vue-next";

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
const showParamsDialog = ref<boolean>(false);

// 计算已修改的参数数量 (简单比较，只计算第一层)
const modifiedParamsCount = computed(() => {
  if (!selectedChunkStrategy.value?.parameters) return 0;
  
  let count = 0;
  const defaultValues = extractDefaultValues(selectedChunkStrategy.value.parameters as ParameterDefinition[]);
  
  for (const key in chunkStrategyParamsDict.value) {
    if (JSON.stringify(chunkStrategyParamsDict.value[key]) !== JSON.stringify(defaultValues[key])) {
      count++;
    }
  }
  return count;
});


// 切块结果
const chunkResult = ref<unknown>(null);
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

// 切块元数据展开状态（使用 Set 存储展开的分块索引）
const expandedChunkMetadata = ref<Set<number>>(new Set());

// 切换切块元数据展开状态
const toggleChunkMetadata = (index: number) => {
  const globalIndex = (currentPage.value - 1) * pageSize.value + index;
  if (expandedChunkMetadata.value.has(globalIndex)) {
    expandedChunkMetadata.value.delete(globalIndex);
  } else {
    expandedChunkMetadata.value.add(globalIndex);
  }
};

// 检查切块元数据是否展开
const isChunkMetadataExpanded = (index: number): boolean => {
  const globalIndex = (currentPage.value - 1) * pageSize.value + index;
  return expandedChunkMetadata.value.has(globalIndex);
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
  } catch (error: unknown) {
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
    showParamsDialog.value = false;
    loaderInfo.value = null;
    return;
  }

  // 根据加载器编码获取加载器信息
  try {
    const response = await getDocumentLoaderByCode(selectedDocument.value.loading_code);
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
      } catch (error: unknown) {
        console.error("加载切块策略列表失败:", error);
        toast.error(error.response?.data?.detail || "加载切块策略列表失败");
      } finally {
        loadingChunkStrategies.value = false;
      }
    } else {
      toast.warning("无法找到对应的加载器信息");
    }
  } catch (error: unknown) {
    console.error("获取加载器信息失败:", error);
    toast.error(error.response?.data?.detail || "获取加载器信息失败");
  }
};

// 处理切块策略变更
const handleChunkStrategyChange = () => {
  if (!selectedChunkStrategy.value) {
    chunkStrategyParamsDict.value = {};
    return;
  }

  // 初始化切块策略参数：从参数定义中提取默认值
  if (selectedChunkStrategy.value.parameters && Array.isArray(selectedChunkStrategy.value.parameters) && selectedChunkStrategy.value.parameters.length > 0) {
    chunkStrategyParamsDict.value = extractDefaultValues(
      selectedChunkStrategy.value.parameters as ParameterDefinition[]
    );
  } else {
    chunkStrategyParamsDict.value = {};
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
      file_id: selectedDocument.value.doc_id,
      chunk_strategy: selectedChunkStrategy.value.strategy_code,
      chunk_strategy_params: chunkStrategyParams,
    });

    if (response.success && response.data) {
      chunkResult.value = response.data;
      // 重置分页到第一页
      currentPage.value = 1;
      // 重置元数据展开状态
      expandedChunkMetadata.value.clear();
      toast.success("文档切块成功");
    } else {
      toast.error(response.message || "文档切块失败");
    }
  } catch (error: unknown) {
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
