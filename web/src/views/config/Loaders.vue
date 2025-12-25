<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">加载器管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理文档加载器配置</p>
        </div>
      </div>

      <!-- 左右布局 -->
      <div class="flex gap-4" style="min-height: calc(100vh - 200px)">
        <!-- 左侧：文件类型分组列表 -->
        <div class="w-64 border-r border-gray-200 pr-4 overflow-y-auto">
          <div v-if="loading" class="flex items-center justify-center py-8">
            <div class="flex items-center gap-2 text-gray-500">
              <div
                class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"
              ></div>
              <span>加载中...</span>
            </div>
          </div>
          <div
            v-else-if="loaderGroups.length === 0"
            class="py-8 text-center text-gray-500"
          >
            暂无数据
          </div>
          <div v-else class="space-y-4">
            <div
              v-for="group in loaderGroups"
              :key="group.file_type_code"
              class="space-y-2"
            >
              <!-- 文件类型标题（可点击折叠/展开） -->
              <button
                @click="toggleGroup(group.file_type_code)"
                :class="[
                  'w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg font-medium text-xs uppercase tracking-wide transition-all duration-200 hover:shadow-sm hover:-translate-y-0.5 active:translate-y-0',
                  getFileTypeCodeStyle(group.file_type_code),
                ]"
              >
                <div class="flex items-center gap-2">
                  <span
                    :class="[
                      'inline-flex items-center justify-center w-5 h-5 rounded-md text-[10px] font-bold shadow-sm',
                      getFileTypeCodeBadgeStyle(group.file_type_code),
                    ]"
                  >
                    {{ group.file_type_code.charAt(0).toUpperCase() }}
                  </span>
                  <span>{{ group.file_type_code }}</span>
                  <span
                    class="inline-flex items-center justify-center px-1.5 py-0.5 rounded-full text-[10px] font-medium bg-white/60 backdrop-blur-sm min-w-[18px]"
                  >
                    {{ group.loaders.length }}
                  </span>
                </div>
                <ChevronDown
                  :class="[
                    'h-3.5 w-3.5 transition-transform duration-200 flex-shrink-0',
                    expandedGroups[group.file_type_code] ? '' : '-rotate-90',
                  ]"
                />
              </button>
              <!-- 加载器列表（根据折叠状态显示/隐藏） -->
              <div
                v-show="expandedGroups[group.file_type_code]"
                class="space-y-1"
              >
                <button
                  v-for="loader in group.loaders"
                  :key="loader.id"
                  @click="selectLoader(loader)"
                  :class="[
                    'w-full text-left px-3 py-2 rounded-lg text-sm transition-colors',
                    selectedLoader?.id === loader.id
                      ? 'bg-blue-50 text-blue-900 font-medium'
                      : 'text-gray-700 hover:bg-gray-50',
                  ]"
                >
                  <div class="flex items-center justify-between">
                    <span>{{ loader.display_name }}</span>
                    <span
                      :class="
                        loader.is_enable
                          ? 'bg-green-100 text-green-800'
                          : 'bg-gray-100 text-gray-800'
                      "
                      class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium"
                    >
                      {{ loader.is_enable ? "启用" : "禁用" }}
                    </span>
                  </div>
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 右侧：加载器详细信息 -->
        <div class="flex-1 overflow-y-auto">
          <div
            v-if="!selectedLoader && !isCreateMode"
            class="flex items-center justify-center h-full text-gray-500"
          >
            <div class="text-center">
              <p class="text-sm">请从左侧选择一个加载器</p>
              <p class="text-sm mt-2">或者点击"新增加载器"按钮创建新的加载器</p>
            </div>
          </div>
          <div v-else class="space-y-6">
            <!-- 标题栏 -->
            <div
              class="flex items-center justify-between border-b border-gray-200 pb-4 px-1"
            >
              <h3 class="text-sm font-semibold text-gray-900">
                {{
                  isCreateMode
                    ? "新增加载器"
                    : selectedLoader?.display_name || "加载器详情"
                }}
              </h3>
              <div class="flex items-center gap-3">
                <!-- 新增按钮 -->
                <button
                  v-if="!isCreateMode"
                  @click="enterCreateMode"
                  class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md shadow-blue-500/30 transition-all duration-200 hover:from-blue-700 hover:to-blue-800 hover:shadow-lg hover:shadow-blue-500/40 hover:-translate-y-0.5 active:translate-y-0 active:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9"
                >
                  新增
                </button>
                <!-- 启用/禁用按钮 -->
                <template v-if="selectedLoader && !isEditMode && !isCreateMode">
                  <button
                    v-if="selectedLoader.is_enable"
                    @click="handleDisable"
                    class="inline-flex items-center justify-center rounded-xl border-2 border-orange-400 bg-white px-5 py-2 text-sm font-semibold text-orange-700 shadow-sm transition-all duration-200 hover:bg-orange-50 hover:border-orange-500 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9"
                  >
                    禁用
                  </button>
                  <button
                    v-else
                    @click="handleEnable"
                    class="inline-flex items-center justify-center rounded-xl border-2 border-green-400 bg-white px-5 py-2 text-sm font-semibold text-green-700 shadow-sm transition-all duration-200 hover:bg-green-50 hover:border-green-500 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-green-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9"
                  >
                    启用
                  </button>
                </template>
                <!-- 编辑/取消编辑按钮 -->
                <template v-if="selectedLoader && !isCreateMode">
                  <button
                    v-if="!isEditMode"
                    @click="enterEditMode"
                    class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9"
                  >
                    编辑
                  </button>
                  <button
                    v-else
                    @click="cancelEdit"
                    class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9"
                  >
                    取消
                  </button>
                </template>
                <!-- 取消按钮（创建模式） -->
                <button
                  v-if="isCreateMode"
                  @click="cancelCreate"
                  class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9"
                >
                  取消
                </button>
                <!-- 保存按钮 -->
                <button
                  v-if="isEditMode || isCreateMode"
                  @click="handleSave"
                  :disabled="saving"
                  class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md shadow-blue-500/30 transition-all duration-200 hover:from-blue-700 hover:to-blue-800 hover:shadow-lg hover:shadow-blue-500/40 hover:-translate-y-0.5 active:translate-y-0 active:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 disabled:hover:shadow-md h-9"
                >
                  {{ saving ? "保存中..." : "保存" }}
                </button>
              </div>
            </div>

            <!-- 详细信息表单 -->
            <div
              class="space-y-6 bg-gradient-to-br from-gray-50/50 to-white rounded-2xl p-6 border border-gray-100 shadow-sm"
            >
              <!-- 第一行：加载器代码、显示名称、状态 -->
              <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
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
                    class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder="请输入加载器代码"
                  />
                  <div
                    v-else
                    :class="
                      getLoaderCodeColorClass(selectedLoader?.loader_code || '')
                    "
                    class="w-full px-4 py-2.5 rounded-xl text-sm font-medium border shadow-sm"
                  >
                    {{ selectedLoader?.loader_code }}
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
                    :disabled="!isEditMode && !isCreateMode"
                    type="text"
                    class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gray-50 disabled:text-gray-600 disabled:cursor-not-allowed"
                    placeholder="请输入显示名称"
                  />
                </div>

                <!-- 状态 -->
                <div>
                  <label class="block text-sm font-semibold text-gray-700 mb-2">
                    状态
                  </label>
                  <div
                    v-if="selectedLoader && !isCreateMode"
                    class="w-full px-4 py-2.5 bg-gradient-to-r from-gray-50 to-gray-50/50 border border-gray-200 rounded-xl shadow-inner"
                  >
                    <span
                      :class="
                        selectedLoader.is_enable
                          ? 'bg-green-100 text-green-800'
                          : 'bg-gray-100 text-gray-800'
                      "
                      class="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold shadow-sm"
                    >
                      {{ selectedLoader.is_enable ? "启用" : "禁用" }}
                    </span>
                  </div>
                  <div
                    v-else-if="isCreateMode"
                    class="w-full px-4 py-2.5 bg-gradient-to-r from-gray-50 to-gray-50/50 border border-gray-200 rounded-xl text-sm text-gray-500 shadow-inner"
                  >
                    <span
                      class="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium"
                    >
                      默认启用
                    </span>
                  </div>
                </div>
              </div>

              <!-- 第二行：文件类型代码、类路径 -->
              <div class="grid grid-cols-1 lg:grid-cols-[200px_1fr] gap-6">
                <!-- 文件类型代码 -->
                <div>
                  <label class="block text-sm font-semibold text-gray-700 mb-2">
                    文件类型
                    <span class="text-red-500 ml-1">*</span>
                  </label>
                  <div class="flex items-center gap-2">
                    <select
                      v-if="isCreateMode"
                      v-model="formData.file_type_code"
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      :disabled="loadingFileTypes"
                    >
                      <option value="">请选择</option>
                      <option
                        v-for="fileType in fileTypes"
                        :key="fileType.type_code"
                        :value="fileType.type_code"
                      >
                        {{ fileType.type_code }}
                      </option>
                    </select>
                  </div>
                  <div
                    v-if="!isCreateMode"
                    :class="
                      getFileTypeCodeColorClass(
                        selectedLoader?.file_type_code || ''
                      )
                    "
                    class="w-full px-3 py-2.5 rounded-xl text-sm font-medium border shadow-sm"
                  >
                    {{ selectedLoader?.file_type_code }}
                  </div>
                  <span
                    v-if="isCreateMode && formData.file_type_code"
                    class="mt-1 block text-xs text-gray-600"
                    :title="getFileTypeDisplayName(formData.file_type_code)"
                  >
                    {{ getFileTypeDisplayName(formData.file_type_code) }}
                  </span>
                </div>

                <!-- 类路径 -->
                <div>
                  <label class="block text-sm font-semibold text-gray-700 mb-2">
                    类路径
                    <span class="text-red-500 ml-1">*</span>
                  </label>
                  <input
                    v-model="formData.class_path"
                    :disabled="!isEditMode && !isCreateMode"
                    type="text"
                    class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gray-50 disabled:text-gray-600 disabled:cursor-not-allowed font-mono"
                    placeholder="请输入类路径"
                  />
                </div>
              </div>

              <!-- 第三行：支持的切块策略 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  支持的切块策略
                </label>
                <div
                  v-if="isEditMode || isCreateMode"
                  class="border border-gray-300 rounded-xl p-3 bg-white shadow-sm"
                  :class="{ 'opacity-50': loadingChunkStrategies }"
                >
                  <div
                    v-if="loadingChunkStrategies"
                    class="text-center text-xs text-gray-500 py-3"
                  >
                    加载中...
                  </div>
                  <div
                    v-else-if="
                      !loadingChunkStrategies && chunkStrategies.length === 0
                    "
                    class="text-center text-xs text-gray-500 py-3"
                  >
                    暂无切块策略
                  </div>
                  <div v-else class="flex flex-wrap gap-2">
                    <label
                      v-for="strategy in chunkStrategies"
                      :key="strategy.strategy_code"
                      :class="[
                        'inline-flex items-center gap-2 px-3 py-1.5 border rounded-lg cursor-pointer transition-all hover:shadow-md hover:-translate-y-0.5 active:translate-y-0',
                        selectedChunkStrategies.includes(strategy.strategy_code)
                          ? getChunkStrategyColorClass(strategy.strategy_code) +
                            ' shadow-sm'
                          : getChunkStrategyColorClass(strategy.strategy_code) +
                            ' opacity-70 hover:opacity-100',
                      ]"
                      :title="strategy.description || ''"
                    >
                      <input
                        type="checkbox"
                        :value="strategy.strategy_code"
                        v-model="selectedChunkStrategies"
                        class="h-3.5 w-3.5 text-blue-600 focus:ring-blue-500 border-gray-300 rounded"
                      />
                      <span class="text-xs font-medium">
                        {{ strategy.strategy_code }}
                      </span>
                    </label>
                  </div>
                </div>
                <div
                  v-else
                  class="w-full px-4 py-3 bg-gradient-to-br from-gray-50 to-gray-50/50 border border-gray-200 rounded-xl text-sm text-gray-700 shadow-inner"
                >
                  <div
                    v-if="selectedLoader?.supported_chunk_strategy?.length"
                    class="flex flex-wrap gap-2"
                  >
                    <span
                      v-for="code in selectedLoader.supported_chunk_strategy"
                      :key="code"
                      :class="getChunkStrategyColorClass(code)"
                      class="inline-flex items-center px-3 py-1.5 rounded-lg text-xs font-medium border shadow-sm"
                    >
                      {{ code }}
                    </span>
                  </div>
                  <span v-else class="text-gray-400 italic">暂无</span>
                </div>
              </div>

              <!-- 第四行：描述 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  描述
                </label>
                <textarea
                  v-model="formData.description"
                  :disabled="!isEditMode && !isCreateMode"
                  rows="3"
                  class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gray-50 disabled:text-gray-600 disabled:cursor-not-allowed"
                  placeholder="请输入描述"
                ></textarea>
              </div>

              <!-- 第五行：参数配置 -->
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
                <!-- 折叠状态预览 -->
                <div
                  v-if="!parametersExpanded"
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
                <!-- 展开状态 -->
                <div
                  v-show="parametersExpanded"
                  class="rounded-xl border border-gray-200 bg-white shadow-sm overflow-hidden"
                >
                  <JsonEditor
                    v-if="isEditMode || isCreateMode"
                    v-model="formData.parametersJson"
                    label=""
                    hint="请输入JSON格式的参数配置"
                  />
                  <textarea
                    v-else
                    :value="formData.parametersJson"
                    rows="8"
                    readonly
                    class="w-full px-4 py-3 bg-gradient-to-br from-gray-50 to-gray-50/50 border-0 text-sm text-gray-700 font-mono resize-none shadow-inner"
                  ></textarea>
                </div>
              </div>

              <!-- 只读信息（时间信息） -->
              <template v-if="selectedLoader && !isEditMode && !isCreateMode">
                <div
                  class="grid grid-cols-1 lg:grid-cols-2 gap-6 pt-6 border-t border-gray-200"
                >
                  <div>
                    <label
                      class="block text-sm font-semibold text-gray-700 mb-2"
                    >
                      更新时间
                    </label>
                    <div
                      class="w-full px-4 py-2.5 bg-gradient-to-r from-gray-50 to-gray-50/50 border border-gray-200 rounded-xl text-sm text-gray-700 font-mono shadow-inner"
                    >
                      {{ formatDateTime(selectedLoader.updated_at) }}
                    </div>
                  </div>
                </div>
              </template>
            </div>
          </div>
        </div>
      </div>
    </div>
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
  type DocumentLoader,
  type DocumentLoaderCreate,
  type DocumentLoaderGroup,
  type DocumentLoaderUpdate,
} from "@/api/documentLoaderApi";
import { getFileTypes, type FileType } from "@/api/fileTypeApi";
import JsonEditor from "@/components/ui/JsonEditor.vue";
import { useToast } from "@/composables/useToast";
import { formatDateTime } from "@/utils/formatters";
import { ChevronDown } from "lucide-vue-next";
import { onMounted, reactive, ref } from "vue";

