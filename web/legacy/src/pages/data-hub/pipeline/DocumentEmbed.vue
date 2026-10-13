<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="向量嵌入"
      subtitle="把切块文档向量化，准备写入向量数据库"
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
            @click="showEmbedDialog = true"
            class="btn btn-primary flex items-center gap-1.5"
          >
            <Sparkles class="w-4 h-4" />
            <span>新建嵌入任务</span>
          </button>
        </div>
      </template>
    </PageHead>

    <!-- 主内容区域：全宽分页列表 -->
    <div class="flex flex-col flex-1 min-h-0 px-6 pb-6">
      <!-- 运行中任务提示条 -->
      <div
        v-if="loading && embeddingProgress"
        class="mb-3 p-3 bg-indigo-50 border border-indigo-200 rounded-lg flex items-center justify-between gap-4 cursor-pointer hover:bg-indigo-100/60 transition-colors shrink-0"
        @click="showEmbedDialog = true"
      >
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="relative flex h-3 w-3 shrink-0">
            <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
            <span class="relative inline-flex rounded-full h-3 w-3 bg-indigo-600"></span>
          </span>
          <span class="text-sm font-medium text-indigo-900 truncate">
            向量嵌入任务执行中 ({{ embeddingProgress.current }}/{{ embeddingProgress.total }})
          </span>
          <span class="text-xs font-semibold text-indigo-700 bg-indigo-100 px-2 py-0.5 rounded-full shrink-0">
            {{ embeddingProgress.percent }}%
          </span>
        </div>
        <div class="flex items-center gap-3 shrink-0">
          <div class="w-32 bg-indigo-200 rounded-full h-2 overflow-hidden">
            <div
              class="bg-indigo-600 h-2 rounded-full transition-all duration-300"
              :style="{ width: embeddingProgress.percent + '%' }"
            ></div>
          </div>
          <span class="text-xs text-indigo-700 hover:text-indigo-900 font-medium">查看进度</span>
        </div>
      </div>

      <!-- 嵌入记录列表 -->
      <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden">
        <EmbeddedDocumentList ref="listRef" />
      </div>
    </div>

    <!-- 向量嵌入弹窗 -->
    <Dialog
      v-model:visible="showEmbedDialog"
      title="新建向量嵌入"
      width="max-w-4xl"
    >
      <div class="space-y-4 py-1">
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <!-- 左：① 选择待嵌入切块文档 -->
          <div class="space-y-2">
            <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">1</span>
              选择待嵌入切块文档
            </h5>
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
            <div v-if="selectedChunkedDocument" class="text-xs text-gray-600 bg-gray-50 border border-gray-200 rounded-md px-3 py-2 truncate">
              <span class="font-medium text-gray-900">{{ selectedChunkedDocument.chunk_name }}</span>
              <span class="text-gray-400 mx-1.5">·</span>
              <span>{{ selectedChunkedDocument.total }} 个切块</span>
              <span class="text-gray-400 mx-1.5">·</span>
              <span>{{ selectedChunkedDocument.doc_size ? formatFileSize(selectedChunkedDocument.doc_size) : '-' }}</span>
            </div>
            <p v-else-if="!loadingChunkedDocuments" class="text-xs text-gray-400 leading-relaxed">
              请选择已完成切块的文档；文档需先在「文档切块」中完成切块。
            </p>
          </div>

          <!-- 右：② 嵌入模型与参数 -->
          <div class="space-y-3 lg:border-l lg:border-gray-100 lg:pl-5">
            <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">2</span>
              嵌入模型与参数
            </h5>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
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
              <div>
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
            </div>

            <p
              v-if="selectedModel && selectedModel.description"
              class="text-xs text-gray-500 leading-relaxed bg-gray-50 p-2 rounded border border-gray-200"
            >
              {{ selectedModel.description }}
            </p>

            <div v-if="selectedModel" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div class="space-y-1.5">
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
                <p class="text-[11px] text-gray-500">
                  默认值: {{ selectedModel.dimensions[0] }}
                </p>
              </div>
              <div class="space-y-1.5">
                <label class="text-xs text-gray-600">最大输入长度</label>
                <input
                  v-model.number="maxInputLength"
                  type="number"
                  :min="1"
                  :max="selectedModel.max_input_length || undefined"
                  class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
                  placeholder="留空使用默认值"
                />
                <p class="text-[11px] text-gray-500">
                  <span v-if="selectedModel.max_input_length">
                    最大值: {{ selectedModel.max_input_length }}
                  </span>
                  <span v-else>无限制</span>
                </p>
              </div>
            </div>
          </div>
        </div>

        <!-- 嵌入进度（任务执行中全宽展示） -->
        <div v-if="loading && embeddingProgress" class="space-y-2 p-3 bg-indigo-50/50 rounded-lg border border-indigo-100">
          <div class="flex items-center justify-between text-xs text-gray-600 font-medium">
            <span>嵌入进度</span>
            <span>
              {{ embeddingProgress.current }}/{{ embeddingProgress.total }}
              <span v-if="embeddingProgress.total">（{{ embeddingProgress.percent }}%）</span>
            </span>
          </div>
          <div class="w-full h-2 bg-gray-200 rounded-full overflow-hidden">
            <div
              class="h-full bg-indigo-600 transition-all duration-300"
              :style="{ width: embeddingProgress.percent + '%' }"
            ></div>
          </div>
          <div class="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-gray-500 pt-1">
            <span>吞吐：{{ formatThroughput(embeddingProgress.throughputPerSecond) }}</span>
            <span>已耗时：{{ formatDuration(embeddingProgress.elapsedMs) }}</span>
            <span>预计剩余：{{ formatEta(embeddingProgress.etaSeconds) }}</span>
            <span v-if="embeddingProgress.retryCount">重试：{{ embeddingProgress.retryCount }} 次</span>
            <span v-else-if="embeddingProgress.concurrency">并发：{{ embeddingProgress.concurrency }}</span>
          </div>
          <p class="text-[11px] leading-4 text-gray-500 mt-1">离开或关闭弹窗不会中断任务，后台会继续处理。</p>
        </div>
      </div>

      <template #footer>
        <button
          class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
          @click="showEmbedDialog = false"
        >
          取消
        </button>
        <button
          class="btn btn-primary"
          :disabled="!canStartEmbedding || loading"
          @click="handleEmbedDocument"
        >
          {{ loading ? '嵌入中...' : '开始向量映射' }}
        </button>
      </template>
    </Dialog>

    <Dialog v-model:visible="showResultDialog" title="嵌入完成">
      <p class="text-sm text-gray-700">{{ resultSummary }}</p>
      <template #footer>
        <button class="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg" @click="showResultDialog = false">知道了</button>
      </template>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { Sparkles, RefreshCw } from "lucide-vue-next";
