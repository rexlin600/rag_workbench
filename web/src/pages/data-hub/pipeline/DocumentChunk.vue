<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="文档切块"
      subtitle="选择切块策略，将加载后的文档分割为可嵌入的片段"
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
            @click="showChunkDialog = true"
            class="btn btn-primary flex items-center gap-1.5"
          >
            <Scissors class="w-4 h-4" />
            <span>新建切块任务</span>
          </button>
        </div>
      </template>
    </PageHead>

    <!-- 主内容区域：全宽分页列表 -->
    <div class="flex flex-col flex-1 min-h-0 px-6 pb-6">
      <!-- 运行中任务提示条 -->
      <div
        v-if="isStreaming || streamProgress > 0"
        class="mb-3 p-3 bg-indigo-50 border border-indigo-200 rounded-lg flex items-center justify-between gap-4 cursor-pointer hover:bg-indigo-100/60 transition-colors shrink-0"
        @click="showChunkDialog = true"
      >
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="relative flex h-3 w-3 shrink-0">
            <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
            <span class="relative inline-flex rounded-full h-3 w-3 bg-indigo-600"></span>
          </span>
          <span class="text-sm font-medium text-indigo-900 truncate">{{ streamMessage || '文档切块任务执行中...' }}</span>
          <span class="text-xs font-semibold text-indigo-700 bg-indigo-100 px-2 py-0.5 rounded-full shrink-0">{{ streamProgress }}%</span>
        </div>
        <div class="flex items-center gap-3 shrink-0">
          <div class="w-32 bg-indigo-200 rounded-full h-2 overflow-hidden">
            <div
              class="bg-indigo-600 h-2 rounded-full transition-all duration-300"
              :style="{ width: streamProgress + '%' }"
            ></div>
          </div>
          <span class="text-xs text-indigo-700 hover:text-indigo-900 font-medium">查看进度</span>
        </div>
      </div>

      <!-- 切块记录列表 -->
      <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden">
        <ChunkedDocumentList ref="listRef" />
      </div>
    </div>

    <!-- 新建文档切块：文档选择 + 策略参数 一屏配置 -->
    <Dialog
      v-model:visible="showChunkDialog"
      title="新建文档切块"
      width="max-w-6xl"
    >
      <div class="grid grid-cols-1 lg:grid-cols-5 gap-5 py-1">
        <!-- 左：文档 / 策略 / 基础参数 -->
        <div class="lg:col-span-2 space-y-3">
          <div class="space-y-2">
            <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center">1</span>
              选择待切块文档
            </h5>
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
            <div v-if="selectedDocument" class="text-xs text-gray-600 bg-gray-50 border border-gray-200 rounded-md px-3 py-2 truncate">
              <span class="font-medium text-gray-900">{{ selectedDocument.loading_name }}</span>
              <span class="text-gray-400 mx-1.5">·</span>
              <span>{{ selectedDocument.doc_size ? formatFileSize(selectedDocument.doc_size) : '-' }}</span>
              <span
                v-if="loaderInfo?.description"
                class="ml-1.5 text-gray-400 cursor-help"
                :title="loaderInfo.description"
              >ⓘ</span>
            </div>
            <p v-else-if="!loadingDocuments" class="text-xs text-gray-400 leading-relaxed">
              请选择要切块的文档；文档需先在「文档加载」中完成加载。
            </p>
          </div>

          <div class="space-y-2 pt-2 border-t border-gray-100">
            <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center">2</span>
              切块策略
            </h5>
            <select
              v-model="selectedChunkStrategy"
              class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
              @change="handleChunkStrategyChange"
              :disabled="!selectedDocument || availableChunkStrategies.length === 0"
            >
              <option :value="null">{{ selectedDocument ? '请选择策略' : '请先选择上方文档' }}</option>
              <option
                v-for="strategy in availableChunkStrategies"
                :key="strategy.strategy_code"
                :value="strategy"
              >
                {{ strategy.display_name }}
              </option>
            </select>
            <p
              v-if="selectedChunkStrategy"
              class="text-xs text-gray-500 leading-relaxed"
            >
              {{ strategyBanner }}
            </p>
          </div>

          <div v-if="mainParameters.length > 0" class="space-y-2 pt-2 border-t border-gray-100">
            <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center">3</span>
              基础参数
            </h5>
            <!-- 递归切块：紧凑定制布局（数字参数并排一行，合并开关独占整行） -->
            <div v-if="isSimpleStrategy" class="bg-gray-50 rounded-lg border border-gray-200 p-3 space-y-2.5">
              <div class="grid grid-cols-2 gap-3">
                <div v-for="p in simpleNumberParams" :key="p.name">
                  <label class="block text-xs font-semibold text-gray-800">
                    {{ p.label }}
                    <span v-if="p.required" class="text-red-500 ml-0.5">*</span>
                  </label>
                  <input
                    type="number"
                    class="w-full mt-1 px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
                    :min="p.min"
                    :max="p.max"
                    :step="p.step"
                    :value="chunkStrategyParamsDict[p.name]"
                    @input="updateSimpleNumberParam(p.name, ($event.target as HTMLInputElement).value)"
                  />
                  <p class="text-[11px] text-gray-500 truncate mt-0.5" :title="p.description">{{ p.description }}</p>
                </div>
              </div>
              <div class="flex items-center gap-3 px-1">
                <label class="relative inline-flex items-center shrink-0 cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    :checked="!!chunkStrategyParamsDict['merge_chunks']"
                    @change="updateSimpleBoolParam('merge_chunks', ($event.target as HTMLInputElement).checked)"
                  />
                  <div class="relative w-10 h-5 rounded-full transition-colors duration-200 cursor-pointer peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-blue-300" :class="chunkStrategyParamsDict['merge_chunks'] ? 'bg-blue-600' : 'bg-gray-300'">
                    <div class="absolute top-[2px] left-[2px] w-4 h-4 bg-white border border-gray-200 rounded-full transition-transform duration-200 shadow" :class="chunkStrategyParamsDict['merge_chunks'] ? 'translate-x-5' : 'translate-x-0'"></div>
                  </div>
                </label>
                <div class="flex-1 min-w-0">
                  <p class="text-xs font-semibold text-gray-800 leading-4">合并过小的相邻块</p>
                  <p class="text-[11px] text-gray-500 truncate" :title="simpleMergeRule">{{ simpleMergeRule }}</p>
                </div>
              </div>
            </div>
            <!-- 其它策略：通用参数表单 -->
            <div v-else class="bg-gray-50 rounded-lg border border-gray-200 p-3">
              <ParameterForm
                :parameters="mainParameters"
                :model-value="chunkStrategyParamsDict"
                :cols="2"
                @update:model-value="handleChunkStrategyParamsUpdate"
              />
            </div>
          </div>
        </div>

        <!-- 右：高级配置（分隔符 / 层级等） -->
        <div class="lg:col-span-3 lg:border-l lg:border-gray-100 lg:pl-5 space-y-3 flex flex-col">
          <template v-if="sideParameters.length > 0">
            <div class="space-y-1">
              <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
                <span class="w-5 h-5 rounded-full bg-purple-100 text-purple-700 text-xs font-bold flex items-center justify-center">4</span>
                {{ sidePanelMeta.title }}
              </h5>
              <p v-if="sidePanelMeta.desc" class="text-[11px] text-purple-400">{{ sidePanelMeta.desc }}</p>
            </div>

            <div v-if="separatorPresets.length > 0" class="bg-purple-50/30 border border-purple-100 rounded-lg px-3 py-2.5 space-y-1.5">
              <div class="flex items-center justify-between">
                <p class="text-xs text-purple-600 font-medium">分隔符预设</p>
                <p class="text-[11px] text-purple-400">均为正则，点击填入并开启正则；悬停查看表达式</p>
              </div>
              <div class="space-y-1">
                <div v-for="groupObj in separatorPresetGroups" :key="groupObj.group" class="flex items-center gap-2">
                  <span class="w-[88px] shrink-0 text-[11px] font-semibold text-purple-500/80 text-right">{{ groupObj.group }}</span>
                  <div class="flex flex-wrap items-center gap-1 min-w-0">
                    <button
                      v-for="preset in groupObj.presets"
                      :key="preset.value"
                      type="button"
                      class="px-2 py-0.5 text-xs rounded-md border transition-colors whitespace-nowrap"
                      :class="chunkStrategyParamsDict[separatorParamName] === preset.value
                        ? 'bg-purple-600 text-white border-purple-600'
                        : 'bg-white text-purple-700 border-purple-200 hover:bg-purple-50'"
                      :title="preset.value"
                      @click="applyPreset(preset.value)"
                    >{{ preset.label }}</button>
                  </div>
                </div>
              </div>
            </div>

            <div class="bg-purple-50/50 rounded-lg border border-purple-200 p-3">
              <ParameterForm
                :parameters="sideParameters"
                :model-value="chunkStrategyParamsDict"
                :cols="1"
                @update:model-value="handleChunkStrategyParamsUpdate"
              />
            </div>

            <!-- 切分示例：用当前分隔符参数对文档开头实切，验证分割形式 -->
            <div
              v-if="isSimpleStrategy && canPreviewSeparator"
              class="bg-purple-50/30 border border-purple-100 rounded-lg px-3 py-2.5 space-y-1.5"
            >
              <div class="flex items-center justify-between gap-2">
                <p class="text-xs text-purple-600 font-medium">
                  切分示例
                  <span class="text-[11px] text-purple-400 font-normal">· 当前参数实切，验证分割形式</span>
                </p>
                <p v-if="previewResult" class="text-[11px] text-purple-400 shrink-0">
                  样本切出 {{ previewResult.sample_chunk_count }} 块
                </p>
              </div>
              <p v-if="previewLoading" class="text-[11px] text-purple-400">正在试切…</p>
              <p v-else-if="previewError" class="text-[11px] text-red-600 leading-4">{{ previewError }}</p>
              <div v-else-if="previewResult && previewResult.examples.length > 0" class="space-y-1.5">
                <div
                  v-for="ex in previewResult.examples"
                  :key="ex.index"
                  class="bg-white border border-purple-100 rounded-md px-2.5 py-1.5"
                >
                  <div class="flex items-center gap-1.5">
                    <span class="w-4 h-4 rounded-full bg-purple-100 text-purple-700 text-[10px] font-bold flex items-center justify-center shrink-0">{{ ex.index }}</span>
                    <span class="text-[11px] text-gray-500">第 {{ ex.index }} 块 · {{ ex.char_count }} 字</span>
                    <span v-if="ex.content_truncated" class="text-[10px] text-gray-400">（示例截取前 {{ ex.content.length }} 字）</span>
                  </div>
                  <p class="text-[11px] text-gray-700 leading-4 mt-1 break-words">{{ ex.content }}<span v-if="ex.content_truncated" class="text-purple-400">……</span></p>
                </div>
                <p class="text-[10px] text-gray-400 leading-4">
                  样本取自文档开头{{ previewResult.sample_truncated ? '（超长部分已截断）' : '' }}；正式切块按同一规则处理全部 {{ previewResult.source_item_count }} 条。
                </p>
              </div>
              <p v-else-if="previewResult" class="text-[11px] text-amber-600 leading-4">
                当前参数没有切出任何块，请检查分隔符是否与文档内容匹配。
              </p>
            </div>
          </template>
          <div v-else class="flex-1 flex items-center justify-center text-xs text-gray-300 min-h-[160px]">
            当前策略没有高级配置
          </div>
        </div>
      </div>

      <!-- 切块进度（任务执行中全宽展示） -->
      <div v-if="isStreaming || streamProgress > 0" class="mt-4 space-y-2 p-3 bg-indigo-50/50 rounded-lg border border-indigo-100">
        <div class="flex items-center justify-between text-sm">
          <span class="font-medium text-gray-700">{{ streamMessage }}</span>
          <span class="text-indigo-600 font-semibold">{{ streamProgress }}%</span>
        </div>
        <div class="w-full bg-gray-200 rounded-full h-2 overflow-hidden">
          <div
            class="bg-indigo-600 h-2 rounded-full transition-all duration-300 ease-out"
            :style="{ width: streamProgress + '%' }"
          ></div>
        </div>
        <p class="text-[11px] leading-4 text-gray-500">关闭弹窗不会中断任务，后台会继续处理；进度也可在列表上方横幅查看。</p>
      </div>

      <template #footer>
        <div class="flex items-center justify-between w-full gap-3">
          <button
            v-if="canValidateSeparator"
            class="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            :disabled="validatingSeparator"
            @click="handleValidateSeparator"
          >
            <svg v-if="!validatingSeparator" class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <svg v-else class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
            </svg>
            {{ validatingSeparator ? '验证中…' : '验证正则' }}
          </button>
          <span v-else />
          <div class="flex items-center gap-3">
            <button
              class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              @click="showChunkDialog = false"
            >
              取消
            </button>
            <button
              class="btn btn-primary flex items-center gap-1.5"
              :disabled="!selectedDocument || !selectedChunkStrategy || isStreaming"
              @click="handleChunkDocument"
            >
              <Scissors class="w-4 h-4" />
              <span>{{ isStreaming ? '切块中...' : '开始切块' }}</span>
            </button>
          </div>
        </div>
      </template>
    </Dialog>

    <Dialog v-model:visible="showResultDialog" title="切块完成">
      <p class="text-sm text-gray-700">{{ resultSummary }}</p>
      <p class="text-xs text-gray-500 mt-2">完整切块可在下方列表中打开详情。</p>
      <template #footer>
        <button class="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg" @click="showResultDialog = false">知道了</button>
      </template>
    </Dialog>

    <!-- 正则验证结果弹窗 -->
    <Dialog
      v-model:visible="showValidateDialog"
      title="正则验证结果"
      width="max-w-2xl"
    >
      <div v-if="separatorValidateError" class="flex items-start gap-3 bg-red-50 border border-red-200 rounded-lg px-4 py-3">
        <svg class="w-5 h-5 text-red-500 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
        <p class="text-sm text-red-700">{{ separatorValidateError }}</p>
      </div>

      <div v-else-if="separatorValidateResult" class="space-y-4">
        <!-- 统计摘要 -->
        <div class="grid grid-cols-3 gap-3">
          <div class="bg-indigo-50 border border-indigo-100 rounded-lg px-4 py-3 text-center">
            <p class="text-2xl font-bold text-indigo-700">{{ separatorValidateResult.match_count }}</p>
            <p class="text-xs text-indigo-500 mt-0.5">正则匹配次数</p>
          </div>
          <div class="bg-emerald-50 border border-emerald-100 rounded-lg px-4 py-3 text-center">
            <p class="text-2xl font-bold text-emerald-700">{{ separatorValidateResult.segment_count }}</p>
            <p class="text-xs text-emerald-500 mt-0.5">父块候选数</p>
          </div>
          <div class="bg-gray-50 border border-gray-200 rounded-lg px-4 py-3 text-center">
            <p class="text-2xl font-bold text-gray-700">{{ separatorValidateResult.total_chars.toLocaleString() }}</p>
            <p class="text-xs text-gray-400 mt-0.5">文档总字符数</p>
          </div>
        </div>

        <!-- 未匹配警告 -->
        <div
          v-if="separatorValidateResult.match_count === 0"
          class="flex items-start gap-3 bg-amber-50 border border-amber-200 rounded-lg px-4 py-3"
        >
          <svg class="w-5 h-5 text-amber-500 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
          </svg>
          <p class="text-sm text-amber-700">正则未匹配到任何位置，整篇文档将作为单个父块。建议检查正则表达式或切换切块模式。</p>
        </div>

        <!-- 前 N 段预览 -->
        <div v-if="separatorValidateResult.preview.length > 0">
          <h4 class="text-sm font-semibold text-gray-700 mb-2">
            前 {{ separatorValidateResult.preview.length }} 个父块预览
            <span class="text-xs font-normal text-gray-400 ml-1">（每段截取前 200 字符）</span>
          </h4>
          <div class="space-y-2">
            <div
              v-for="seg in separatorValidateResult.preview"
              :key="seg.index"
              class="border border-gray-200 rounded-lg p-3 hover:border-indigo-200 transition-colors"
            >
              <div class="flex items-center gap-2 mb-1.5">
                <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">{{ seg.index }}</span>
                <span class="text-xs font-medium text-gray-500">{{ seg.char_count.toLocaleString() }} 字符</span>
              </div>
              <pre class="text-xs text-gray-700 whitespace-pre-wrap break-words leading-relaxed bg-gray-50 rounded p-2">{{ seg.content_preview }}</pre>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end">
          <button
            class="px-5 py-2 text-sm font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 transition-colors"
            @click="showValidateDialog = false"
          >
            关闭
          </button>
        </div>
      </template>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { Scissors, RefreshCw } from "lucide-vue-next";