// Toast 通知
const toast = useToast();

// 数据
const loaderGroups = ref<DocumentLoaderGroup[]>([]);
const loading = ref(false);
const selectedLoader = ref<DocumentLoader | null>(null);
const isEditMode = ref(false);
const isCreateMode = ref(false);
const saving = ref(false);
// 保存进入创建模式之前选中的加载器
const previousSelectedLoader = ref<DocumentLoader | null>(null);
// 折叠/展开状态（使用对象存储展开的文件类型代码，默认全部折叠）
const expandedGroups = ref<Record<string, boolean>>({});
// 文件类型列表
const fileTypes = ref<FileType[]>([]);
const loadingFileTypes = ref(false);
// 切块策略列表
const chunkStrategies = ref<ChunkingStrategy[]>([]);
const loadingChunkStrategies = ref(false);
// 选中的切块策略（用于多选）
const selectedChunkStrategies = ref<string[]>([]);
// 参数配置折叠/展开状态（默认折叠）
const parametersExpanded = ref(false);

// 表单数据
const formData = reactive({
  loader_code: "",
  file_type_code: "",
  display_name: "",
  description: "",
  class_path: "",
  parametersJson: "[]",
  supported_chunk_strategy_text: "",
});

// 切换分组折叠/展开
const toggleGroup = (fileTypeCode: string) => {
  expandedGroups.value[fileTypeCode] = !(
    expandedGroups.value[fileTypeCode] ?? false
  );
};

