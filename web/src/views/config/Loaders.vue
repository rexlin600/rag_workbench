<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">加载器管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理文档加载器配置</p>
        </div>
        <button
          @click="enterCreateMode"
          class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9 gap-2"
        >
          <Plus class="h-4 w-4" />
          新增加载器
        </button>
      </div>

      <!-- 表格区域 -->
      <div class="rounded-md border border-gray-200 overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  加载器编码
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  显示名称
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  说明
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  支持的文件类型
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  支持的切块策略
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  更新时间
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  操作
                </th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div
                      class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"
                    ></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="loaders.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="loader in loaders"
                :key="loader.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getLoaderCodeColorClass(loader.loader_code)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium font-mono"
                  >
                    {{ loader.loader_code }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ loader.display_name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 max-w-xs truncate" :title="loader.description || ''">
                  {{ loader.description || '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex flex-wrap gap-1 items-center">
                    <template v-if="!expandedLoaders[loader.loader_code + '_types']">
                      <span
                        v-for="type in (loader.support_file_type || []).slice(0, 3)"
                        :key="type"
                        :class="getFileTypeColorClass(type)"
                        class="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium"
                      >
                        {{ type }}
                      </span>
                      <button
                        v-if="(loader.support_file_type || []).length > 3"
                        @click="expandedLoaders[loader.loader_code + '_types'] = true"
                        class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-600 hover:bg-gray-200 transition-colors"
                        :title="(loader.support_file_type || []).slice(3).join(', ')"
                      >
                        +{{ (loader.support_file_type || []).length - 3 }}
                      </button>
                    </template>
                    <template v-else>
                      <span
                        v-for="type in (loader.support_file_type || [])"
                        :key="type"
                        :class="getFileTypeColorClass(type)"
                        class="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium"
                      >
                        {{ type }}
                      </span>
                      <button
                        @click="expandedLoaders[loader.loader_code + '_types'] = false"
                        class="text-blue-600 hover:text-blue-800 text-[10px] font-medium ml-1 hover:underline"
                      >
                        收起
                      </button>
                    </template>
                    <span v-if="!(loader.support_file_type || []).length" class="text-gray-400 italic text-xs">暂无</span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                   <div class="flex flex-wrap gap-1 items-center">
                    <template v-if="!expandedLoaders[loader.loader_code + '_strategies']">
                      <span
                        v-for="strategy in (loader.supported_chunk_strategy || []).slice(0, 2)"
                        :key="strategy"
                        :class="getChunkStrategyColorClass(strategy)"
                        class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border"
                      >
                        {{ strategy }}
                      </span>
                      <button
                        v-if="(loader.supported_chunk_strategy || []).length > 2"
                        @click="expandedLoaders[loader.loader_code + '_strategies'] = true"
                        class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-600 hover:bg-gray-200 transition-colors"
                        :title="(loader.supported_chunk_strategy || []).slice(2).join(', ')"
                      >
                        +{{ (loader.supported_chunk_strategy || []).length - 2 }}
                      </button>
                    </template>
                    <template v-else>
                      <span
                        v-for="strategy in (loader.supported_chunk_strategy || [])"
                        :key="strategy"
                        :class="getChunkStrategyColorClass(strategy)"
                        class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border"
                      >
                        {{ strategy }}
                      </span>
                      <button
                        @click="expandedLoaders[loader.loader_code + '_strategies'] = false"
                        class="text-blue-600 hover:text-blue-800 text-[10px] font-medium ml-1 hover:underline"
                      >
                        收起
                      </button>
                    </template>
                    <span v-if="!(loader.supported_chunk_strategy || []).length" class="text-gray-400 italic text-xs">暂无</span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  {{ formatDateTime(loader.updated_at) }}
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="editLoader(loader)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      编辑
                    </button>
                    <button
                      v-if="loader.is_enable"
                      @click="handleDisable(loader)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-orange-600 hover:text-orange-900 hover:underline h-9 px-3"
                    >
                      禁用
                    </button>
                    <button
                      v-else
                      @click="handleEnable(loader)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-green-600 hover:text-green-900 hover:underline h-9 px-3"
                    >
                      启用
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 分页控制 -->
      <div
        class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4"
        v-if="pagination && pagination.total_pages > 0"
      >
        <div class="text-sm text-gray-700">
          显示第 {{ (pagination.page - 1) * pagination.page_size + 1 }} 到
          {{ Math.min(pagination.page * pagination.page_size, pagination.total) }}
          条，共 {{ pagination.total }} 条
        </div>
        <div class="flex items-center gap-2">
          <button
            @click="changePage(pagination.page - 1)"
            :disabled="pagination.page <= 1 || loading"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages || loading"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 编辑/新增 Modal -->
    <Teleport to="body">
      <Transition name="fade">
        <div
          v-if="isCreateMode || isEditMode"
          class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
          @click.self="cancelEdit"
        >
          <Transition name="scale">
            <div
              class="bg-white rounded-2xl shadow-xl w-full max-w-4xl mx-auto flex flex-col max-h-[95vh] overflow-hidden"
              @click.stop
            >
              <!-- Modal Header -->
              <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
                <h3 class="text-xl font-semibold text-gray-900">
                  {{ isCreateMode ? "新增加载器" : "编辑加载器" }}
                </h3>
                <button
                  @click="cancelEdit"
                  class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg"
                >
                  <X class="w-5 h-5" />
                </button>
              </div>

              <!-- Modal Body (Scrollable) -->
              <div class="flex-1 overflow-y-auto px-6 py-6 bg-gradient-to-br from-gray-50/50 to-white custom-scrollbar">
                <div class="space-y-6">
                   <!-- 第一行：加载器代码、显示名称 -->
                  <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <!-- 加载器代码 -->
                    <div>
                      <label class="block text-sm font-semibold text-gray-700 mb-2">
                        加载器代码
                        <span class="text-red-500 ml-1">*</span>
                      </label>
                      <input
                        v-if="isCreateMode"
                        v-model="formData.loader_code"
                        type="text"
                        class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                        placeholder="请输入加载器代码"
                      />
                      <div
                        v-else
                        :class="getLoaderCodeColorClass(formData.loader_code)"
                        class="w-full px-3 py-2.5 rounded-xl text-sm font-medium border shadow-sm"
                      >
                        {{ formData.loader_code }}
                      </div>
                    </div>

                    <!-- 显示名称 -->
                    <div>
                      <label class="block text-sm font-semibold text-gray-700 mb-2">
                        显示名称
                        <span class="text-red-500 ml-1">*</span>
                      </label>
                      <input
                        v-model="formData.display_name"
                        type="text"
                        class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                        placeholder="请输入显示名称"
                      />
                    </div>
                  </div>

                  <!-- 第二行：支持的文件类型 -->
                  <div>
                    <label class="block text-sm font-semibold text-gray-700 mb-2">
                      支持的文件类型
                      <span class="text-red-500 ml-1">*</span>
                    </label>
                    <div
                      class="border border-gray-300 rounded-xl p-3 bg-white shadow-sm"
                      :class="{ 'opacity-50': loadingSupportedFileTypes }"
                    >
                      <div v-if="loadingSupportedFileTypes" class="text-center text-xs text-gray-500 py-3">
                        加载中...
                      </div>
                      <div v-else-if="supportedFileTypes.length === 0" class="text-center text-xs text-gray-500 py-3">
                        暂无文件类型
                      </div>
                      <div v-else class="flex flex-wrap gap-2">
                        <label
                          v-for="fileType in supportedFileTypes"
                          :key="fileType"
                          :class="[
                            'inline-flex items-center gap-2 px-3 py-1.5 border rounded-lg cursor-pointer transition-all hover:shadow-md hover:-translate-y-0.5 active:translate-y-0',
                            selectedFileTypes.includes(fileType)
                              ? 'bg-blue-100 text-blue-700 border-blue-200 shadow-sm'
                              : 'bg-gray-50 text-gray-700 border-gray-200 opacity-70 hover:opacity-100',
                          ]"
                        >
                          <input
                            type="checkbox"
                            :value="fileType"
                            v-model="selectedFileTypes"
                            class="h-3.5 w-3.5 text-blue-600 focus:ring-blue-500 border-gray-300 rounded"
                          />
                          <span class="text-xs font-medium">{{ fileType }}</span>
                        </label>
                      </div>
                    </div>
                  </div>

                  <!-- 第三行：类路径 -->
                  <div>
                    <label class="block text-sm font-semibold text-gray-700 mb-2">
                      类路径
                      <span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.class_path"
                      type="text"
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 font-mono"
                      placeholder="请输入类路径"
                    />
                  </div>

                  <!-- 第四行：支持的切块策略 -->
                  <div>
                    <label class="block text-sm font-semibold text-gray-700 mb-2">
                      支持的切块策略
                    </label>
                    <div
                      class="border border-gray-300 rounded-xl p-3 bg-white shadow-sm"
                      :class="{ 'opacity-50': loadingChunkStrategies }"
                    >
                      <div v-if="loadingChunkStrategies" class="text-center text-xs text-gray-500 py-3">
                        加载中...
                      </div>
                      <div v-else-if="chunkStrategies.length === 0" class="text-center text-xs text-gray-500 py-3">
                        暂无切块策略
                      </div>
                      <div v-else class="flex flex-wrap gap-2">
                        <label
                          v-for="strategy in chunkStrategies"
                          :key="strategy.strategy_code"
                          :class="[
                            'inline-flex items-center gap-2 px-3 py-1.5 border rounded-lg cursor-pointer transition-all hover:shadow-md hover:-translate-y-0.5 active:translate-y-0',
                            selectedChunkStrategies.includes(strategy.strategy_code)
                              ? getChunkStrategyColorClass(strategy.strategy_code) + ' shadow-sm'
                              : getChunkStrategyColorClass(strategy.strategy_code) + ' opacity-70 hover:opacity-100',
                          ]"
                          :title="strategy.description || ''"
                        >
                          <input
                            type="checkbox"
                            :value="strategy.strategy_code"
                            v-model="selectedChunkStrategies"
                            class="h-3.5 w-3.5 text-blue-600 focus:ring-blue-500 border-gray-300 rounded"
                          />
                          <span class="text-xs font-medium">{{ strategy.strategy_code }}</span>
                        </label>
                      </div>
                    </div>
                  </div>

                  <!-- 第五行：描述 -->
                  <div>
                    <label class="block text-sm font-semibold text-gray-700 mb-2">
                      描述
                    </label>
                    <textarea
                      v-model="formData.description"
                      rows="3"
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="请输入描述"
                    ></textarea>
                  </div>

                  <!-- 第六行：参数配置 -->
                  <div>
                    <div class="flex items-center justify-between mb-2">
                      <label class="block text-sm font-semibold text-gray-700">
                        参数配置
                      </label>
                      <button
                        @click="parametersExpanded = !parametersExpanded"
                        type="button"
                        class="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-all"
                      >
                        <span>{{ parametersExpanded ? "折叠" : "展开" }}</span>
                        <ChevronDown
                          :class="[
                            'h-4 w-4 transition-transform duration-200',
                            parametersExpanded ? '' : '-rotate-90',
                          ]"
                        />
                      </button>
                    </div>
                    <div
                      v-show="parametersExpanded"
                      class="rounded-xl border border-gray-200 bg-white shadow-sm overflow-hidden"
                    >
                      <JsonEditor
                        v-model="formData.parametersJson"
                        label=""
                        hint="请输入JSON格式的参数配置"
                      />
                    </div>
                    <!-- 折叠状态预览 -->
                    <div
                      v-show="!parametersExpanded"
                      @click="parametersExpanded = true"
                      class="rounded-xl border-2 border-dashed border-gray-300 bg-gradient-to-br from-gray-50 to-gray-100/50 hover:border-blue-400 hover:from-blue-50 hover:to-blue-100/50 cursor-pointer transition-all shadow-sm hover:shadow-md"
                    >
                      <div class="px-4 py-3">
                        <div class="flex items-center justify-between">
                          <div class="flex items-center gap-2">
                            <div class="w-2 h-2 rounded-full bg-blue-500"></div>
                            <span class="text-xs font-medium text-gray-600">
                              {{ getParametersPreview() }}
                            </span>
                          </div>
                          <span class="text-xs text-gray-400">
                            点击展开查看完整配置
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>

                </div>
              </div>

              <!-- Modal Footer -->
              <div class="flex justify-end gap-3 px-6 py-4 border-t border-gray-200 bg-gray-50 rounded-b-lg">
                <button
                  @click="cancelEdit"
                  class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 h-9"
                >
                  取消
                </button>
                <button
                  @click="handleSave"
                  :disabled="saving"
                  class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md shadow-blue-500/30 transition-all duration-200 hover:from-blue-700 hover:to-blue-800 hover:shadow-lg hover:shadow-blue-500/40 hover:-translate-y-0.5 active:translate-y-0 active:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 disabled:hover:shadow-md h-9"
                >
                  <svg
                    v-if="saving"
                    class="animate-spin h-4 w-4 mr-2"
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
                  {{ saving ? "保存中..." : "保存" }}
                </button>
              </div>
            </div>
          </Transition>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import {
  getChunkStrategies,
  type ChunkingStrategy,
} from "@/api/chunkStrategyApi";
import {
  createDocumentLoader,
  disableDocumentLoader,
  enableDocumentLoader,
  getDocumentLoaders,
  updateDocumentLoader,
  getSupportedFileTypes,
  type DocumentLoader,
  type DocumentLoaderCreate,
  type DocumentLoaderUpdate,
  type PaginationInfo,
} from "@/api/documentLoaderApi";
import JsonEditor from "@/components/ui/JsonEditor.vue";
import { useToast } from "@/composables/useToast";
import { formatDateTime } from "@/utils/formatters";
import { ChevronDown, Plus, X } from "lucide-vue-next";
import { onMounted, reactive, ref } from "vue";