import {
  getChunkStrategies,
  type ChunkingStrategy,
} from "@/services/configuration/chunkStrategyApi";
import {
  getLoadedDocuments,
  type LoadedDocumentListItem,
} from "@/services/pipeline/loadedDocumentApi";
import { chunkDocumentStream, validateSeparator, previewSeparatorChunks, type ChunkDocumentResponse, type ValidateSeparatorResponse } from "@/services/pipeline/chunkDocumentApi";
import { getChunkedDocumentDetail } from "@/services/pipeline/chunkedDocumentApi";
import { getDocumentLoaderByCode, type DocumentLoader } from "@/services/configuration/documentLoaderApi";
import { getLocalEmbeddingModels, type EmbeddingModel } from "@/services/ai-config/embeddingModelApi";
import ParameterForm from "@/components/ui/ParameterForm.vue";
import Dialog from "@/components/ui/Dialog.vue";
import PageHead from "@/components/ui/PageHead.vue";
import ChunkedDocumentList from "@/components/pipeline/lists/ChunkedDocumentList.vue";
import { useToast } from "@/composables/useToast";
import { createLogger } from "@/utils/logger";
import type { ParameterDefinition } from "@/types/parameter";
import { formatFileSize } from "@/utils/formatters";
import {
  convertParamsToBackendFormat,
  extractDefaultValues,
} from "@/utils/parameterConverter";
import { useResumePipelineJob } from "@/composables/useResumePipelineJob";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

