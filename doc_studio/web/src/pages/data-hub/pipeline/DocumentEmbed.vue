<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="文档嵌入"
      subtitle="把切块文档向量化，准备写入向量数据库"
    >
      <template #meta>
        <button
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-700 bg-white border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors"
          @click="router.push({ name: 'EmbeddedDocuments' })"
        >
          嵌入文档管理
          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
          </svg>
        </button>
      </template>
    </PageHead>
    <div class="px-6 py-4">
      <MiniStepper :steps="PIPELINE_STEPS" current="embed" />
    </div>

    <!-- 主内容区域 -->
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
    <!-- 左侧功能区 -->
    <div class="w-80 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        文档嵌入
      </h2>

      <!-- 已切块文档选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">已切块文档</h3>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">选择文档</label>
          <select
            v-model="selectedChunkedDocument"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleChunkedDocumentChange"
            :disabled="loadingChunkedDocuments"
          >
            <option :value="null">请选择文档</option>
            <option
              v-for="doc in chunkedDocuments"
              :key="doc.id"
              :value="doc"
            >
              {{ doc.doc_name }} ({{ doc.total }} 个切块)
            </option>
          </select>
        </div>

        <!-- 已选文档信息 -->
        <div v-if="selectedChunkedDocument" class="bg-gray-50 rounded-md border border-gray-200 p-2 space-y-1.5 text-xs">
          <div class="flex justify-between">
            <span class="text-gray-600">切块策略</span>
            <span class="text-gray-900">{{ selectedChunkedDocument.chunk_name }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">切块数量</span>
            <span class="text-gray-900">{{ selectedChunkedDocument.total }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">文件大小</span>
            <span class="text-gray-900">{{ selectedChunkedDocument.doc_size ? formatFileSize(selectedChunkedDocument.doc_size) : '-' }}</span>
          </div>
        </div>
      </div>

      <!-- 嵌入模型提供商选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">嵌入模型</h3>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">提供商</label>
          <select
            v-model="selectedProvider"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleProviderChange"
            :disabled="loadingEmbeddingModels"
          >
            <option :value="null">请选择提供商</option>
            <option
              v-for="item in uniqueProviders"
              :key="item.provider"
              :value="item.provider"
            >
              {{ item.displayName }}
            </option>
          </select>
        </div>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">模型</label>
          <select
            v-model="selectedModel"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleModelChange"
            :disabled="!selectedProvider || availableModels.length === 0"
          >
            <option :value="null">{{ selectedProvider ? '请选择模型' : '请先选择提供商' }}</option>
            <option
              v-for="model in availableModels"
              :key="model.model_name"
              :value="model"
            >
              {{ model.model_display_name }}
            </option>
          </select>
        </div>

        <!-- 模型描述 -->
        <p
          v-if="selectedModel && selectedModel.description"
          class="text-xs text-gray-500 leading-relaxed"
        >
          {{ selectedModel.description }}
        </p>

        <!-- 向量维度 -->
        <div v-if="selectedModel" class="space-y-2">
          <label class="text-xs text-gray-600">向量维度</label>
          <select
            v-model="selectedDimension"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
          >
            <option
              v-for="dim in selectedModel.dimensions"
              :key="dim"
              :value="dim"
            >
              {{ dim }}
            </option>
          </select>
          <p class="text-xs text-gray-500">
            默认值: {{ selectedModel.dimensions[0] }}
          </p>
        </div>

        <!-- 最大输入长度 -->
        <div v-if="selectedModel" class="space-y-2">
          <label class="text-xs text-gray-600">最大输入长度</label>
          <input
            v-model.number="maxInputLength"
            type="number"
            :min="1"
            :max="selectedModel.max_input_length || undefined"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            placeholder="留空使用默认值"
          />
          <p class="text-xs text-gray-500">
            <span v-if="selectedModel.max_input_length">
              最大值: {{ selectedModel.max_input_length }}（不得超过此值）
            </span>
            <span v-else>无限制</span>
          </p>
        </div>
      </div>

      <!-- 操作按钮 -->
      <div class="pt-2 border-t border-gray-200">
        <button
          class="w-full py-2.5 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          :disabled="!canStartEmbedding || loading"
          @click="handleEmbedDocument"
        >
          {{ loading ? '嵌入中...' : '开始向量映射' }}
        </button>
        <div v-if="loading && embeddingProgress" class="mt-3">
          <div class="flex items-center justify-between text-xs text-gray-500 mb-1">
            <span>嵌入进度</span>
            <span>
              {{ embeddingProgress.current }}/{{ embeddingProgress.total }}
              <span v-if="embeddingProgress.total">（{{ embeddingProgress.percent }}%）</span>
            </span>
          </div>
          <div class="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
            <div
              class="h-full bg-indigo-600 transition-all duration-300"
              :style="{ width: embeddingProgress.percent + '%' }"
            ></div>
          </div>
        </div>
      </div>
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!embedResult" class="text-center text-gray-500 py-12">
        <p>请选择源文档和嵌入模型后开始向量映射</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">嵌入结果</h3>
            <p class="text-sm text-gray-500 mt-1">
              嵌入数量: {{ embedResult.metadata.total_items }}
            </p>
          </div>
          <div class="text-sm text-gray-600">
            <span>文件: {{ embedResult.metadata.file_name }}</span>
            <span class="ml-4">耗时: {{ embedResult.metadata.embed_duration }}秒</span>
          </div>
        </div>

        <!-- 嵌入信息卡片 -->
        <details class="bg-white border border-gray-200 rounded-lg">
          <summary class="cursor-pointer p-6 text-sm font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-50 select-none">
            嵌入元数据信息
          </summary>
          <div class="p-6 pt-0 space-y-4">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ embedResult.metadata.embed_file_id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">源类型</label>
                <p class="text-sm text-gray-900 mt-1">
                  <span
                    :class="embedResult.metadata.source_type === 'loaded' ? 'bg-blue-100 text-blue-800' : 'bg-purple-100 text-purple-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ embedResult.metadata.source_type === 'loaded' ? '已加载文档' : '已切块文档' }}
                  </span>
                </p>
              </div>
              <div v-if="embedResult.metadata.file_id">
                <label class="text-sm font-semibold text-gray-600">原始文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ embedResult.metadata.file_id }}</p>
              </div>
              <div v-if="embedResult.metadata.chunk_file_id">
                <label class="text-sm font-semibold text-gray-600">切块文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ embedResult.metadata.chunk_file_id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件名</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.file_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入提供商</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.embedding_provider }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入模型</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.embedding_model_display_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">向量维度</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.dimension }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">最大输入长度</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.max_input_length || '无限制' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入数量</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.total_items }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入耗时</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.embed_duration }}秒</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入时间</label>
                <p class="text-sm text-gray-900 mt-1">{{ formatTimestamp(embedResult.metadata.timestamp) }}</p>
              </div>
            </div>
          </div>
        </details>

        <!-- 嵌入列表预览 -->
        <div v-if="embedResult.embeddings && embedResult.embeddings.length > 0" class="space-y-4">
          <h4 class="text-lg font-semibold text-gray-900">嵌入内容预览</h4>
          <div class="grid grid-cols-1 gap-3">
            <div
              v-for="(item, index) in paginatedEmbeddings"
              :key="index"
              class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-4 hover:shadow-md transition-shadow relative group"
            >
              <!-- 顶部：索引和操作按钮 -->
              <div class="flex items-center justify-between mb-3">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">
                    #{{ getEmbeddingNumber(index) }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                    维度 {{ item.dimension }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-green-50 text-green-700 border border-green-100">
                    向量长度 {{ item.vector.length }}
                  </span>
                </div>
                <button
                  class="p-1.5 text-gray-400 hover:text-blue-600 transition-colors"
                  title="数据预览"
                  @click="viewEmbeddingPreview(item)"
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
              <div>
                <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words leading-relaxed max-h-48 overflow-y-auto bg-white/70 rounded-lg border border-gray-100 p-3">{{ item.content }}</pre>
              </div>
            </div>
          </div>

          <!-- 数据预览弹窗 -->
          <div
            v-if="showPreviewModal && previewEmbedding"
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
              <div class="flex-1 overflow-y-auto p-6">
                <!-- 内容 -->
                <div class="mb-6">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">内容</h4>
                  <div class="bg-gray-50 rounded-lg p-4 border border-gray-200">
                    <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words font-sans leading-relaxed">{{ previewEmbedding?.content || '' }}</pre>
                  </div>
                </div>

                <!-- 元数据 -->
                <div class="mb-6">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">元数据</h4>
                  <div class="bg-gray-50 rounded-lg p-4 border border-gray-200">
                    <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words font-mono leading-relaxed">{{ JSON.stringify(previewEmbedding?.metadata || {}, null, 2) }}</pre>
                  </div>
                </div>

                <!-- 向量预览（只显示前10个值） -->
                <div>
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">
                    向量嵌入（维度: {{ previewEmbedding?.dimension }}, 显示前10个值）
                  </h4>
                  <div class="bg-gray-50 rounded-lg p-4 border border-gray-200">
                    <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words font-mono leading-relaxed">{{ JSON.stringify((previewEmbedding?.vector || []).slice(0, 10), null, 2) }}</pre>
                    <p class="text-xs text-gray-500 mt-2">
                      总共有 {{ previewEmbedding?.vector?.length || 0 }} 个值
                    </p>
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
            v-if="embedResult.embeddings.length > pageSize"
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
  </div>
