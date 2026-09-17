<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="向量嵌入"
      subtitle="把切块文档向量化，准备写入向量数据库"
    />

    <!-- 主内容区域 -->
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
    <!-- 左侧功能区 -->
    <div class="w-80 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        向量嵌入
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
          <div v-if="embeddingProgress" class="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-gray-500">
            <span>吞吐：{{ formatThroughput(embeddingProgress.throughputPerSecond) }}</span>
            <span>已耗时：{{ formatDuration(embeddingProgress.elapsedMs) }}</span>
            <span>预计剩余：{{ formatEta(embeddingProgress.etaSeconds) }}</span>
            <span v-if="embeddingProgress.retryCount">重试：{{ embeddingProgress.retryCount }} 次</span>
            <span v-else-if="embeddingProgress.concurrency">并发：{{ embeddingProgress.concurrency }}</span>
          </div>
          <p class="text-[11px] leading-5 text-gray-500 mt-2">离开或关闭页面不会中断任务，回来后会继续显示进度。</p>
        </div>
      </div>
    </div>

    <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden">
      <EmbeddedDocumentList ref="listRef" />
    </div>
    <Dialog v-model:visible="showResultDialog" title="嵌入完成">
      <p class="text-sm text-gray-700">{{ resultSummary }}</p>
      <template #footer>
        <button class="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg" @click="showResultDialog = false">知道了</button>
      </template>
    </Dialog>
    </div>
  </div>
</template>

<script setup lang="ts">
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
    resultSummary.value = '嵌入已完成，可在右侧列表查看记录。'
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