const logger = createLogger("DocumentChunk");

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
const showChunkDialog = ref(false);
const showResultDialog = ref(false);
const resultSummary = ref("");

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

const RECORD_STRATEGY_CODE = "record";
const RECORD_SOURCE_EXTENSIONS = new Set(["json", "jsonl", "csv", "xls", "xlsx"]);
const RECORD_SOURCE_LOADER_CODES = new Set([
  "json_loader",
  "jsonl_loader",
  "csv_loader",
  "unstructured_excel_loader",
]);

const normalizeFileExtension = (value?: string | null): string =>
  (value || "").replace(/^\./, "").trim().toLowerCase();

const supportsRecordChunk = computed(() => {
  const doc = selectedDocument.value;
  if (!doc) return false;
  if (RECORD_SOURCE_EXTENSIONS.has(normalizeFileExtension(doc.doc_category))) {
    return true;
  }
  return RECORD_SOURCE_LOADER_CODES.has((doc.loading_code || "").trim().toLowerCase());
});

const availableChunkStrategies = computed(() => {
  if (supportsRecordChunk.value) return chunkStrategies.value;
  return chunkStrategies.value.filter((strategy) => strategy.strategy_code !== RECORD_STRATEGY_CODE);
});

// 参数编辑相关
const chunkStrategyParamsDict = ref<Record<string, any>>({});

