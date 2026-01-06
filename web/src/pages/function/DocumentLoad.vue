<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (26%) -->
    <div class="w-[26%] bg-gradient-to-br from-gray-50 to-gray-100 rounded-xl shadow-lg border border-gray-200 p-4 space-y-3 overflow-y-auto">
      <div class="flex items-center gap-3 pb-3 border-b border-gray-200 mb-3">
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
      <div class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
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
                <span>{{ uploadedFile.extension.toUpperCase() }} 文件</span>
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
      </div>

      <!-- 加载器选择 -->
      <div v-if="loaders.length > 0" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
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

          <!-- 加载器描述 -->
          <p
            v-if="selectedLoader && selectedLoader.description"
            class="text-xs text-gray-500 leading-relaxed"
          >
            {{ selectedLoader.description }}
          </p>

          <!-- 加载器参数配置按钮 -->
          <div
            v-if="selectedLoader && selectedLoader.parameters && Array.isArray(selectedLoader.parameters) && selectedLoader.parameters.length > 0"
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
              配置加载器参数
            </button>
            
            <!-- 参数概览 (可选，显示已修改的参数数量) -->
            <p v-if="modifiedParamsCount > 0" class="text-xs text-center text-blue-600 mt-1">
              已配置 {{ modifiedParamsCount }} 个自定义参数
            </p>
          </div>
        </div>

        <!-- 操作按钮 -->
        <div v-if="uploadedFile && selectedLoader" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4">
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

    <!-- 右侧数据预览区 (80%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!loadResult" class="text-center text-gray-500 py-12">
        <p>请上传文件并选择加载器后开始加载</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">加载结果</h3>
            <p class="text-sm text-gray-500 mt-1">
              文档数量: {{ loadResult.metadata.total_documents }}
            </p>
          </div>
          <div class="text-sm text-gray-600">
            <span>文件: {{ loadResult.metadata.file_name }}</span>
            <span class="ml-4"
              >耗时: {{ loadResult.metadata.load_duration }}秒</span
            >
          </div>
        </div>

        <!-- 加载信息卡片 -->
        <details class="bg-white border border-gray-200 rounded-lg">
          <summary class="cursor-pointer p-6 text-sm font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-50 select-none">
            加载元数据信息
          </summary>
          <div class="p-6 pt-0 space-y-4">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="text-sm font-semibold text-gray-600">文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ loadResult.metadata.file_id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件名</label>
                <p class="text-sm text-gray-900 mt-1">{{ loadResult.metadata.file_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件类型</label>
                <p class="text-sm text-gray-900 mt-1">{{ loadResult.metadata.file_type || '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件大小</label>
                <p class="text-sm text-gray-900 mt-1">{{ loadResult.metadata.file_size ? formatFileSize(loadResult.metadata.file_size) : '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">加载器</label>
                <p class="text-sm text-gray-900 mt-1">{{ loadResult.metadata.loader_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文档数量</label>
                <p class="text-sm text-gray-900 mt-1">{{ loadResult.metadata.total_documents }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">加载耗时</label>
                <p class="text-sm text-gray-900 mt-1">{{ loadResult.metadata.load_duration }}秒</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">加载时间</label>
                <p class="text-sm text-gray-900 mt-1">{{ formatTimestamp(loadResult.metadata.timestamp) }}</p>
              </div>
            </div>
            <!-- 加载器参数（单独一行，可折叠） -->
            <div v-if="loadResult.metadata.loader_params && Object.keys(loadResult.metadata.loader_params).length > 0" class="pt-4 border-t border-gray-200">
              <label class="text-sm font-semibold text-gray-600 mb-2 block">加载器参数</label>
              <details class="text-xs">
                <summary class="cursor-pointer text-gray-600 hover:text-gray-900 mb-2">查看参数详情</summary>
                <pre class="mt-2 p-3 bg-gray-50 rounded text-xs overflow-x-auto border border-gray-200">{{ JSON.stringify(loadResult.metadata.loader_params, null, 2) }}</pre>
              </details>
            </div>
          </div>
        </details>

        <!-- 文档列表预览 -->
        <div v-if="loadResult.documents && loadResult.documents.length > 0" class="space-y-4">
          <h4 class="text-lg font-semibold text-gray-900">文档内容预览</h4>
          <div class="grid grid-cols-2 gap-3">
            <div
              v-for="(doc, index) in paginatedDocuments"
              :key="index"
              class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-4 hover:shadow-md transition-shadow relative group"
            >
              <!-- 顶部：文档编号和徽章 -->
              <div class="flex items-center justify-between mb-3">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">
                    文档 #{{ getDocumentNumber(index) }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                    字符 {{ (doc.content || '').length || 0 }}
                  </span>
                </div>
              </div>

              <!-- 内容区域 -->
              <div>
                <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words leading-relaxed max-h-48 overflow-y-auto bg-white/70 rounded-lg border border-gray-100 p-3">{{ doc.content }}</pre>
              </div>
            </div>
          </div>

          <!-- 分页控制 -->
          <div
            v-if="loadResult.documents.length > documentPageSize"
            class="flex items-center justify-center gap-2 pt-4"
          >
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="documentCurrentPage === 1"
              @click="documentCurrentPage--"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
              </svg>
            </button>
            <span class="text-sm text-gray-700">
              第 {{ documentCurrentPage }} / {{ documentTotalPages }} 页
            </span>
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="documentCurrentPage === documentTotalPages"
              @click="documentCurrentPage++"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
              </svg>
            </button>
            <select
              v-model="documentPageSize"
              class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
              @change="documentCurrentPage = 1"
            >
              <option :value="5">5条/页</option>
              <option :value="10">10条/页</option>
              <option :value="20">20条/页</option>
            </select>
          </div>
        </div>
      </div>
    </div>
    <!-- 加载器参数配置弹窗 -->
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
            :parameters="(selectedLoader.parameters as ParameterDefinition[]) || []"
            :model-value="loaderParamsDict"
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
  </div>
</template>

<script setup lang="ts">
import {
  getDocumentLoadersByFileExtension,
  type DocumentLoader,
} from "@/services/documentLoaderApi";
import { loadDocument } from "@/services/loadDocumentApi";
import ParameterForm from "@/components/ui/ParameterForm.vue";
import Dialog from "@/components/ui/Dialog.vue";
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

// 文件类型信息（使用扩展名）
const fileExtension = ref<string>("");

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
  const defaultValues = extractDefaultValues(selectedLoader.value.parameters as ParameterDefinition[]);
  
  for (const key in loaderParamsDict.value) {
    if (JSON.stringify(loaderParamsDict.value[key]) !== JSON.stringify(defaultValues[key])) {
      count++;
    }
  }
  return count;
});

// 加载结果
const loadResult = ref<unknown>(null);
const loading = ref(false);

// 文档分页
const documentCurrentPage = ref(1);
const documentPageSize = ref(10);

// 计算文档分页
const paginatedDocuments = computed(() => {
  if (!loadResult.value?.documents) return [];
  const start = (documentCurrentPage.value - 1) * documentPageSize.value;
  const end = start + documentPageSize.value;
  return loadResult.value.documents.slice(start, end);
});

// 计算文档总页数
const documentTotalPages = computed(() => {
  if (!loadResult.value?.documents) return 1;
  return Math.ceil(loadResult.value.documents.length / documentPageSize.value);
});

// 获取文档编号（考虑分页）
const getDocumentNumber = (index: number) => {
  return (documentCurrentPage.value - 1) * documentPageSize.value + index + 1;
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
  fileExtension.value = extension;
  loaders.value = [];
  selectedLoader.value = null;
  loadResult.value = null;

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
    console.error("加载加载器列表失败:", error);
    toast.error(error.response?.data?.detail || "加载加载器列表失败");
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
      selectedLoader.value.parameters as ParameterDefinition[]
    );
  } else {
    loaderParamsDict.value = {};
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

// 处理加载器参数更新
const handleLoaderParamsUpdate = (value: Record<string, unknown>) => {
  loaderParamsDict.value = value;
};

// 清除文件
const clearFile = () => {
  uploadedFile.value = null;
  fileExtension.value = "";
  loaders.value = [];
  selectedLoader.value = null;
  loadResult.value = null;
  loaderParamsDict.value = {};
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
      loaderParamsDict.value,
      selectedLoader.value.parameters as ParameterDefinition[]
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

  loading.value = true;
  try {
    const response = await loadDocument({
      file: uploadedFile.value.file,
      loader_id: selectedLoader.value.loader_code,
      loader_params: loaderParams,
    });

    if (response.success && response.data) {
      loadResult.value = response.data;
      // 重置文档分页
      documentCurrentPage.value = 1;
      toast.success("文档加载成功");
    } else {
      toast.error(response.message || "文档加载失败");
    }
  } catch (error: unknown) {
    console.error("文档加载失败:", error);
    toast.error(error.response?.data?.detail || "文档加载失败");
  } finally {
    loading.value = false;
  }
};
</script>