// Toast 通知
const toast = useToast();

// 数据
const loaders = ref<DocumentLoader[]>([]);
const pagination = ref<PaginationInfo | null>(null);
const loading = ref(false);
const selectedLoader = ref<DocumentLoader | null>(null);
const isEditMode = ref(false);
const isCreateMode = ref(false);
const saving = ref(false);

// 展开状态记录
const expandedLoaders = reactive<Record<string, boolean>>({});

// 支持的文件类型列表
const supportedFileTypes = ref<string[]>([]);
const loadingSupportedFileTypes = ref(false);
// 切块策略列表
const chunkStrategies = ref<ChunkingStrategy[]>([]);
const loadingChunkStrategies = ref(false);
// 选中的切块策略（用于多选）
const selectedChunkStrategies = ref<string[]>([]);
// 选中的文件类型（用于多选）
const selectedFileTypes = ref<string[]>([]);
// 参数配置折叠/展开状态（默认折叠）
const parametersExpanded = ref(false);

// 表单数据
const formData = reactive({
  loader_code: "",
  display_name: "",
  description: "",
  class_path: "",
  parametersJson: "[]",
});

// 加载数据
const loadDocumentLoaders = async (page: number = 1, pageSize: number = 20) => {
  loading.value = true;
  try {
    const response = await getDocumentLoaders(page, pageSize);
    if (response.success) {
      loaders.value = response.data.items;
      pagination.value = response.data.pagination;
    }
  } catch (error) {
    console.error("加载文档加载器失败:", error);
    toast.error("加载文档加载器失败，请稍后重试");
  } finally {
    loading.value = false;
  }
};

