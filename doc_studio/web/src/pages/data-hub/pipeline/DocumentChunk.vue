<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="文档切块"
      subtitle="选择切块策略，将加载后的文档分割为可嵌入的片段"
    >
      <template #meta>
        <button
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-700 bg-white border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors"
          @click="router.push({ name: 'ChunkedDocuments' })"
        >
          切块文档管理
          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
          </svg>
        </button>
      </template>
    </PageHead>
    <div class="px-6 py-4">
      <MiniStepper :steps="PIPELINE_STEPS" current="chunk" />
    </div>

    <!-- 主内容区域 -->
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
    <!-- 左侧功能区 -->
    <div class="w-80 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        文档切块
      </h2>

      <!-- 文件选择区域 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">已加载文档</h3>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">选择文档</label>
          <select
            v-model="selectedDocument"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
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
        </div>

        <!-- 已选文档信息 -->
        <div v-if="selectedDocument" class="bg-gray-50 rounded-md border border-gray-200 p-2 space-y-1.5 text-xs">
          <div class="flex justify-between">
            <span class="text-gray-600">加载器</span>
            <span class="text-gray-900">{{ selectedDocument.loading_name }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">文件大小</span>
            <span class="text-gray-900">{{ selectedDocument.doc_size ? formatFileSize(selectedDocument.doc_size) : '-' }}</span>
          </div>
        </div>
      </div>

      <!-- 切块策略选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">切块策略</h3>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">选择策略</label>
          <select
            v-model="selectedChunkStrategy"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleChunkStrategyChange"
            :disabled="!selectedDocument || chunkStrategies.length === 0"
          >
            <option :value="null">{{ selectedDocument ? '请选择策略' : '请先选择文档' }}</option>
            <option
              v-for="strategy in chunkStrategies"
              :key="strategy.strategy_code"
              :value="strategy"
            >
              {{ strategy.display_name }}
            </option>
          </select>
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
          class="space-y-1"
        >
          <button
            class="w-full flex items-center justify-center gap-2 px-3 py-2 text-sm text-gray-700 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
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
          <p v-if="modifiedParamsCount > 0" class="text-xs text-center text-indigo-600">
            已配置 {{ modifiedParamsCount }} 个自定义参数
          </p>
        </div>
      </div>

      <!-- 操作按钮 -->
      <div class="pt-2 border-t border-gray-200">
        <button
          class="w-full py-2.5 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          :disabled="!selectedDocument || !selectedChunkStrategy || loading"
          @click="handleChunkDocument"
        >
          {{ loading ? '切块中...' : '开始切块' }}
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
                <p class="text-sm text-gray-900 mt-1">
                  {{ chunkResult.metadata.chunk?.total || 0 }}
                  <span v-if="chunkResult.metadata.chunk?.parent_total" class="text-xs text-gray-500">
                    （父块 {{ chunkResult.metadata.chunk.parent_total }} / 子块 {{ chunkResult.metadata.chunk.child_total }}）
                  </span>
                </p>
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
              <!-- 顶部：文档编号和徽章 -->
              <div class="flex items-center justify-between mb-3">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">
                    切块 #{{ getChunkNumber(Number(index)) }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                    字符 {{ chunk.word_count || 0 }}
                  </span>
                  <span
                    v-if="chunk.chunk_level === 'parent'"
                    class="text-xs px-2 py-0.5 rounded-full bg-sky-50 text-sky-700 border border-sky-100 font-medium"
                  >父块</span>
                  <span
                    v-else-if="chunk.chunk_level === 'child'"
                    class="text-xs px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-100 font-medium"
                    :title="chunk.parent_id ? `父块: ${chunk.parent_id}` : undefined"
                  >子块</span>
                </div>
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
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
              </svg>
            </button>
            <span class="text-sm text-gray-700">
              第 {{ currentPage }} / {{ totalPages }} 页
            </span>
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="currentPage === totalPages"
              @click="currentPage++"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
              </svg>
            </button>
            <select
              v-model="pageSize"
              class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
              @change="currentPage = 1"
            >
              <option v-for="n in CHUNK_PAGE_SIZE_OPTIONS" :key="n" :value="n">{{ n }}条/页</option>
            </select>
          </div>
        </div>
      </div>
    </div>
    <!-- 策略参数配置弹窗 -->
    <Dialog
      v-model:visible="showParamsDialog"
      :title="selectedChunkStrategy?.display_name + ' 参数配置'"
      width="max-w-6xl"
    >
      <div v-if="selectedChunkStrategy" class="space-y-4">
         <!-- 策略说明（紧凑版） -->
         <div class="bg-blue-50/60 border border-blue-200 rounded-lg px-4 py-3 flex gap-3">
           <svg class="w-5 h-5 text-blue-600 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
             <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
           </svg>
           <p class="text-sm text-blue-700 leading-relaxed">{{ selectedChunkStrategy.description || '暂无详细描述' }}</p>
         </div>

         <!-- 参数配置区域 - 智能布局：有基础参数时左右分栏，否则占满全宽 -->
         <div class="grid grid-cols-1" :class="{ 'md:grid-cols-2 gap-4': mainParameters.length > 0 }">
            <!-- 基础参数 -->
            <div v-if="mainParameters.length > 0" class="space-y-2">
              <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
                <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
                </svg>
                基础参数
              </h5>
              <div class="bg-gray-50 rounded-lg border border-gray-200 p-4">
                <ParameterForm
                  :parameters="mainParameters"
                  :model-value="chunkStrategyParamsDict"
                  :cols="sideParameters.length > 0 ? 1 : 2"
                  @update:model-value="handleChunkStrategyParamsUpdate"
                />
              </div>
            </div>

            <!-- 高级参数 -->
            <div v-if="sideParameters.length > 0" class="space-y-2">
              <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
                <svg class="w-4 h-4 text-purple-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h7" />
                </svg>
                高级配置
              </h5>
              <div class="bg-purple-50/50 rounded-lg border border-purple-200 p-4">
                <ParameterForm
                  :parameters="sideParameters"
                  :model-value="chunkStrategyParamsDict"
                  :cols="mainParameters.length > 0 ? 1 : 2"
                  @update:model-value="handleChunkStrategyParamsUpdate"
                />
              </div>
            </div>
         </div>
      </div>

      <template #footer>
         <div class="flex items-center justify-end w-full gap-3">
            <button
              class="px-5 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              @click="showParamsDialog = false"
            >
              取消
            </button>
            <button
              class="px-5 py-2 text-sm font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 transition-colors"
              @click="showParamsDialog = false"
            >
              确认配置
            </button>
         </div>
      </template>
    </Dialog>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  getChunkStrategies,
  type ChunkingStrategy,
} from "@/services/configuration/chunkStrategyApi";
import {
  getLoadedDocuments,
  type LoadedDocumentListItem,
} from "@/services/resource/loadedDocumentApi";
import { chunkDocument, type ChunkDocumentResponse } from "@/services/pipeline/chunkDocumentApi";
import ParameterForm from "@/components/ui/ParameterForm.vue";
import Dialog from "@/components/ui/Dialog.vue";
import MiniStepper from "@/components/ui/MiniStepper.vue";
import PageHead from "@/components/ui/PageHead.vue";
import { useToast } from "@/composables/useToast";
import type { ParameterDefinition } from "@/types/parameter";
import { formatFileSize } from "@/utils/formatters";
import {
  convertParamsToBackendFormat,
  extractDefaultValues,
} from "@/utils/parameterConverter";
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { getDocumentLoaderByCode, type DocumentLoader } from "@/services/configuration/documentLoaderApi";
import { getLocalEmbeddingModels, type EmbeddingModel } from "@/services/configuration/embeddingModelApi";

