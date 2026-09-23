<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="文档加载"
      :subtitle="pageSubtitle"
    >
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="handleRefresh"
            :disabled="isRefreshing"
            class="btn flex items-center gap-1.5"
          >
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': isRefreshing }" />
            <span>{{ isRefreshing ? '刷新中...' : '刷新' }}</span>
          </button>
          <button
            @click="showLoadDialog = true"
            class="btn btn-primary flex items-center gap-1.5"
          >
            <Upload class="w-4 h-4" />
            <span>上传并加载文档</span>
          </button>
        </div>
      </template>
    </PageHead>

    <!-- 主内容区域：全宽分页列表 -->
    <div class="flex flex-col flex-1 min-h-0 px-6 pb-6">
      <!-- 运行中任务提示条 -->
      <div
        v-if="isStreaming || (loading && streamProgress > 0)"
        class="mb-3 p-3 bg-blue-50 border border-blue-200 rounded-lg flex items-center justify-between gap-4 cursor-pointer hover:bg-blue-100/60 transition-colors shrink-0"
        @click="showLoadDialog = true"
      >
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="relative flex h-3 w-3 shrink-0">
            <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
            <span class="relative inline-flex rounded-full h-3 w-3 bg-blue-600"></span>
          </span>
          <span class="text-sm font-medium text-blue-900 truncate">{{ streamMessage || '文档加载任务执行中...' }}</span>
          <span class="text-xs font-semibold text-blue-700 bg-blue-100 px-2 py-0.5 rounded-full shrink-0">{{ streamProgress }}%</span>
        </div>
        <div class="flex items-center gap-3 shrink-0">
          <div class="w-32 bg-blue-200 rounded-full h-2 overflow-hidden">
            <div
              class="bg-blue-600 h-2 rounded-full transition-all duration-300"
              :style="{ width: streamProgress + '%' }"
            ></div>
          </div>
          <span class="text-xs text-blue-700 hover:text-blue-900 font-medium">查看进度</span>
        </div>
      </div>

      <!-- 加载记录列表 -->
      <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden">
        <LoadedDocumentList ref="listRef" />
      </div>
    </div>

    <!-- 文档加载弹窗 -->
    <Dialog
      v-model:visible="showLoadDialog"
      title="文档加载"
      width="max-w-2xl"
    >
      <div class="space-y-4 py-1">
        <!-- 文件上传区域 -->
        <div class="space-y-3">
          <label class="text-sm font-semibold text-gray-700">待加载文件</label>
          <!-- 文件上传 -->
          <div v-if="!uploadedFile">
            <div
              class="border-2 border-dashed border-gray-300 rounded-md p-6 text-center hover:border-blue-400 hover:bg-blue-50 transition-colors cursor-pointer"
              @click="triggerFileInput"
              @dragover.prevent
              @drop.prevent="handleDrop"
            >
              <input
                ref="fileInputRef"
                type="file"
                class="hidden"
                :accept="fileAccept"
                @change="handleFileSelect"
              />
              <div class="flex flex-col items-center gap-2">
                <svg class="h-10 w-10 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                </svg>
                <span class="text-sm text-gray-600 font-medium">点击或拖拽上传文档</span>
                <span class="text-xs text-gray-400">支持常见的文本、办公文档及结构化数据格式</span>
              </div>
            </div>
          </div>

          <!-- 已选文件 -->
          <div v-if="uploadedFile" class="space-y-2">
            <div class="flex items-center justify-between">
              <span class="text-xs text-gray-500">已选择的文件</span>
              <button class="text-xs text-red-600 hover:text-red-700 font-medium" @click="clearFile">重新上传</button>
            </div>
            <div class="flex items-center gap-3 p-3 bg-gray-50 rounded-md border border-gray-200">
              <div class="flex-1 min-w-0">
                <p class="text-sm font-medium text-gray-900 truncate">{{ uploadedFile.name }}</p>
                <p class="text-xs text-gray-600 mt-0.5">{{ formatFileSize(uploadedFile.size) }} · {{ uploadedFile.extension.toUpperCase() }}</p>
              </div>
              <span class="text-xs font-medium px-2 py-1 bg-blue-100 text-blue-700 rounded">{{ uploadedFile.extension.toUpperCase() }}</span>
            </div>
          </div>

          <!-- 支持的格式列表 -->
          <div v-if="displayFileTypes.length" class="space-y-1.5">
            <p class="text-xs text-gray-500">
              支持 {{ displayFileTypes.length }} 种格式：
            </p>
            <div class="flex flex-wrap gap-1 max-h-24 overflow-y-auto">
              <span
                v-for="ext in displayFileTypes"
                :key="ext"
                class="inline-flex items-center px-1.5 py-0.5 rounded text-[11px] font-medium border"
                :class="isCurrentFileType(ext)
                  ? 'bg-blue-50 text-blue-700 border-blue-200'
                  : 'bg-gray-50 text-gray-600 border-gray-200'"
              >
                {{ formatExtLabel(ext) }}
              </span>
            </div>
          </div>
        </div>

        <!-- 加载器选择 -->
        <div v-if="loaders.length > 0" class="space-y-2 pt-3 border-t border-gray-100">
          <label class="text-sm font-semibold text-gray-700">选择加载器</label>

          <select
            v-model="selectedLoader"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-blue-500 focus:border-blue-500"
            @change="handleLoaderChange"
          >
            <option v-for="loader in loaders" :key="loader.loader_code" :value="loader">
              {{ loader.display_name }}
            </option>
          </select>

          <p v-if="selectedLoader && selectedLoader.description" class="text-xs text-gray-500">
            {{ selectedLoader.description }}
          </p>

          <!-- 参数配置按钮 -->
          <div
            v-if="selectedLoader && selectedLoader.parameters && selectedLoader.parameters.length > 0"
            class="pt-1 flex items-center justify-between"
          >
            <button
              class="px-3 py-1.5 text-xs border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50 transition-colors flex items-center gap-1.5"
              @click="showParamsDialog = true"
            >
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
              配置高级参数
            </button>
            <span v-if="modifiedParamsCount > 0" class="text-xs text-blue-600">已配置 {{ modifiedParamsCount }} 个自定义参数</span>
          </div>
        </div>

        <!-- 进度展示 -->
        <div v-if="isStreaming || (loading && streamProgress > 0)" class="space-y-2 p-3 bg-blue-50/50 rounded-lg border border-blue-100">
          <div class="flex items-center justify-between text-sm">
            <span class="font-medium text-gray-700">{{ streamMessage }}</span>
            <span class="text-blue-600 font-semibold">{{ streamProgress }}%</span>
          </div>
          <div class="w-full bg-gray-200 rounded-full h-2 overflow-hidden">
            <div
              class="bg-blue-600 h-2 rounded-full transition-all duration-300 ease-out"
              :style="{ width: streamProgress + '%' }"
            ></div>
          </div>
          <div v-if="streamTotalDocuments > 0" class="text-xs text-gray-500 text-center">
            已接收 {{ streamTotalDocuments }} 个文档
          </div>
          <p class="text-[11px] leading-4 text-gray-500">离开或关闭弹窗不会中断任务，后台会继续处理。</p>
        </div>
      </div>

      <template #footer>
        <button
          class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
          @click="showLoadDialog = false"
        >
          取消
        </button>
        <button
          class="btn btn-primary"
          :disabled="!uploadedFile || !selectedLoader || loading"
          @click="handleLoadDocument"
        >
          {{ loading ? '加载中...' : '开始加载' }}
        </button>
      </template>
    </Dialog>

    <!-- 参数配置弹窗 -->
    <Dialog
      v-model:visible="showParamsDialog"
      :title="selectedLoader?.display_name + ' 参数配置'"
      width="max-w-3xl"
    >
      <div v-if="selectedLoader">
         <div class="mb-4 bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm text-blue-800">
            <p class="font-semibold">加载器描述：</p>
            <p>{{ selectedLoader.description || '暂无描述' }}</p>
         </div>

         <ParameterForm
            :parameters="(selectedLoader.parameters as unknown as ParameterDefinition[]) || []"
            :model-value="loaderParamsDict as ParameterValue"
            @update:model-value="handleLoaderParamsUpdate"
          />
      </div>

      <template #footer>
         <button
            class="text-sm text-gray-600 hover:text-gray-800 hover:underline mr-auto"
            @click="resetLoaderParams"
          >
            重置为默认值
          </button>
         <button
            class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
            @click="showParamsDialog = false"
          >
            取消
          </button>
         <button
            class="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
            @click="showParamsDialog = false"
          >
            确定
          </button>
      </template>
    </Dialog>

    <Dialog v-model:visible="showResultDialog" title="加载完成">
      <p class="text-sm text-gray-700">{{ resultSummary }}</p>
      <p class="text-xs text-gray-500 mt-2">完整内容可在下方列表中打开详情。</p>
      <template #footer>
        <button class="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg" @click="showResultDialog = false">知道了</button>
      </template>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { Upload, RefreshCw } from "lucide-vue-next";