// ==================== 分隔符预设 ====================

interface SeparatorPreset { label: string; value: string }

interface SeparatorPresetGroup { group: string; presets: SeparatorPreset[] }

// 统一使用 \n(?=...) 前瞻写法：切分器按整段文本执行正则（无 MULTILINE），
// ^ 锚点在多行文本下只会命中开头；前瞻写法同时天然保留行首内容。
const NOVEL_CHAPTER_RE = '\\n(?=第[一二三四五六七八九十百千零0-9]+章)'
const NOVEL_HUI_RE = '\\n(?=第[一二三四五六七八九十百千零0-9]+回)'
const EN_CHAPTER_RE = '\\n(?=Chapter\\s+\\d+)'
const NOVEL_SEPARATORS = new Set([NOVEL_CHAPTER_RE, NOVEL_HUI_RE, EN_CHAPTER_RE])

const PARENT_CHILD_MODE_DEFAULTS: Record<string, { parent_chunk_size: number; parent_chunk_overlap: number }> = {
  recursive: { parent_chunk_size: 2048, parent_chunk_overlap: 0 },
  separator: { parent_chunk_size: 8000, parent_chunk_overlap: 0 },
  markdown_header: { parent_chunk_size: 8000, parent_chunk_overlap: 0 },
}

// 分场景预设库：均为正则，点击后自动填入并开启「按正则解析分隔符」
const PRESET_GROUPS: SeparatorPresetGroup[] = [
  {
    group: '新闻 · 时间线',
    presets: [
      { label: '新闻时间戳（按条切）', value: '\\n(?=20\\d{2}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}，正文：)' },
      { label: '日期开头（宽松）', value: '\\n(?=20\\d{2}[-/年]\\d{1,2}[-/月]\\d{1,2}[日]?)' },
      { label: '日志时间行', value: '\\n(?=\\[?20\\d{2}-\\d{2}-\\d{2}[ T]\\d{2}:\\d{2}:\\d{2}\\]?)' },
    ],
  },
  {
    group: '书籍 · 长文',
    presets: [
      { label: '小说章节', value: NOVEL_CHAPTER_RE },
      { label: '小说回目', value: NOVEL_HUI_RE },
      { label: '卷 / 部', value: '\\n(?=第[一二三四五六七八九十百千零0-9]+[卷部])' },
      { label: '英文 Chapter', value: EN_CHAPTER_RE },
    ],
  },
  {
    group: '法规 · 条款',
    presets: [
      { label: '法条', value: '\\n(?=第[一二三四五六七八九十百千零0-9]+条)' },
      { label: '法章', value: '\\n(?=第[一二三四五六七八九十百千零0-9]+章)' },
      { label: '法节', value: '\\n(?=第[一二三四五六七八九十百千零0-9]+节)' },
    ],
  },
  {
    group: '列表 · 条目',
    presets: [
      { label: '数字编号', value: '\\n(?=\\d{1,3}[.、．]\\s*)' },
      { label: '中文序号', value: '\\n(?=[（(]?[一二三四五六七八九十]{1,3}[）)、])' },
      { label: '问答对', value: '\\n(?=[问答QA][:：])' },
      { label: 'Markdown 标题', value: '\\n(?=#{1,6}\\s)' },
    ],
  },
  {
    group: '段落',
    presets: [
      { label: '空行分段', value: '\\n\\s*\\n' },
      { label: '单换行', value: '\\n' },
    ],
  },
];