const toast = useToast();
const router = useRouter();

const PIPELINE_STEPS = [
  { id: 'load', title: '文档加载', path: '/pipeline/document-load' },
  { id: 'chunk', title: '文档切块', path: '/pipeline/document-chunk' },
  { id: 'embed', title: '文档嵌入', path: '/pipeline/document-embed' },
  { id: 'store', title: '向量存储', path: '/pipeline/vector-store' },
]

// 嵌入模型相关
const embeddingModels = ref<EmbeddingModel[]>([]);
const loadingEmbeddingModels = ref(false);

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

// 侧边栏参数关键词（需要独立展示的复杂参数，如分段标识、层级识别等）
const SIDE_PARAM_KEYWORDS = [
  'separators',          // 分段标识符
  'delimiter',           // 分隔符
  'headers_to_split_on', // 层级识别配置 (Markdown标题)
  'selectors',           // CSS/HTML 选择器
  'sections',            // 章节配置
  'levels',              // 层级深度
  'rules'                // 通用规则
];

// 计算主区域参数（左侧）
const mainParameters = computed(() => {
  if (!selectedChunkStrategy.value?.parameters) return [];
  const params = selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[];

  // 特殊处理：语义切块策略的 embedding_model 参数需要转换为动态下拉选择
  const processedParams = params.map(p => {
    // 当选择语义切块策略时，将 embedding_model 参数改为 select 组件
    if (selectedChunkStrategy.value?.strategy_code === 'semantic' && p.name === 'embedding_model') {
      return {
        ...p,
        widget: 'select' as const,
        options: embeddingModels.value.map(model => ({
          label: `${model.provider_display_name} - ${model.model_display_name}`,
          value: model.model_name,
          desc: model.description || `${model.provider} 本地模型，支持维度: ${model.dimensions.join(', ')}`,
        })),
        // 如果有默认值，保持不变；否则使用第一个模型作为默认值
        default: p.default || (embeddingModels.value.length > 0 ? embeddingModels.value[0].model_name : undefined),
        // 添加描述
        description: `选择本地嵌入模型用于语义切块。共 ${embeddingModels.value.length} 个本地模型可用。`,
      };
    }
    return p;
  });

  return processedParams.filter(p =>
    !SIDE_PARAM_KEYWORDS.some(k => p.name.toLowerCase().includes(k))
  );
});