</template>

<script setup lang="ts">
import {
  getChunkedDocuments,
  type ChunkedDocumentListItem,
} from "@/services/resource/chunkedDocumentApi";
import {
  getEmbeddingModels,
  type EmbeddingModel,
} from "@/services/configuration/embeddingModelApi";
import { embedDocumentStream, type EmbeddingVectorItem } from "@/services/pipeline/embeddingDocumentApi";
import MiniStepper from "@/components/ui/MiniStepper.vue";
import PageHead from "@/components/ui/PageHead.vue";
import { useToast } from "@/composables/useToast";
import { formatFileSize } from "@/utils/formatters";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

const toast = useToast();
const router = useRouter();

const PIPELINE_STEPS = [
  { id: 'load', title: '文档加载', path: '/pipeline/document-load' },
  { id: 'chunk', title: '文档切块', path: '/pipeline/document-chunk' },
  { id: 'embed', title: '文档嵌入', path: '/pipeline/document-embed' },
  { id: 'store', title: '向量存储', path: '/pipeline/vector-store' },
]

// 已切块文档相关
const chunkedDocuments = ref<ChunkedDocumentListItem[]>([]);
const selectedChunkedDocument = ref<ChunkedDocumentListItem | null>(null);
const loadingChunkedDocuments = ref(false);