const separatorParamName = computed(() =>
  selectedChunkStrategy.value?.strategy_code === 'simple' ? 'separators' : 'parent_separators'
);

// 按策略 / 父子切块模式筛选适用的预设分组
const separatorPresetGroups = computed<SeparatorPresetGroup[]>(() => {
  const params = selectedChunkStrategy.value?.parameters as unknown as any[] | undefined;
  const code = selectedChunkStrategy.value?.strategy_code;

  if (code === 'simple') {
    const hasSepParam = params?.some((p: any) => p.name === 'separators');
    return hasSepParam ? PRESET_GROUPS : [];
  }
  if (code === 'parent_child') {
    const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
    const hasSepParam = params?.some((p: any) => p.name === 'parent_separators');
    if (!hasSepParam) return [];
    if (mode === 'separator') {
      return PRESET_GROUPS.filter(g => ['新闻 · 时间线', '书籍 · 长文', '法规 · 条款'].includes(g.group));
    }
    return PRESET_GROUPS.filter(g => ['书籍 · 长文', '列表 · 条目'].includes(g.group));
  }
  return [];
});

const separatorPresets = computed<SeparatorPreset[]>(() =>
  separatorPresetGroups.value.flatMap(g => g.presets)
);

const applyPreset = (value: string) => {
  if (selectedChunkStrategy.value?.strategy_code === 'simple') {
    // 递归切块：预设均为正则，自动打开正则开关
    chunkStrategyParamsDict.value = {
      ...chunkStrategyParamsDict.value,
      separators: value,
      is_separator_regex: true,
    }
    return
  }
  const next: Record<string, any> = { ...chunkStrategyParamsDict.value, parent_separators: value }
  if (NOVEL_SEPARATORS.has(value)) {
    next.parent_chunk_size = Math.max(Number(next.parent_chunk_size) || 0, 8000)
    next.parent_chunk_overlap = 0
  }
  chunkStrategyParamsDict.value = next
}

function enrichChunkStrategyParams(
  params: ParameterDefinition[],
  strategyCode: string,
  current: Record<string, any>,
): ParameterDefinition[] {
  if (strategyCode === 'simple') {
    return params.map((p) => {
      if (p.name === 'chunk_size') {
        return {
          ...p,
          default: 800,
          step: 50,
          description: '单块字符数。中文知识库建议 600–1000；过长会稀释检索精度。',
        }
      }
      if (p.name === 'chunk_overlap') {
        return {
          ...p,
          default: 80,
          description: '相邻块重复的字数，避免句子被切断。建议约为块大小的 10%。',
        }
      }
      return p
    })
  }

  if (strategyCode !== 'parent_child') return params

  const mode = (current.parent_mode as string) || 'recursive'
  const structured = mode === 'separator' || mode === 'markdown_header'
  const rec = PARENT_CHILD_MODE_DEFAULTS[mode] || PARENT_CHILD_MODE_DEFAULTS.recursive

  return params.map((p) => {
    if (p.name === 'parent_mode') {
      return {
        ...p,
        label: '父层切分方式',
        description: '决定一章/一节如何变成父块。小说和法条请选「按结构分隔」。',
        options: [
          { label: '按长度递归（通用）', value: 'recursive', desc: '按父块大小切开，适合没有稳定章节标题的长文。' },
          { label: '按结构分隔（小说/法条）', value: 'separator', desc: '每处标题或条款开一个父块。一章、一条各成一块。' },
          { label: '按 Markdown 标题（手册）', value: 'markdown_header', desc: '按 # / ## / ### 切开，适合操作手册。' },
        ],
      }
    }
    if (p.name === 'parent_chunk_size') {
      return {
        ...p,
        default: rec.parent_chunk_size,
        max: 32000,
        step: 256,
        description: structured
          ? '单章/单条的上限。超过此值的 1.5 倍会再切开。小说一章 3000–5000 字建议填 8000。'
          : '递归切分时每个父块的目标大小。通用长文建议 2048。',
      }
    }
    if (p.name === 'parent_chunk_overlap') {
      return {
        ...p,
        default: 0,
        description: '相邻父块重复的字数。按章/条切时请保持 0，避免同一章入库两次。',
        disabled: structured,
        disabledReason: structured ? '按结构切分时父块互不重叠，已锁定为 0。' : undefined,
      }
    }
    if (p.name === 'child_chunk_size') {
      return {
        ...p,
        default: 640,
        min: 128,
        step: 64,
        description: '检索用的小块，约一段场景或几句对白。建议 512–800，过大会降低召回精度。',
      }
    }
    if (p.name === 'child_chunk_overlap') {
      return {
        ...p,
        default: 80,
        description: '相邻子块重复的字数，避免句子从中间切断。建议约为子块大小的 10%～15%。',
      }
    }
    if (p.name === 'parent_vector_mode') {
      return {
        ...p,
        widget: 'radio' as const,
        label: '父块向量怎么生成',
        description: '检索默认只打子块。这里只决定父块那条记录的向量从哪来，一般保持推荐项即可。',
        options: [
          {
            label: '用子块向量平均（推荐）',
            value: 'mean',
            desc: '不额外调用 Embedding。父块只用来回捞原文，不参与检索。',
          },
          {
            label: '单独再嵌一次整段父块',
            value: 'embed',
            desc: '把整章再送一次 Embedding，会多花一次调用。只在你要按整章检索时选用。',
          },
        ],
      }
    }
    if (p.name === 'parent_separators') {
      return {
        ...p,
        description: mode === 'separator'
          ? '每处匹配开启一个父块。小说用「第…章」，法规用「第…条」。先点预设，再点验证正则。'
          : '作为递归切分时优先尝试的分割点，未命中再按父块大小切开。',
      }
    }
    return p
  })
}