// 翻页
const changePage = (page: number) => {
  if (!pagination.value) return;
  if (page < 1 || page > pagination.value.total_pages) return;
  loadDocumentLoaders(page, pagination.value.page_size);
};

// 加载支持的文件类型列表
const loadSupportedFileTypes = async () => {
  loadingSupportedFileTypes.value = true;
  try {
    const response = await getSupportedFileTypes();
    if (response.success) {
      supportedFileTypes.value = response.data;
    }
  } catch (error) {
    console.error("加载支持的文件类型失败:", error);
    toast.error("加载支持的文件类型失败，请稍后重试");
  } finally {
    loadingSupportedFileTypes.value = false;
  }
};

// 加载切块策略列表
const loadChunkStrategies = async () => {
  loadingChunkStrategies.value = true;
  try {
    const response = await getChunkStrategies(1, 100); // 获取前100条，应该足够
    if (response.success) {
      chunkStrategies.value = response.data.items;
    }
  } catch (error) {
    console.error("加载切块策略失败:", error);
    toast.error("加载切块策略失败，请稍后重试");
  } finally {
    loadingChunkStrategies.value = false;
  }
};

// 准备编辑
const editLoader = (loader: DocumentLoader) => {
  selectedLoader.value = loader;
  fillFormData(loader);
  isEditMode.value = true;
  isCreateMode.value = false;
  // 延迟加载辅助数据
  loadSupportedFileTypes();
  loadChunkStrategies();
};