import {
  getChunkedDocuments,
  type ChunkedDocumentListItem,
} from "@/services/pipeline/chunkedDocumentApi";
import {
  getEmbeddingModels,
  type EmbeddingModel,
} from "@/services/ai-config/embeddingModelApi";
import { embedDocumentStream } from "@/services/pipeline/embeddingDocumentApi";
import PageHead from "@/components/ui/PageHead.vue";
import Dialog from "@/components/ui/Dialog.vue";
import EmbeddedDocumentList from "@/components/pipeline/lists/EmbeddedDocumentList.vue";
import { useToast } from "@/composables/useToast";
import { formatFileSize } from "@/utils/formatters";
import { useResumePipelineJob } from "@/composables/useResumePipelineJob";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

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
const showEmbedDialog = ref(false);
const showResultDialog = ref(false);
const resultSummary = ref("");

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
type EmbeddingProgress = {
  current: number
  total: number
  percent: number
  elapsedMs?: number
  throughputPerSecond?: number
  etaSeconds?: number
  retryCount?: number
  concurrency?: number
}

const embeddingProgress = ref<EmbeddingProgress | null>(null);
let streamAbortController: AbortController | null = null;

const applyEmbedStreamEvent = (event: {
  type?: string
  total?: number
  current?: number
  elapsed_ms?: number
  throughput_per_second?: number
  eta_seconds?: number
  retry_count?: number
  concurrency?: number
  data?: unknown
  message?: string
}) => {
  if (event.type === 'started') {
    embeddingProgress.value = { current: 0, total: event.total || 0, percent: 0 }
    return
  }
  if (event.type === 'preprocessing' || event.type === 'batch' || event.type === 'progress') {
    const total = event.total || 0
    const current = event.current || 0
    embeddingProgress.value = {
      current,
      total,
      percent: total > 0 ? Math.round((current / total) * 100) : 0,
      elapsedMs: event.elapsed_ms,
      throughputPerSecond: event.throughput_per_second,
      etaSeconds: event.eta_seconds,
      retryCount: event.retry_count,
      concurrency: event.concurrency,
    }
    return
  }
  if (event.type === 'done') {
    if (event.data) embedResult.value = event.data as typeof embedResult.value
    toast.success('向量嵌入成功')
    resultSummary.value = '嵌入已完成，可在下方列表查看记录。'
    showEmbedDialog.value = false
    showResultDialog.value = true
    listRef.value?.refresh()
    return
  }
  if (event.type === 'error') {
    toast.error(event.message || '向量嵌入失败')
  }
}

const { resume: resumeEmbedJob } = useResumePipelineJob(
  'embed',
  applyEmbedStreamEvent,
  (job) => {
    loading.value = true
    const current = Number(job.progress?.current || 0)
    const total = Number(job.progress?.total || 0)
    embeddingProgress.value = {
      current,
      total,
      percent: total > 0 ? Math.round((current / total) * 100) : Number(job.progress?.value || 0),
      elapsedMs: Number(job.progress?.elapsed_ms || 0) || undefined,
      throughputPerSecond: Number(job.progress?.throughput_per_second || 0) || undefined,
      etaSeconds: Number(job.progress?.eta_seconds || 0) || undefined,
      retryCount: Number(job.progress?.retry_count || 0) || undefined,
      concurrency: Number(job.progress?.concurrency || 0) || undefined,
    }
  },
)

onBeforeUnmount(() => {
  streamAbortController?.abort()
});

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

const formatDuration = (milliseconds?: number) => {
  if (!milliseconds || milliseconds < 1000) return '计算中'
  const seconds = Math.round(milliseconds / 1000)
  const minutes = Math.floor(seconds / 60)
  return minutes ? `${minutes}分${seconds % 60}秒` : `${seconds}秒`
}

const formatThroughput = (value?: number) => (
  value && value > 0 ? `${value.toFixed(1)} 块/秒` : '计算中'
)

const formatEta = (seconds?: number) => (
  seconds && seconds > 0 ? formatDuration(seconds * 1000) : '计算中'
)

;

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
      applyEmbedStreamEvent(event);
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } } };
    toast.error(err.response?.data?.detail || "向量嵌入失败");
  } finally {
    loading.value = false;
  }
};

// 组件挂载时加载数据
onMounted(() => {
  loadEmbeddingModels();
  loadChunkedDocuments();
  void (async () => {
    try {
      await resumeEmbedJob();
    } finally {
      loading.value = false;
    }
  })();
});
</script>