// ==================== 递归切块紧凑布局 ====================
const isSimpleStrategy = computed(() => selectedChunkStrategy.value?.strategy_code === 'simple');

// 基础参数中的数字项（块大小 / 重叠大小），并排一行渲染
const simpleNumberParams = computed<ParameterDefinition[]>(() =>
  mainParameters.value.filter((p) => p.type === 'number')
);

const simpleMergeRule =
  '开启：相邻片段依次拼接回一个块，直到达到块大小上限。';

const updateSimpleNumberParam = (name: string, raw: string) => {
  const value = raw === '' ? undefined : Number(raw)
  chunkStrategyParamsDict.value = { ...chunkStrategyParamsDict.value, [name]: value }
};

const updateSimpleBoolParam = (name: string, checked: boolean) => {
  chunkStrategyParamsDict.value = { ...chunkStrategyParamsDict.value, [name]: checked }
};

const strategyParameters = computed(() => {
  const raw = selectedChunkStrategy.value?.parameters
  if (!raw || !Array.isArray(raw)) return []
  return enrichChunkStrategyParams(
    raw as unknown as ParameterDefinition[],
    selectedChunkStrategy.value?.strategy_code || '',
    chunkStrategyParamsDict.value,
  )
})

const strategyBanner = computed(() => {
  const code = selectedChunkStrategy.value?.strategy_code
  if (code === 'parent_child') {
    return '子块负责检索，命中后再把父块交给模型生成。小说请选「按结构分隔」并点「小说章节」；法规选同一模式并点「法条」。'
  }
  if (code === 'simple') {
    return '按字符长度递归切开，优先在段落、换行处断开。适合没有稳定标题的通用文档。'
  }
  if (code === 'semantic') {
    return '按语义相似度找自然边界再切开。适合论文、长文，需要本地 Embedding 模型。'
  }
  if (code === 'record') {
    return '一条结构化记录切成一块，不按字数再切。只适用于 JSON / JSONL / CSV / Excel（按行）加载结果；入库时才能把字段映射到集合列。纯文本请换其它策略。'
  }
  return selectedChunkStrategy.value?.description || '暂无详细描述'
})

// 侧边栏参数关键词（需要独立展示的复杂参数，如分段标识、层级识别等）
const SIDE_PARAM_KEYWORDS = [
  'separators',          // 分段标识符
  'is_separator_regex',  // 分隔符正则开关（跟随分隔符放右侧）
  'delimiter',           // 分隔符
  'headers_to_split_on', // 层级识别配置 (Markdown标题)
  'selectors',           // CSS/HTML 选择器
  'sections',            // 章节配置
  'levels',              // 层级深度
  'rules'                // 通用规则
];

// parent_child 策略中始终归属右侧面板的字段（从左侧排除）
const PARENT_CHILD_SIDE_NAMES = new Set(['parent_separators', 'is_separator_regex', 'headers_to_split_on']);

function _withHeadersChildren(p: ParameterDefinition): ParameterDefinition {
  if (p.name === 'headers_to_split_on' && p.type === 'array' && !p.children) {
    return {
      ...p,
      children: [
        { name: 'name',   type: 'string' as const, label: '层级名称',     widget: 'input' as const, default: '', required: true,  placeholder: '例如：Header 1, Header 2, Header 3' },
        { name: 'symbol', type: 'string' as const, label: 'Markdown 符号', widget: 'input' as const, default: '', required: true,  placeholder: '例如：#, ##, ###' },
      ] satisfies ParameterDefinition[],
    } satisfies ParameterDefinition;
  }
  return p;
}

// 计算主区域参数（左侧）
const mainParameters = computed(() => {
  const params = strategyParameters.value
  if (!params.length) return []

  const processedParams = params.map(p => {
    if (selectedChunkStrategy.value?.strategy_code === 'semantic' && p.name === 'embedding_model') {
      return {
        ...p,
        widget: 'select' as const,
        options: embeddingModels.value.map(model => ({
          label: `${model.provider_display_name} - ${model.model_display_name}`,
          value: model.model_name,
          desc: model.description || `${model.provider} 本地模型，支持维度: ${model.dimensions.join(', ')}`,
        })),
        default: p.default || (embeddingModels.value.length > 0 ? embeddingModels.value[0].model_name : undefined),
        description: `选择本地嵌入模型用于语义切块。共 ${embeddingModels.value.length} 个本地模型可用。`,
      };
    }
    return p;
  });

  if (selectedChunkStrategy.value?.strategy_code === 'parent_child') {
    // parent_child：将分隔符/标题相关字段全部移至右侧，左侧只保留通用参数
    return processedParams.filter(p => !PARENT_CHILD_SIDE_NAMES.has(p.name));
  }

  return processedParams.filter(p =>
    !SIDE_PARAM_KEYWORDS.some(k => p.name.toLowerCase().includes(k))
  );
});