// 加载文件类型列表
const loadFileTypes = async () => {
  loadingFileTypes.value = true;
  try {
    const response = await getFileTypes(1, 100); // 获取前100条，应该足够
    if (response.success) {
      fileTypes.value = response.data.items;
    }
  } catch (error) {
    console.error("加载文件类型失败:", error);
    toast.error("加载文件类型失败，请稍后重试");
  } finally {
    loadingFileTypes.value = false;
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

// 根据文件类型代码获取显示名称
const getFileTypeDisplayName = (typeCode: string): string => {
  const fileType = fileTypes.value.find((ft) => ft.type_code === typeCode);
  return fileType?.display_name || typeCode;
};

// 获取文件类型代码的样式类（用于按钮背景）
const getFileTypeCodeStyle = (typeCode: string): string => {
  const styles = [
    "bg-gradient-to-r from-blue-50 to-blue-100/50 text-blue-800 border border-blue-200/50 hover:from-blue-100 hover:to-blue-200/50",
    "bg-gradient-to-r from-green-50 to-green-100/50 text-green-800 border border-green-200/50 hover:from-green-100 hover:to-green-200/50",
    "bg-gradient-to-r from-purple-50 to-purple-100/50 text-purple-800 border border-purple-200/50 hover:from-purple-100 hover:to-purple-200/50",
    "bg-gradient-to-r from-pink-50 to-pink-100/50 text-pink-800 border border-pink-200/50 hover:from-pink-100 hover:to-pink-200/50",
    "bg-gradient-to-r from-indigo-50 to-indigo-100/50 text-indigo-800 border border-indigo-200/50 hover:from-indigo-100 hover:to-indigo-200/50",
    "bg-gradient-to-r from-yellow-50 to-yellow-100/50 text-yellow-800 border border-yellow-200/50 hover:from-yellow-100 hover:to-yellow-200/50",
    "bg-gradient-to-r from-red-50 to-red-100/50 text-red-800 border border-red-200/50 hover:from-red-100 hover:to-red-200/50",
    "bg-gradient-to-r from-teal-50 to-teal-100/50 text-teal-800 border border-teal-200/50 hover:from-teal-100 hover:to-teal-200/50",
    "bg-gradient-to-r from-orange-50 to-orange-100/50 text-orange-800 border border-orange-200/50 hover:from-orange-100 hover:to-orange-200/50",
    "bg-gradient-to-r from-cyan-50 to-cyan-100/50 text-cyan-800 border border-cyan-200/50 hover:from-cyan-100 hover:to-cyan-200/50",
  ];
  // 根据类型代码的哈希值选择样式
  let hash = 0;
  for (let i = 0; i < typeCode.length; i++) {
    hash = typeCode.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % styles.length;
  return styles[index];
};

// 获取文件类型代码的徽章样式类（用于首字母徽章）
const getFileTypeCodeBadgeStyle = (typeCode: string): string => {
  const styles = [
    "bg-blue-500 text-white",
    "bg-green-500 text-white",
    "bg-purple-500 text-white",
    "bg-pink-500 text-white",
    "bg-indigo-500 text-white",
    "bg-yellow-500 text-white",
    "bg-red-500 text-white",
    "bg-teal-500 text-white",
    "bg-orange-500 text-white",
    "bg-cyan-500 text-white",
  ];
  // 使用相同的哈希算法确保颜色一致
  let hash = 0;
  for (let i = 0; i < typeCode.length; i++) {
    hash = typeCode.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % styles.length;
  return styles[index];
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
  // 根据策略代码的哈希值选择颜色
  let hash = 0;
  for (let i = 0; i < strategyCode.length; i++) {
    hash = strategyCode.charCodeAt(i) + ((hash << 5) - hash);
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

// 获取文件类型代码的颜色类（用于显示）
const getFileTypeCodeColorClass = (fileTypeCode: string): string => {
  if (!fileTypeCode) return "bg-gray-50 text-gray-700 border-gray-200";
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
  for (let i = 0; i < fileTypeCode.length; i++) {
    hash = fileTypeCode.charCodeAt(i) + ((hash << 5) - hash);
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

// 加载数据
const loadDocumentLoaders = async () => {
  loading.value = true;
  try {
    const response = await getDocumentLoaders();
    if (response.success) {
      loaderGroups.value = response.data;
      // 默认所有分组都折叠
      expandedGroups.value = {};
    }
  } catch (error) {
    console.error("加载文档加载器失败:", error);
    toast.error("加载文档加载器失败，请稍后重试");
  } finally {
    loading.value = false;
  }
};

// 选择加载器
const selectLoader = (loader: DocumentLoader) => {
  selectedLoader.value = loader;
  isEditMode.value = false;
  isCreateMode.value = false;
  resetFormData();
  fillFormData(loader);
};

// 进入编辑模式
const enterEditMode = () => {
  if (selectedLoader.value) {
    isEditMode.value = true;
    fillFormData(selectedLoader.value);
  }
};

// 取消编辑
const cancelEdit = () => {
  isEditMode.value = false;
  if (selectedLoader.value) {
    fillFormData(selectedLoader.value);
  }
};

// 进入创建模式
const enterCreateMode = () => {
  // 保存当前选中的加载器
  previousSelectedLoader.value = selectedLoader.value;
  isCreateMode.value = true;
  selectedLoader.value = null;
  isEditMode.value = false;
  resetFormData();
};

// 取消创建
const cancelCreate = () => {
  isCreateMode.value = false;
  // 恢复之前选中的加载器
  if (previousSelectedLoader.value) {
    selectedLoader.value = previousSelectedLoader.value;
    fillFormData(previousSelectedLoader.value);
  } else {
    selectedLoader.value = null;
    resetFormData();
  }
  previousSelectedLoader.value = null;
};

// 填充表单数据
const fillFormData = (loader: DocumentLoader) => {
  formData.display_name = loader.display_name;
  formData.description = loader.description || "";
  formData.class_path = loader.class_path;
  formData.parametersJson = loader.parameters
    ? JSON.stringify(loader.parameters, null, 2)
    : "[]";
  // 设置选中的切块策略
  selectedChunkStrategies.value = loader.supported_chunk_strategy || [];
};

// 重置表单数据
const resetFormData = () => {
  formData.loader_code = "";
  formData.file_type_code = "";
  formData.display_name = "";
  formData.description = "";
  formData.class_path = "";
  formData.parametersJson = "[]";
  selectedChunkStrategies.value = [];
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
      if (!formData.file_type_code.trim()) {
        toast.warning("请输入文件类型代码");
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

    if (isEditMode.value && selectedLoader.value) {
      // 更新
      const updateData: DocumentLoaderUpdate = {
        display_name: formData.display_name.trim(),
        description: formData.description.trim() || null,
        class_path: formData.class_path.trim(),
        parameters: parameters,
        supported_chunk_strategy: supported_chunk_strategy,
      };
      const response = await updateDocumentLoader(
        selectedLoader.value.loader_code,
        updateData
      );
      if (response.success) {
        toast.success("加载器更新成功");
        isEditMode.value = false;
        await loadDocumentLoaders();
        // 重新选择更新后的加载器
        const updatedLoader = loaderGroups.value
          .flatMap((g) => g.loaders)
          .find((l) => l.id === response.data.id);
        if (updatedLoader) {
          selectLoader(updatedLoader);
        }
      } else {
        toast.error(response.message || "更新失败");
      }
    } else if (isCreateMode.value) {
      // 创建
      const createData: DocumentLoaderCreate = {
        loader_code: formData.loader_code.trim(),
        file_type_code: formData.file_type_code.trim(),
        display_name: formData.display_name.trim(),
        description: formData.description.trim() || null,
        class_path: formData.class_path.trim(),
        parameters: parameters,
        supported_chunk_strategy: supported_chunk_strategy,
      };
      const response = await createDocumentLoader(createData);
      if (response.success) {
        toast.success("加载器创建成功");
        isCreateMode.value = false;
        await loadDocumentLoaders();
        // 选择新创建的加载器
        const newLoader = loaderGroups.value
          .flatMap((g) => g.loaders)
          .find((l) => l.loader_code === response.data.loader_code);
        if (newLoader) {
          selectLoader(newLoader);
        } else {
          // 如果没有找到，清空选中状态
          selectedLoader.value = null;
          resetFormData();
        }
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
const handleEnable = async () => {
  if (!selectedLoader.value) return;
  try {
    const response = await enableDocumentLoader(
      selectedLoader.value.loader_code
    );
    if (response.success) {
      toast.success("加载器启用成功");
      await loadDocumentLoaders();
      const updatedLoader = loaderGroups.value
        .flatMap((g) => g.loaders)
        .find((l) => l.id === response.data.id);
      if (updatedLoader) {
        selectLoader(updatedLoader);
      }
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
const handleDisable = async () => {
  if (!selectedLoader.value) return;
  try {
    const response = await disableDocumentLoader(
      selectedLoader.value.loader_code
    );
    if (response.success) {
      toast.success("加载器禁用成功");
      await loadDocumentLoaders();
      const updatedLoader = loaderGroups.value
        .flatMap((g) => g.loaders)
        .find((l) => l.id === response.data.id);
      if (updatedLoader) {
        selectLoader(updatedLoader);
      }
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
  loadFileTypes();
  loadChunkStrategies();
});
</script>