// 计算侧边区域参数（右侧：分段符、层级配置等）
const sideParameters = computed(() => {
  if (!selectedChunkStrategy.value?.parameters) return [];
  const params = selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[];

  return params
    .filter(p => SIDE_PARAM_KEYWORDS.some(k => p.name.toLowerCase().includes(k)))
    .map(p => {
      // 特殊处理：headers_to_split_on 参数需要添加 children 定义
      if (p.name === 'headers_to_split_on' && p.type === 'array' && !p.children) {
        return {
          ...p,
          children: [
            {
              name: 'name',
              type: 'string',
              label: '层级名称',
              widget: 'input',
              default: '',
              required: true,
              placeholder: '例如：Header 1, Header 2, Header 3'
            },
            {
              name: 'symbol',
              type: 'string',
              label: 'Markdown 符号',
              widget: 'input',
              default: '',
              required: true,
              placeholder: '例如：#, ##, ###'
            }
          ]
        };
      }
      return p;
    });
});

// 计算已修改的参数数量 (简单比较，只计算第一层)
const modifiedParamsCount = computed(() => {
  if (!selectedChunkStrategy.value?.parameters) return 0;
  
  let count = 0;
  const defaultValues = extractDefaultValues(selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[]);
  
  for (const key in chunkStrategyParamsDict.value) {
    if (JSON.stringify(chunkStrategyParamsDict.value[key]) !== JSON.stringify(defaultValues[key])) {
      count++;
    }
  }
  return count;
});


// 切块结果
const chunkResult = ref<ChunkDocumentResponse['data'] | null>(null);
const loading = ref(false);

// 分页相关
const CHUNK_PAGE_SIZE_OPTIONS = [10, 20, 50]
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