// 计算侧边区域参数（右侧：分段符、层级配置等）
const sideParameters = computed(() => {
  const params = strategyParameters.value
  if (!params.length) return []

  if (selectedChunkStrategy.value?.strategy_code === 'parent_child') {
    const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
    if (mode === 'markdown_header') {
      // 仅展示标题层级配置
      return params.filter(p => p.name === 'headers_to_split_on').map(_withHeadersChildren);
    }
    // recursive / separator：仅展示分隔符相关字段
    return params.filter(p => p.name === 'parent_separators' || p.name === 'is_separator_regex');
  }

  return params
    .filter(p => SIDE_PARAM_KEYWORDS.some(k => p.name.toLowerCase().includes(k)))
    .map(_withHeadersChildren);
});

// 右侧面板标题与说明（parent_child 模式感知）
const sidePanelMeta = computed(() => {
  if (selectedChunkStrategy.value?.strategy_code !== 'parent_child') {
    return { title: '高级配置', desc: '' };
  }
  const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
  if (mode === 'markdown_header') {
    return { title: '标题层级配置', desc: '按 Markdown 标题边界切分父块，每个标题段落独立成块' };
  }
  if (mode === 'separator') {
    return { title: '分隔符配置', desc: '每处匹配开启一个父块。小说点「小说章节」，法规点「法条」，然后验证正则。' };
  }
  return { title: '分隔符配置', desc: '作为递归切分的首选分割点；未命中时再按父块大小切开。' };
});

// 正则验证状态
const validatingSeparator = ref(false);
const showValidateDialog = ref(false);
const separatorValidateResult = ref<ValidateSeparatorResponse['data'] | null>(null);
const separatorValidateError = ref<string | null>(null);

// 是否应显示验证按钮（separator/recursive 模式且已填分隔符）
const canValidateSeparator = computed(() => {
  if (!selectedDocument.value) return false;
  const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
  if (mode === 'markdown_header') return false;
  const params = selectedChunkStrategy.value?.parameters as unknown as any[] | undefined;
  if (!params) return false;
  if (!params.some((p: any) => p.name === 'parent_separators')) return false;
  const sep = chunkStrategyParamsDict.value['parent_separators'];
  return typeof sep === 'string' ? sep.trim().length > 0 : Array.isArray(sep) && sep.length > 0;
});

const handleValidateSeparator = async () => {
  if (!selectedDocument.value) return;
  const sep = chunkStrategyParamsDict.value['parent_separators'];
  const separatorStr = Array.isArray(sep) ? sep[0] : sep;
  if (!separatorStr) return;

  const isRegex = chunkStrategyParamsDict.value['is_separator_regex'] !== false;

  validatingSeparator.value = true;
  separatorValidateResult.value = null;
  separatorValidateError.value = null;

  try {
    const resp = await validateSeparator(
      selectedDocument.value.doc_id,
      separatorStr,
      isRegex,
      5
    );
    if (resp.success && resp.data) {
      separatorValidateResult.value = resp.data;
    } else {
      separatorValidateError.value = resp.error || '验证失败';
    }
  } catch (e: any) {
    separatorValidateError.value = e?.response?.data?.detail || e?.message || '验证请求失败';
  } finally {
    validatingSeparator.value = false;
    showValidateDialog.value = true;
  }
};

// ==================== 切分示例（递归切块：分隔符实切预览） ====================
interface SeparatorPreviewExample {
  index: number
  char_count: number
  content: string
  content_truncated: boolean
}

interface SeparatorPreviewData {
  source_item_count: number
  sample_item_count: number
  sample_chunk_count: number
  sample_truncated: boolean
  examples: SeparatorPreviewExample[]
}

const previewLoading = ref(false);
const previewResult = ref<SeparatorPreviewData | null>(null);
const previewError = ref<string | null>(null);
let previewTimer: ReturnType<typeof setTimeout> | null = null;
let previewRequestId = 0;

// 递归切块且已选文档、已填分隔符时才展示/请求示例
const canPreviewSeparator = computed(() => {
  if (!showChunkDialog.value || !isSimpleStrategy.value || !selectedDocument.value) return false;
  const sep = chunkStrategyParamsDict.value['separators'];
  return typeof sep === 'string' ? sep.trim().length > 0 : Array.isArray(sep) && sep.length > 0;
});

const fetchSeparatorPreview = async () => {
  if (!canPreviewSeparator.value || !selectedDocument.value) return;
  const requestId = ++previewRequestId;
  const fileId = selectedDocument.value.doc_id;
  const paramsSnapshot = { ...chunkStrategyParamsDict.value };
  previewLoading.value = true;
  previewError.value = null;
  try {
    const resp = await previewSeparatorChunks(fileId, paramsSnapshot, 2);
    if (requestId !== previewRequestId) return; // 参数已变化，丢弃过期结果
    if (resp.success && resp.data) {
      previewResult.value = resp.data;
    } else {
      previewResult.value = null;
      previewError.value = resp.error || '试切失败，请检查分隔符设置';
    }
  } catch (e: any) {
    if (requestId !== previewRequestId) return;
    previewResult.value = null;
    previewError.value = e?.response?.data?.detail || e?.message || '试切请求失败';
  } finally {
    if (requestId === previewRequestId) previewLoading.value = false;
  }
};

// 分隔符 / 相关参数 / 文档变化后 400ms 防抖自动试切
watch(
  [
    canPreviewSeparator,
    () => JSON.stringify(chunkStrategyParamsDict.value),
    () => selectedDocument.value?.doc_id,
  ],
  ([enabled]) => {
    if (previewTimer) clearTimeout(previewTimer);
    if (!enabled) {
      previewResult.value = null;
      previewError.value = null;
      return;
    }
    previewTimer = setTimeout(fetchSeparatorPreview, 400);
  },
  { immediate: true }
);