// 嵌入模型相关
const embeddingModels = ref<EmbeddingModel[]>([]);
const loadingEmbeddingModels = ref(false);
const selectedProvider = ref<string | null>(null);
const selectedModel = ref<EmbeddingModel | null>(null);
const selectedDimension = ref<number | null>(null);
const maxInputLength = ref<number | null>(null);

// 嵌入结果
const embedResult = ref<{
  file_path: string
  filename: string
  metadata: {
    embed_file_id: string
    source_type: 'loaded' | 'chunked'
    file_id?: string
    chunk_file_id?: string
    file_name: string
    loader_id?: string
    loader_name?: string
    chunk_strategy_code?: string
    chunk_strategy_name?: string
    embedding_provider: string
    embedding_model_name: string
    embedding_model_display_name: string
    dimension: number
    max_input_length: number | null
    timestamp: string
    total_items: number
    embed_duration: number
  }
  embeddings: Array<{
    content: string
    metadata: Record<string, unknown>
    vector: number[]
    dimension: number
  }>
} | null>(null);
const loading = ref(false);
const embeddingProgress = ref<{ current: number; total: number; percent: number } | null>(null);
let streamAbortController: AbortController | null = null;

onBeforeUnmount(() => {
  streamAbortController?.abort()
});

// 分页相关
const currentPage = ref(1);
const pageSize = ref(20);

// 计算可用的提供商列表（按照数据库返回的顺序，保持首次出现的顺序）
const uniqueProviders = computed(() => {
  const providers: Array<{ provider: string; displayName: string }> = [];
  const seen = new Set<string>();
  
  // 按照模型在数组中的顺序（即数据库返回的顺序）提取提供商
  embeddingModels.value
    .filter((model) => model.is_enabled)
    .forEach((model) => {
      if (!seen.has(model.provider)) {
        providers.push({
          provider: model.provider,
          displayName: model.provider_display_name
        });
        seen.add(model.provider);
      }
    });
  
  return providers;
});

// 计算当前提供商下可用的模型列表
const availableModels = computed(() => {
  if (!selectedProvider.value) return [];
  return embeddingModels.value.filter(
    (model) =>
      model.provider === selectedProvider.value && model.is_enabled
  );
});

// 计算是否可以开始嵌入
const canStartEmbedding = computed(() => {
  return (
    selectedChunkedDocument.value !== null &&
    selectedProvider.value !== null &&
    selectedModel.value !== null
  );
});

// 计算分页后的嵌入项
const paginatedEmbeddings = computed(() => {
  if (!embedResult.value?.embeddings) return [];
  const start = (currentPage.value - 1) * pageSize.value;
  const end = start + pageSize.value;
  return embedResult.value.embeddings.slice(start, end);
});