// 准备创建
const enterCreateMode = () => {
  resetFormData();
  selectedLoader.value = null;
  isCreateMode.value = true;
  isEditMode.value = false;
  // 延迟加载辅助数据
  loadSupportedFileTypes();
  loadChunkStrategies();
};

// 取消编辑/创建
const cancelEdit = () => {
  isCreateMode.value = false;
  isEditMode.value = false;
  selectedLoader.value = null;
  resetFormData();
};

// 填充表单数据
const fillFormData = (loader: DocumentLoader) => {
  formData.loader_code = loader.loader_code;
  formData.display_name = loader.display_name;
  formData.description = loader.description || "";
  formData.class_path = loader.class_path;
  formData.parametersJson = loader.parameters
    ? JSON.stringify(loader.parameters, null, 2)
    : "[]";
  // 设置选中的切块策略
  selectedChunkStrategies.value = loader.supported_chunk_strategy || [];
  // 设置选中的文件类型
  selectedFileTypes.value = loader.support_file_type || [];
};

// 重置表单数据
const resetFormData = () => {
  formData.loader_code = "";
  formData.display_name = "";
  formData.description = "";
  formData.class_path = "";
  formData.parametersJson = "[]";
  selectedChunkStrategies.value = [];
  selectedFileTypes.value = [];
  parametersExpanded.value = false;
};