onBeforeUnmount(() => {
  if (previewTimer) clearTimeout(previewTimer);
});

// 切块结果
const chunkResult = ref<ChunkDocumentResponse['data'] | null>(null);
const loading = ref(false);

// 流式切块状态
const isStreaming = ref(false);
const streamProgress = ref(0);
const streamMessage = ref('');
let chunkAbortController: AbortController | null = null;

const applyChunkStreamEvent = async (event: {
  type?: string
  value?: number
  message?: string
  metadata?: NonNullable<ChunkDocumentResponse['data']>['metadata']
  total?: number
}) => {
  if (event.type === 'progress') {
    streamProgress.value = event.value || 0
    streamMessage.value = event.message || ''
    return
  }
  if (event.type === 'done') {
    chunkResult.value = {
      file_path: '',
      filename: '',
      metadata: event.metadata as NonNullable<ChunkDocumentResponse['data']>['metadata'],
      chunks: [],
    }
    streamProgress.value = 100
    streamMessage.value = '切块任务已完成，正在加载预览数据...'
    try {
      const metaId = event.metadata?.id
      if (metaId) {
        const detailRes = await getChunkedDocumentDetail(metaId, 1, pageSize.value)
        if (detailRes.success && detailRes.data && chunkResult.value) {
          chunkResult.value.chunks = detailRes.data.chunks
        }
      }
    } catch (e) {
      logger.warn('加载预览数据失败:', e)
    }
    streamMessage.value = `切块完成，共 ${event.total || event.metadata?.chunk?.total || 0} 个切块`
    toast.success(streamMessage.value)
    resultSummary.value = streamMessage.value
    showChunkDialog.value = false
    showResultDialog.value = true
    listRef.value?.refresh()
    return
  }
  if (event.type === 'error') {
    toast.error(event.message || '切分文档失败')
  }
}

const { resume: resumeChunkJob } = useResumePipelineJob(
  'chunk',
  (event) => { void applyChunkStreamEvent(event) },
  (job) => {
    isStreaming.value = true
    loading.value = true
    streamProgress.value = Number(job.progress?.value || 0)
    streamMessage.value = job.progress?.message || '后台任务进行中...'
  },
)

onBeforeUnmount(() => {
  chunkAbortController?.abort();
});

const pageSize = ref(20);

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
    logger.warn("获取加载器信息失败:", error);
  }

  // 直接查询所有启用的切块策略（动态从数据库获取）
  loadingChunkStrategies.value = true;
  try {
    const strategyResponse = await getChunkStrategies(1, 100); // 获取前100个启用的策略
    if (strategyResponse.success && strategyResponse.data) {
      // 过滤出启用的策略
      chunkStrategies.value = strategyResponse.data.items.filter(s => s.is_enable);
      const selectable = availableChunkStrategies.value;
      if (selectable.length > 0) {
        selectedChunkStrategy.value = selectable[0];
        handleChunkStrategyChange();
      } else {
        selectedChunkStrategy.value = null;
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

  // 初始化切块策略参数：用页面覆盖后的说明与默认值
  if (selectedChunkStrategy.value.parameters && Array.isArray(selectedChunkStrategy.value.parameters) && selectedChunkStrategy.value.parameters.length > 0) {
    const enriched = enrichChunkStrategyParams(
      selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[],
      selectedChunkStrategy.value.strategy_code,
      {},
    )
    chunkStrategyParamsDict.value = extractDefaultValues(enriched)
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

// 处理切块策略参数更新
const handleChunkStrategyParamsUpdate = (value: Record<string, any>) => {
  const prevMode = chunkStrategyParamsDict.value.parent_mode
  const next = { ...value }
  if (
    selectedChunkStrategy.value?.strategy_code === 'parent_child'
    && next.parent_mode
    && next.parent_mode !== prevMode
  ) {
    const rec = PARENT_CHILD_MODE_DEFAULTS[next.parent_mode]
    if (rec) {
      next.parent_chunk_size = rec.parent_chunk_size
      next.parent_chunk_overlap = rec.parent_chunk_overlap
    }
  }
  if (next.parent_mode === 'separator' || next.parent_mode === 'markdown_header') {
    next.parent_chunk_overlap = 0
  }
  chunkStrategyParamsDict.value = next
};

// 处理文档切块（流式 SSE）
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

  // 重置流式状态
  isStreaming.value = true;
  streamProgress.value = 0;
  streamMessage.value = '准备切块...';
  chunkResult.value = null;
  loading.value = true;

  chunkAbortController = new AbortController();
  try {
    for await (const event of chunkDocumentStream(
      {
        file_id: selectedDocument.value.doc_id,
        chunk_strategy: selectedChunkStrategy.value.strategy_code,
        chunk_strategy_params: chunkStrategyParams,
      },
      chunkAbortController.signal
    )) {
      await applyChunkStreamEvent(event);
    }
  } catch (_error: unknown) {
    let message = '切分文档失败';
    if (_error && typeof _error === 'object' && 'message' in _error) {
      message = (_error as Error).message || message;
    }
    toast.error(message);
  } finally {
    loading.value = false;
    isStreaming.value = false;
  }
};

// 组件挂载时加载文档列表
onMounted(() => {
  loadDocuments();
  void (async () => {
    try {
      await resumeChunkJob();
    } catch (e) {
      logger.warn('恢复切块任务失败:', e);
    }
  })();
});
</script>