import type { ApiError } from "@/types/api";
import {
  getDocumentLoadersByFileExtension,
  getSupportedFileTypes,
  type DocumentLoader,
} from "@/services/configuration/documentLoaderApi";
import { loadDocumentStream } from "@/services/pipeline/loadDocumentApi";
import ParameterForm from "@/components/ui/ParameterForm.vue";
import Dialog from "@/components/ui/Dialog.vue";
import PageHead from "@/components/ui/PageHead.vue";
import LoadedDocumentList from "@/components/pipeline/lists/LoadedDocumentList.vue";
import { useToast } from "@/composables/useToast";
import type { ParameterDefinition, ParameterValue } from "@/types/parameter";
import { formatFileSize } from "@/utils/formatters";
import {
  convertParamsToBackendFormat,
  extractDefaultValues,
} from "@/utils/parameterConverter";
import { useResumePipelineJob } from "@/composables/useResumePipelineJob";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

const toast = useToast();
const listRef = ref<{ refresh: () => void } | null>(null);
const isRefreshing = ref(false);
const handleRefresh = async () => {
  isRefreshing.value = true;
  try {
    await listRef.value?.refresh();
  } finally {
    isRefreshing.value = false;
  }
};
const showLoadDialog = ref(false);
const showResultDialog = ref(false);
const resultSummary = ref("");