// 获取chunk编号（考虑分页）
const getChunkNumber = (index: number) => {
  return (currentPage.value - 1) * pageSize.value + index + 1;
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
  } catch (_error: unknown) {
    let message = "加载文档列表失败";
    if (_error && typeof _error === "object" && "response" in _error) {
      const err = _error as { response?: { data?: { detail?: string } } };
      message = err.response?.data?.detail || message;
    }
    toast.error(message);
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
    }
  } catch (error: unknown) {
    // 获取加载器信息失败不影响切块策略加载
    console.warn("获取加载器信息失败:", error);
  }

  // 直接查询所有启用的切块策略（动态从数据库获取）
  loadingChunkStrategies.value = true;
  try {
    const strategyResponse = await getChunkStrategies(1, 100); // 获取前100个启用的策略
    if (strategyResponse.success && strategyResponse.data) {
      // 过滤出启用的策略
      chunkStrategies.value = strategyResponse.data.items.filter(s => s.is_enable);
      // 默认选中第一个
      if (chunkStrategies.value.length > 0) {
        selectedChunkStrategy.value = chunkStrategies.value[0];
        handleChunkStrategyChange();
      } else {
        toast.warning("没有可用的切块策略");
      }
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } } };
    toast.error(err.response?.data?.detail || "加载切块策略列表失败");
  } finally {
    loadingChunkStrategies.value = false;
  }
};

// 处理切块策略变更
const handleChunkStrategyChange = async () => {
  if (!selectedChunkStrategy.value) {
    chunkStrategyParamsDict.value = {};
    return;
  }

  // 如果选择的是语义切块策略，加载本地嵌入模型列表
  if (selectedChunkStrategy.value.strategy_code === 'semantic') {
    await loadEmbeddingModels();
  }

  // 初始化切块策略参数：从参数定义中提取默认值
  if (selectedChunkStrategy.value.parameters && Array.isArray(selectedChunkStrategy.value.parameters) && selectedChunkStrategy.value.parameters.length > 0) {
    chunkStrategyParamsDict.value = extractDefaultValues(
      selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[]
    );
  } else {
    chunkStrategyParamsDict.value = {};
  }
};

// 加载本地嵌入模型列表
const loadEmbeddingModels = async () => {
  // 如果已经加载过，且列表不为空，则跳过
  if (embeddingModels.value.length > 0) {
    return;
  }

  loadingEmbeddingModels.value = true;
  try {
    const response = await getLocalEmbeddingModels(1, 100);
    if (response.success && response.data) {
      embeddingModels.value = response.data.items;
    } else {
      toast.error("加载嵌入模型列表失败");
    }
  } catch (_error: unknown) {
    let message = "加载嵌入模型列表失败";
    if (_error && typeof _error === "object" && "response" in _error) {
      const err = _error as { response?: { data?: { detail?: string } } };
      message = err.response?.data?.detail || message;
    }
    toast.error(message);
  } finally {
    loadingEmbeddingModels.value = false;
  }
};

// 重置切块策略参数（未使用，保留以备将来使用）
// const resetChunkStrategyParams = () => {
//   if (selectedChunkStrategy.value?.parameters) {
//     chunkStrategyParamsDict.value = extractDefaultValues(
//       selectedChunkStrategy.value.parameters as ParameterDefinition[]
//     );
//     toast.success("已重置为默认参数");
//   }
// };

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
      selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[]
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
      toast.success("文档切块成功");
    } else {
      toast.error(response.message || "文档切块失败");
    }
  } catch (_error: unknown) {
    let message = "文档切块失败";
    if (_error && typeof _error === "object" && "response" in _error) {
      const err = _error as { response?: { data?: { detail?: string } } };
      message = err.response?.data?.detail || message;
    }
    toast.error(message);
  } finally {
    loading.value = false;
  }
};

// 组件挂载时加载文档列表
onMounted(() => {
  loadDocuments();
});
</script>