// 计算总页数
const totalPages = computed(() => {
  if (!embedResult.value?.embeddings) return 1;
  return Math.ceil(embedResult.value.embeddings.length / pageSize.value);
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

// 获取嵌入项编号（考虑分页）
const getEmbeddingNumber = (index: number | string) => {
  const numIndex = typeof index === 'number' ? index : Number(index);
  return (currentPage.value - 1) * pageSize.value + numIndex + 1;
};

// 预览的嵌入数据
const previewEmbedding = ref<EmbeddingVectorItem | null>(null);
const showPreviewModal = ref(false);

// 查看嵌入数据预览
const viewEmbeddingPreview = (item: EmbeddingVectorItem) => {
  previewEmbedding.value = item;
  showPreviewModal.value = true;
};

// 关闭预览弹窗
const closePreviewModal = () => {
  showPreviewModal.value = false;
  previewEmbedding.value = null;
};

// 格式化时间戳
const formatTimestamp = (timestamp: string): string => {
  return new Date(timestamp).toLocaleString("zh-CN");
};

// 加载已切块文档列表
const loadChunkedDocuments = async () => {
  loadingChunkedDocuments.value = true;
  try {
    const response = await getChunkedDocuments(1, 100); // 获取前100条
    if (response.success && response.data) {
      chunkedDocuments.value = response.data.items;
    } else {
      toast.error("加载切块文档列表失败");
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } } };
    toast.error(err.response?.data?.detail || "加载切块文档列表失败");
  } finally {
    loadingChunkedDocuments.value = false;
  }
};

// 处理已切块文档变更
const handleChunkedDocumentChange = () => {
  embedResult.value = null;
};

// 加载嵌入模型列表
const loadEmbeddingModels = async () => {
  loadingEmbeddingModels.value = true;
  try {
    const response = await getEmbeddingModels(1, 100); // 获取前100条
    if (response.success && response.data) {
      embeddingModels.value = response.data.items.filter((model) => model.is_enabled);
    } else {
      toast.error("加载嵌入模型列表失败");
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } } };
    toast.error(err.response?.data?.detail || "加载嵌入模型列表失败");
  } finally {
    loadingEmbeddingModels.value = false;
  }
};

// 处理提供商变更
const handleProviderChange = () => {
  selectedModel.value = null;
  selectedDimension.value = null;
  maxInputLength.value = null;
  embedResult.value = null;
};

// 处理模型变更
const handleModelChange = () => {
  if (selectedModel.value) {
    // 设置默认维度
    if (selectedModel.value.dimensions && selectedModel.value.dimensions.length > 0) {
      selectedDimension.value = selectedModel.value.dimensions[0];
    }
    // 设置默认最大输入长度
    maxInputLength.value = selectedModel.value.max_input_length || null;
  } else {
    selectedDimension.value = null;
    maxInputLength.value = null;
  }
  embedResult.value = null;
};

// 监听模型选择，更新维度选择
watch(selectedModel, (newModel) => {
  if (newModel && newModel.dimensions && newModel.dimensions.length > 0) {
    if (!selectedDimension.value || !newModel.dimensions.includes(selectedDimension.value)) {
      selectedDimension.value = newModel.dimensions[0];
    }
  }
});

// 处理文档嵌入
const handleEmbedDocument = async () => {
  if (!canStartEmbedding.value) {
    return;
  }

  if (!selectedChunkedDocument.value || !selectedModel.value) return;

  const sourceId = selectedChunkedDocument.value.id;

  loading.value = true;
  embeddingProgress.value = { current: 0, total: 0, percent: 0 };
  try {
    // 使用模型的 provider 字段（不是 provider_display_name）
    const request = {
      source_type: 'chunked' as const,
      source_id: sourceId,
      provider: selectedModel.value.provider,
      model_name: selectedModel.value.model_name,
      dimension: selectedDimension.value || undefined,
      max_input_length: maxInputLength.value || undefined,
    };

    streamAbortController = new AbortController();
    for await (const event of embedDocumentStream(request, streamAbortController.signal)) {
      if (event.type === 'started') {
        embeddingProgress.value = { current: 0, total: event.total, percent: 0 };
      } else if (event.type === 'preprocessing' || event.type === 'batch' || event.type === 'progress') {
        const percent = event.total > 0 ? Math.round((event.current / event.total) * 100) : 0;
        embeddingProgress.value = {
          current: event.current,
          total: event.total,
          percent,
        };
      } else if (event.type === 'done' && event.data) {
        embedResult.value = event.data;
        currentPage.value = 1;
        toast.success("文档嵌入成功");
      } else if (event.type === 'error') {
        toast.error(event.message || "文档嵌入失败");
      }
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } } };
    toast.error(err.response?.data?.detail || "文档嵌入失败");
  } finally {
    loading.value = false;
  }
};

// 组件挂载时加载数据
onMounted(() => {
  loadEmbeddingModels();
  loadChunkedDocuments();
});
</script>