// 文件上传相关
const fileInputRef = ref<HTMLInputElement | null>(null);
const uploadedFile = ref<{
  name: string;
  size: number;
  extension: string;
  file: File;
} | null>(null);

// 文件类型信息（使用扩展名）
const fileExtension = ref<string>("");
const supportedFileTypes = ref<string[]>([]);

const EXT_DISPLAY_ORDER = [
  "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
  "txt", "md", "csv", "json", "jsonl", "xml", "yaml", "yml",
  "toml", "rtf", "log", "properties", "env",
];

const normalizeExt = (ext: string): string => ext.replace(/^\./, "").toLowerCase();

const formatExtLabel = (ext: string): string => normalizeExt(ext).toUpperCase();

const displayFileTypes = computed(() => {
  const unique = Array.from(new Set(supportedFileTypes.value.map(normalizeExt).filter(Boolean)));
  return unique.sort((a, b) => {
    const ai = EXT_DISPLAY_ORDER.indexOf(a);
    const bi = EXT_DISPLAY_ORDER.indexOf(b);
    if (ai === -1 && bi === -1) return a.localeCompare(b);
    if (ai === -1) return 1;
    if (bi === -1) return -1;
    return ai - bi;
  });
});

const fileAccept = computed(() =>
  displayFileTypes.value.map((ext) => `.${ext}`).join(",")
);

const pageSubtitle = computed(() => {
  if (!displayFileTypes.value.length) {
    return "上传文档并选择加载器";
  }
  return `上传文档并选择加载器 — 支持 ${displayFileTypes.value.length} 种格式`;
});

const isCurrentFileType = (ext: string): boolean =>
  Boolean(fileExtension.value) && normalizeExt(fileExtension.value) === normalizeExt(ext);

const isSupportedExtension = (ext: string): boolean => {
  if (!displayFileTypes.value.length) return true;
  return displayFileTypes.value.includes(normalizeExt(ext));
};

const fetchSupportedFileTypes = async () => {
  try {
    const response = await getSupportedFileTypes();
    if (response.success && Array.isArray(response.data)) {
      supportedFileTypes.value = response.data;
    }
  } catch (error: unknown) {
    const apiError = error as ApiError;
    toast.error(apiError.message || "获取支持的文件类型失败");
  }
};

onMounted(() => {
  void fetchSupportedFileTypes();
  void (async () => {
    try {
      await resumeLoadJob();
    } finally {
      loading.value = false;
      isStreaming.value = false;
    }
  })();
});

// 加载器相关
const loaders = ref<DocumentLoader[]>([]);
const selectedLoader = ref<DocumentLoader | null>(null);
const loadingLoaders = ref(false);

// 参数编辑相关
const loaderParamsDict = ref<Record<string, unknown>>({});
const showParamsDialog = ref<boolean>(false);

// 计算已修改的参数数量 (简单比较，只计算第一层)
const modifiedParamsCount = computed(() => {
  if (!selectedLoader.value?.parameters) return 0;

  let count = 0;
  const defaultValues = extractDefaultValues(selectedLoader.value.parameters as unknown as ParameterDefinition[]);

  for (const key in loaderParamsDict.value) {
    if (JSON.stringify(loaderParamsDict.value[key]) !== JSON.stringify(defaultValues[key])) {
      count++;
    }
  }
  return count;
});