// 获取切块策略代码的颜色类
const getChunkStrategyColorClass = (strategyCode: string): string => {
  const colors = [
    "bg-blue-100 text-blue-700 border-blue-200",
    "bg-green-100 text-green-700 border-green-200",
    "bg-purple-100 text-purple-700 border-purple-200",
    "bg-pink-100 text-pink-700 border-pink-200",
    "bg-indigo-100 text-indigo-700 border-indigo-200",
    "bg-yellow-100 text-yellow-700 border-yellow-200",
    "bg-red-100 text-red-700 border-red-200",
    "bg-teal-100 text-teal-700 border-teal-200",
    "bg-orange-100 text-orange-700 border-orange-200",
    "bg-cyan-100 text-cyan-700 border-cyan-200",
  ];
  let hash = 0;
  for (let i = 0; i < strategyCode.length; i++) {
    hash = strategyCode.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % colors.length;
  return colors[index];
};

// 获取文件类型的颜色类
const getFileTypeColorClass = (fileType: string): string => {
  const colors = [
    "bg-blue-100 text-blue-800",
    "bg-green-100 text-green-800",
    "bg-purple-100 text-purple-800",
    "bg-pink-100 text-pink-800",
    "bg-indigo-100 text-indigo-800",
    "bg-yellow-100 text-yellow-800",
    "bg-red-100 text-red-800",
    "bg-teal-100 text-teal-800",
    "bg-orange-100 text-orange-800",
    "bg-cyan-100 text-cyan-800",
  ];
  let hash = 0;
  for (let i = 0; i < fileType.length; i++) {
    hash = fileType.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % colors.length;
  return colors[index];
};

// 获取加载器代码的颜色类
const getLoaderCodeColorClass = (loaderCode: string): string => {
  if (!loaderCode) return "bg-gray-50 text-gray-700 border-gray-200";
  const colors = [
    "bg-blue-100 text-blue-700 border-blue-200",
    "bg-green-100 text-green-700 border-green-200",
    "bg-purple-100 text-purple-700 border-purple-200",
    "bg-pink-100 text-pink-700 border-pink-200",
    "bg-indigo-100 text-indigo-700 border-indigo-200",
    "bg-yellow-100 text-yellow-700 border-yellow-200",
    "bg-red-100 text-red-700 border-red-200",
    "bg-teal-100 text-teal-700 border-teal-200",
    "bg-orange-100 text-orange-700 border-orange-200",
    "bg-cyan-100 text-cyan-700 border-cyan-200",
  ];
  let hash = 0;
  for (let i = 0; i < loaderCode.length; i++) {
    hash = loaderCode.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % colors.length;
  return colors[index];
};

// 获取参数配置预览文本
const getParametersPreview = (): string => {
  try {
    const parsed = JSON.parse(formData.parametersJson);
    if (Array.isArray(parsed) && parsed.length > 0) {
      const count = parsed.length;
      return `已配置 ${count} 个参数项`;
    } else if (typeof parsed === "object" && Object.keys(parsed).length > 0) {
      const keys = Object.keys(parsed);
      return `已配置 ${keys.length} 个参数项: ${keys.slice(0, 3).join(", ")}${
        keys.length > 3 ? "..." : ""
      }`;
    }
    return "空配置（点击展开编辑）";
  } catch {
    return "无效的JSON格式（点击展开编辑）";
  }
};

// 保存
const handleSave = async () => {
  saving.value = true;
  try {
    // 验证必填字段
    if (isCreateMode.value) {
      if (!formData.loader_code.trim()) {
        toast.warning("请输入加载器代码");
        saving.value = false;
        return;
      }
      if (selectedFileTypes.value.length === 0) {
        toast.warning("请至少选择一个支持的文件类型");
        saving.value = false;
        return;
      }
    }
    if (!formData.display_name.trim()) {
      toast.warning("请输入显示名称");
      saving.value = false;
      return;
    }
    if (!formData.class_path.trim()) {
      toast.warning("请输入类路径");
      saving.value = false;
      return;
    }

    // 解析参数配置
    let parameters: Array<Record<string, any>> | null = null;
    try {
      const parsed = JSON.parse(formData.parametersJson);
      parameters = Array.isArray(parsed) ? parsed : null;
    } catch (error) {
      toast.warning("参数配置必须是有效的JSON数组格式");
      saving.value = false;
      return;
    }

    // 获取选中的切块策略
    const supported_chunk_strategy =
      selectedChunkStrategies.value.length > 0
        ? selectedChunkStrategies.value
        : null;

    // 获取选中的文件类型
    const support_file_type =
      selectedFileTypes.value.length > 0
        ? selectedFileTypes.value
        : null;

    if (isEditMode.value && selectedLoader.value) {
      // 更新
      const updateData: DocumentLoaderUpdate = {
        display_name: formData.display_name.trim(),
        description: formData.description.trim() || null,
        class_path: formData.class_path.trim(),
        support_file_type: support_file_type,
        parameters: parameters,
        supported_chunk_strategy: supported_chunk_strategy,
      };
      const response = await updateDocumentLoader(
        selectedLoader.value.loader_code,
        updateData
      );
      if (response.success) {
        toast.success("加载器更新成功");
        cancelEdit();
        // 刷新列表，保持当前页
        const currentPage = pagination.value?.page || 1;
        await loadDocumentLoaders(currentPage);
      } else {
        toast.error(response.message || "更新失败");
      }
    } else if (isCreateMode.value) {
      // 创建
      const createData: DocumentLoaderCreate = {
        loader_code: formData.loader_code.trim(),
        display_name: formData.display_name.trim(),
        description: formData.description.trim() || null,
        class_path: formData.class_path.trim(),
        support_file_type: support_file_type,
        parameters: parameters,
        supported_chunk_strategy: supported_chunk_strategy,
      };
      const response = await createDocumentLoader(createData);
      if (response.success) {
        toast.success("加载器创建成功");
        cancelEdit();
        // 刷新列表，回到第一页
        await loadDocumentLoaders(1);
      } else {
        toast.error(response.message || "创建失败");
      }
    }
  } catch (error: any) {
    console.error("保存失败:", error);
    const message =
      error.response?.data?.detail || error.message || "操作失败，请稍后重试";
    toast.error(message);
  } finally {
    saving.value = false;
  }
};

// 启用
const handleEnable = async (loader: DocumentLoader) => {
  try {
    const response = await enableDocumentLoader(loader.loader_code);
    if (response.success) {
      toast.success("加载器启用成功");
      // 更新本地状态，避免刷新整个列表
      loader.is_enable = true;
    } else {
      toast.error(response.message || "启用失败");
    }
  } catch (error: any) {
    console.error("启用失败:", error);
    const message =
      error.response?.data?.detail || error.message || "操作失败，请稍后重试";
    toast.error(message);
  }
};

// 禁用
const handleDisable = async (loader: DocumentLoader) => {
  try {
    const response = await disableDocumentLoader(loader.loader_code);
    if (response.success) {
      toast.success("加载器禁用成功");
      // 更新本地状态
      loader.is_enable = false;
    } else {
      toast.error(response.message || "禁用失败");
    }
  } catch (error: any) {
    console.error("禁用失败:", error);
    const message =
      error.response?.data?.detail || error.message || "操作失败，请稍后重试";
    toast.error(message);
  }
};

// 初始化
onMounted(() => {
  loadDocumentLoaders();
});
</script>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.scale-enter-active,
.scale-leave-active {
  transition: all 0.2s ease;
}

.scale-enter-from,
.scale-leave-to {
  opacity: 0;
  transform: scale(0.95);
}

.custom-scrollbar {
  scrollbar-width: thin;
  scrollbar-color: #cbd5e1 transparent;
}

.custom-scrollbar::-webkit-scrollbar {
  width: 6px;
}

.custom-scrollbar::-webkit-scrollbar-track {
  background: transparent;
}

.custom-scrollbar::-webkit-scrollbar-thumb {
  background-color: #cbd5e1;
  border-radius: 3px;
}
</style>