// 加载结果
interface LoadResultMetadata {
  total_documents?: number;
  file_name?: string;
  file_id?: string;
  file_type?: string;
  file_size?: number;
  loader_name?: string;
  load_duration?: number;
  timestamp?: string;
  loader_params?: Record<string, unknown>;
}
interface LoadResult {
  metadata: LoadResultMetadata;
  documents?: Array<{ content: string }>;
}
const loadResult = ref<LoadResult | null>(null);
const loading = ref(false);
let streamAbortController: AbortController | null = null;

onBeforeUnmount(() => {
  streamAbortController?.abort()
});

// 流式加载状态
const streamProgress = ref(0);
const streamMessage = ref("");
const streamDocuments = ref<Array<{ content: string; metadata?: Record<string, unknown> }>>([]);
interface StreamMetadata {
  doc_name?: string;
  loading?: {
    loading_duration?: number;
    loading_name?: string;
    total?: number;
  };
  doc_id?: string;
  doc_category?: string;
  doc_size?: number;
  timestamp?: string;
}
const streamMetadata = ref<StreamMetadata | null>(null);
const streamTotalDocuments = ref(0);
const isStreaming = ref(false);

const applyLoadStreamEvent = (event: {
  type?: string
  value?: number
  message?: string
  documents?: Array<{ content: string; metadata?: Record<string, unknown> }>
  metadata?: StreamMetadata
  total_documents?: number
  load_duration?: number
}) => {
  if (event.type === 'progress') {
    streamProgress.value = event.value || 0
    streamMessage.value = event.message || ''
  } else if (event.type === 'document_batch' && event.documents) {
    streamDocuments.value.push(...event.documents)
    streamTotalDocuments.value = streamDocuments.value.length
  } else if (event.type === 'done') {
    if (event.metadata) streamMetadata.value = event.metadata
    streamProgress.value = 100
    const total = event.total_documents || event.metadata?.loading?.total || 0
    const duration = event.load_duration || event.metadata?.loading?.loading_duration || 0
    streamMessage.value = `加载完成！共 ${total} 个文档，耗时 ${duration} 秒`
    toast.success(`文档加载成功！共 ${total} 个文档`)
    resultSummary.value = `共 ${total} 个文档，耗时 ${duration} 秒`
    showLoadDialog.value = false
    showResultDialog.value = true
    listRef.value?.refresh()
  } else if (event.type === 'error') {
    toast.error(event.message || '文档加载失败')
  }
}

const { resume: resumeLoadJob } = useResumePipelineJob(
  'load',
  applyLoadStreamEvent,
  (job) => {
    isStreaming.value = true
    loading.value = true
    streamProgress.value = Number(job.progress?.value || 0)
    streamMessage.value = job.progress?.message || '后台任务进行中...'
  },
)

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

  if (!extension || !isSupportedExtension(extension)) {
    toast.warning(
      extension
        ? `不支持扩展名 "${extension}"，请上传已列出的文档类型`
        : "无法识别文件类型，请上传已列出的文档类型"
    );
    if (fileInputRef.value) {
      fileInputRef.value.value = "";
    }
    return;
  }

  uploadedFile.value = {
    name: file.name,
    size: file.size,
    extension: extension,
    file: file,
  };

  // 重置所有状态
  fileExtension.value = extension;
  loaders.value = [];
  selectedLoader.value = null;
  resetAllStates();

  // 根据文件扩展名获取加载器列表
  await loadLoadersByFileExtension(extension);
};

// 根据文件扩展名加载加载器列表
const loadLoadersByFileExtension = async (fileExtension: string) => {
  loadingLoaders.value = true;
  try {
    const response = await getDocumentLoadersByFileExtension(fileExtension);
    if (response.success && response.data) {
      loaders.value = response.data;
      // 默认选中第一个
      if (response.data.length > 0) {
        selectedLoader.value = response.data[0];
        await handleLoaderChange();
      } else {
        toast.warning(`没有支持扩展名 "${fileExtension}" 的加载器`);
      }
    }
  } catch (error: unknown) {
    const apiError = error as ApiError;
    toast.error(apiError.response?.data?.detail || apiError.message || "加载加载器列表失败");
  } finally {
    loadingLoaders.value = false;
  }
};

// 处理加载器变更
const handleLoaderChange = async () => {
  if (!selectedLoader.value) {
    loaderParamsDict.value = {};
    return;
  }

  // 初始化加载器参数：从参数定义中提取默认值
  if (selectedLoader.value.parameters && Array.isArray(selectedLoader.value.parameters) && selectedLoader.value.parameters.length > 0) {
    loaderParamsDict.value = extractDefaultValues(
      selectedLoader.value.parameters as unknown as ParameterDefinition[]
    );
  } else {
    loaderParamsDict.value = {};
  }
};

// 重置加载器参数
const resetLoaderParams = () => {
  if (selectedLoader.value?.parameters) {
    loaderParamsDict.value = extractDefaultValues(
      selectedLoader.value.parameters as unknown as ParameterDefinition[]
    );
    toast.success("已重置为默认参数");
  }
};

// 处理加载器参数更新
const handleLoaderParamsUpdate = (value: Record<string, unknown>) => {
  loaderParamsDict.value = value as Record<string, unknown>;
};

// 清除文件
const clearFile = () => {
  uploadedFile.value = null;
  fileExtension.value = "";
  loaders.value = [];
  selectedLoader.value = null;
  loaderParamsDict.value = {};
  resetAllStates();
};

// 获取文件扩展名的颜色类（未使用，保留以备将来使用）
// const getFileExtensionColorClass = (ext: string): string => {
//   const extLower = ext.toLowerCase();
//   const colorMap: Record<string, string> = {
//     pdf: "bg-red-100 text-red-700 border-red-200",
//     doc: "bg-blue-100 text-blue-700 border-blue-200",
//     docx: "bg-blue-100 text-blue-700 border-blue-200",
//     xls: "bg-green-100 text-green-700 border-green-200",
//     xlsx: "bg-green-100 text-green-700 border-green-200",
//     ppt: "bg-orange-100 text-orange-700 border-orange-200",
//     pptx: "bg-orange-100 text-orange-700 border-orange-200",
//     txt: "bg-gray-100 text-gray-700 border-gray-200",
//     md: "bg-gray-100 text-gray-700 border-gray-200",
//     csv: "bg-green-100 text-green-700 border-green-200",
//     json: "bg-purple-100 text-purple-700 border-purple-200",
//     xml: "bg-indigo-100 text-indigo-700 border-indigo-200",
//     yaml: "bg-purple-100 text-purple-700 border-purple-200",
//     yml: "bg-purple-100 text-purple-700 border-purple-200",
//   };
//
//   return colorMap[extLower] || "bg-gray-100 text-gray-700 border-gray-200";
// };

// 处理文档加载（流式）
const handleLoadDocument = async () => {
  if (!uploadedFile.value || !selectedLoader.value) {
    return;
  }

  // 转换加载器参数（使用通用工具函数）
  let loaderParams: Record<string, unknown> | undefined;
  if (
    Object.keys(loaderParamsDict.value).length > 0 &&
    selectedLoader.value?.parameters
  ) {
    loaderParams = convertParamsToBackendFormat(
      loaderParamsDict.value as ParameterValue,
      selectedLoader.value.parameters as unknown as ParameterDefinition[]
    );

    // Special handling for 'languages' parameter if it exists
    if (loaderParams && typeof loaderParams.languages === 'string') {
      loaderParams.languages = loaderParams.languages.split(',').map((s: string) => s.trim()).filter(Boolean);
    }

    // 如果转换后为空对象，则设为 undefined
    if (Object.keys(loaderParams).length === 0) {
      loaderParams = undefined;
    }
  }

  // 重置流式状态
  isStreaming.value = true;
  streamProgress.value = 0;
  streamMessage.value = "开始加载...";
  streamDocuments.value = [];
  streamMetadata.value = null;
  streamTotalDocuments.value = 0;
  loading.value = true;

  streamAbortController = new AbortController();
  try {
    // 使用流式 API；上传阶段用 axios onUploadProgress 驱动横幅，
    // 大文件不再在"点击→任务建立"之间无反馈
    for await (const event of loadDocumentStream(
      {
        file: uploadedFile.value.file,
        loader_id: selectedLoader.value.loader_code,
        loader_params: loaderParams,
      },
      10,  // 每批 10 个文档
      streamAbortController.signal,
      (percent) => {
        streamMessage.value = `正在上传文件… ${percent}%`;
      }
    )) {
      applyLoadStreamEvent(event);
    }

  } catch (error: unknown) {
    const apiError = error as ApiError;
    toast.error(apiError.message || "文档加载失败");
  } finally {
    loading.value = false;
    isStreaming.value = false;
  }
};

// 重置所有状态
const resetAllStates = () => {
  loadResult.value = null;
  isStreaming.value = false;
  streamProgress.value = 0;
  streamMessage.value = "";
  streamDocuments.value = [];
  streamMetadata.value = null;
  streamTotalDocuments.value = 0;
};
</script>
