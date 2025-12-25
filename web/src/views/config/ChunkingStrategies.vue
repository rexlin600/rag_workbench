<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">分块策略管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理文档分块策略配置</p>
        </div>
        <button
          @click="openCreateDialog"
          class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9 gap-2"
        >
          <Plus class="h-4 w-4" />
          新增策略
        </button>
      </div>

      <!-- 表格 -->
      <div class="rounded-md border border-gray-200 overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr
                class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80"
              >
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  策略代码
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  分类
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  显示名称
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  类路径
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  状态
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
              <tr
                v-if="loading"
                class="border-b border-gray-200 transition-colors"
              >
                <td
                  colspan="7"
                  class="h-24 px-4 text-center align-middle text-sm text-gray-500"
                >
                  <div class="flex items-center justify-center gap-2">
                    <div
                      class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"
                    ></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr
                v-else-if="chunkStrategies.length === 0"
                class="border-b border-gray-200 transition-colors"
              >
                <td
                  colspan="7"
                  class="h-24 px-4 text-center align-middle text-sm text-gray-500"
                >
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in chunkStrategies"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getStrategyCodeColorClass(item.strategy_code)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.strategy_code }}
                  </span>
                </td>
                <td
                  class="h-12 px-4 align-middle text-sm text-gray-500 font-medium uppercase"
                >
                  {{ item.category || "-" }}
                </td>
                <td
                  class="h-12 px-4 align-middle text-sm font-medium text-gray-900"
                >
                  <span class="inline-flex items-center gap-1.5">
                    <span v-if="item.icon" class="text-sm">{{
                      item.icon
                    }}</span>
                    <span>{{ item.display_name }}</span>
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    v-if="item.class_path"
                    class="text-gray-600 font-mono text-xs truncate max-w-[300px]"
                    :title="item.class_path"
                  >
                    {{ item.class_path }}
                  </span>
                  <span v-else class="text-gray-400">-</span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="
                      item.is_enable
                        ? 'bg-green-100 text-green-800'
                        : 'bg-gray-100 text-gray-800'
                    "
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.is_enable ? "启用" : "禁用" }}
                  </span>
                </td>
                <td
                  class="h-12 px-4 align-middle text-sm text-gray-500 font-mono"
                >
                  {{ formatDateTime(item.updated_at) }}
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openEditDialog(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      编辑
                    </button>
                    <button
                      v-if="item.is_enable"
                      @click="handleDisable(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-orange-600 hover:text-orange-900 hover:underline h-9 px-3"
                    >
                      禁用
                    </button>
                    <button
                      v-else
                      @click="handleEnable(item)"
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

      <!-- 分页 -->
      <div
        v-if="pagination && pagination.total_pages > 0"
        class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4"
      >
        <div class="text-sm text-gray-700">
          显示第 {{ (pagination.page - 1) * pagination.page_size + 1 }} 到
          {{
            Math.min(pagination.page * pagination.page_size, pagination.total)
          }}
          条，共 {{ pagination.total }} 条
        </div>
        <div class="flex items-center gap-2">
          <button
            @click="changePage(pagination.page - 1)"
            :disabled="pagination.page <= 1"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 新增/编辑对话框 -->
    <div
      v-if="showDialog"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div
        class="bg-white rounded-2xl shadow-xl w-full max-w-4xl mx-auto flex flex-col max-h-[95vh] overflow-hidden"
        @click.stop
      >
        <!-- 标题栏 -->
        <div
          class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white"
        >
          <h3 class="text-xl font-semibold text-gray-900">
            {{ isEditMode ? "编辑分块策略" : "新增分块策略" }}
          </h3>
          <button
            @click="closeDialog"
            type="button"
            class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单内容区域 -->
        <div
          class="flex-1 overflow-y-auto px-6 py-6 bg-gradient-to-br from-gray-50/50 to-white"
        >
          <form @submit.prevent="handleSubmit" class="space-y-6">
            <!-- 第一行：策略代码、分类、显示名称、图标 -->
            <div class="grid grid-cols-[1fr_0.8fr_2fr_0.6fr] gap-4">
              <!-- 策略代码 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  策略代码<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.strategy_code"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed"
                  placeholder="例如: fixed_size"
                />
                <p
                  v-if="isEditMode"
                  class="text-xs text-gray-500 mt-2 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg inline-block"
                >
                  策略代码创建后不可修改
                </p>
              </div>

              <!-- 分类 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  分类
                </label>
                <select
                  v-model="formData.category"
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                >
                  <option value="">请选择分类</option>
                  <option
                    v-for="category in categoryOptions"
                    :key="category.value"
                    :value="category.value"
                  >
                    {{ category.label }}
                  </option>
                </select>
                <div v-if="formData.category" class="mt-2">
                  <span
                    :class="getCategoryColorClass(formData.category)"
                    class="inline-flex items-center px-3 py-1 rounded-lg text-xs font-medium border"
                  >
                    {{ formData.category }}
                  </span>
                </div>
              </div>

              <!-- 显示名称 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  显示名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.display_name"
                  type="text"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: 固定大小分块"
                />
              </div>

              <!-- 图标 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  图标
                </label>
                <input
                  v-model="formData.icon"
                  type="text"
                  maxlength="10"
                  class="w-full px-2 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="🧠"
                />
              </div>
            </div>

            <!-- 类路径 -->
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-2">
                类路径
              </label>
              <input
                v-model="formData.class_path"
                type="text"
                class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 font-mono"
                placeholder="例如: app.core.function.chunks.strategies.simple_chunk.SimpleChunk"
              />
            </div>

            <!-- 第二行：使用场景、描述并排 -->
            <div class="grid grid-cols-2 gap-4">
              <!-- 使用场景 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  使用场景
                </label>
                <div class="flex flex-wrap items-center gap-2.5 mb-3">
                  <!-- 已添加的使用场景标签块 -->
                  <div
                    v-for="useCase in nonEmptyUseCases"
                    :key="useCase"
                    :class="getUseCaseColorClass(useCase)"
                    class="relative inline-flex items-center px-4 py-2 pr-1 rounded-lg text-sm font-medium border transition-colors"
                  >
                    <span class="mr-1">{{ useCase }}</span>
                    <button
                      @click.stop="removeUseCaseByValue(useCase)"
                      type="button"
                      class="absolute -top-2 -right-2 w-5 h-5 flex items-center justify-center bg-white border border-gray-300 rounded-full text-gray-400 hover:text-red-600 hover:border-red-300 transition-colors text-xs shadow-sm"
                    >
                      <X class="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <!-- 添加使用场景按钮 -->
                  <button
                    @click="showNewUseCaseInput = true"
                    v-if="!showNewUseCaseInput"
                    type="button"
                    class="inline-flex items-center gap-1.5 px-4 py-2 text-sm text-blue-600 hover:text-blue-700 border border-dashed border-blue-300 rounded-lg hover:bg-blue-50 transition-colors font-medium"
                  >
                    <Plus class="w-4 h-4" />
                    添加使用场景
                  </button>
                  <!-- 新使用场景输入框 -->
                  <div
                    v-if="showNewUseCaseInput"
                    class="inline-flex items-center gap-2"
                  >
                    <input
                      v-model="newUseCase"
                      @keyup.enter="handleAddUseCase"
                      @blur="handleAddUseCase"
                      type="text"
                      class="w-32 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="输入使用场景"
                      ref="newUseCaseInput"
                    />
                  </div>
                </div>
              </div>

              <!-- 描述 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  描述
                </label>
                <textarea
                  v-model="formData.description"
                  rows="3"
                  class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="请输入策略描述"
                ></textarea>
              </div>
            </div>

            <!-- 第三行：参数配置（默认折叠） -->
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
                  v-model="parametersJson"
                  label=""
                  hint="JSON 格式的参数配置列表，必须是数组格式"
                  :height="'350px'"
                  @error="handleJsonError"
                />
              </div>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-3 pt-4 border-t border-gray-200">
              <button
                @click="closeDialog"
                type="button"
                class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 h-9"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="submitting || jsonError !== null"
                class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md shadow-blue-500/30 transition-all duration-200 hover:from-blue-700 hover:to-blue-800 hover:shadow-lg hover:shadow-blue-500/40 hover:-translate-y-0.5 active:translate-y-0 active:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 disabled:hover:shadow-md h-9"
              >
                {{ submitting ? "提交中..." : isEditMode ? "更新" : "创建" }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- 使用场景详情对话框 -->
    <div
      v-if="showUseCasesDetailDialog"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
      @click.self="closeUseCasesDetailDialog"
    >
      <div
        class="bg-white rounded-lg shadow-xl w-full max-w-md mx-auto"
        @click.stop
      >
        <div
          class="flex items-center justify-between px-6 py-4 border-b border-gray-200"
        >
          <h3 class="text-lg font-semibold text-gray-900">使用场景</h3>
          <button
            @click="closeUseCasesDetailDialog"
            type="button"
            class="text-gray-400 hover:text-gray-600 transition-colors"
          >
            <X class="w-5 h-5" />
          </button>
        </div>
        <div class="px-6 py-4">
          <div
            v-if="useCasesToShow.length === 0"
            class="text-sm text-gray-500 text-center py-4"
          >
            暂无使用场景
          </div>
          <ul v-else class="space-y-2">
            <li
              v-for="(useCase, index) in useCasesToShow"
              :key="index"
              class="flex items-start gap-2 text-sm text-gray-700"
            >
              <span
                class="flex-shrink-0 w-5 h-5 rounded-full bg-blue-100 text-blue-600 flex items-center justify-center text-xs font-medium mt-0.5"
              >
                {{ index + 1 }}
              </span>
              <span class="flex-1">{{ useCase }}</span>
            </li>
          </ul>
        </div>
        <div class="px-6 py-4 border-t border-gray-200 flex justify-end">
          <button
            @click="closeUseCasesDetailDialog"
            type="button"
            class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 text-sm font-medium transition-colors"
          >
            关闭
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  createChunkStrategy,
  disableChunkStrategy,
  enableChunkStrategy,
  getChunkStrategies,
  updateChunkStrategy,
  type ChunkingStrategy,
  type ChunkingStrategyCreate,
  type ChunkingStrategyUpdate,
  type PaginationResponse,
} from "@/api/chunkStrategyApi";
import JsonEditor from "@/components/ui/JsonEditor.vue";
import { useToast } from "@/composables/useToast";
import { ChevronDown, Plus, X } from "lucide-vue-next";
import { computed, nextTick, onMounted, reactive, ref, watch } from "vue";

// Toast 通知
const toast = useToast();

// 分类选项
const categoryOptions = [
  { value: "basic", label: "基本策略" },
  { value: "precise_control", label: "精确控制策略" },
  { value: "experimental", label: "试验性策略" },
];

// 获取分类标签
const getCategoryLabel = (value: string | null): string => {
  if (!value) return "";
  const option = categoryOptions.find((opt) => opt.value === value);
  return option ? option.label : value;
};

// 获取分类颜色类
const getCategoryColorClass = (value: string | null): string => {
  if (!value) return "bg-gray-100 text-gray-700 border-gray-200";
  const colorMap: Record<string, string> = {
    basic: "bg-blue-100 text-blue-700 border-blue-200",
    precise_control: "bg-green-100 text-green-700 border-green-200",
    experimental: "bg-orange-100 text-orange-700 border-orange-200",
  };
  return colorMap[value] || "bg-gray-100 text-gray-700 border-gray-200";
};

// 数据
const chunkStrategies = ref<ChunkingStrategy[]>([]);
const loading = ref(false);
const pagination = ref<PaginationResponse | null>(null);
const currentPage = ref(1);
const pageSize = ref(20);

// 对话框
const showDialog = ref(false);
const isEditMode = ref(false);
const submitting = ref(false);
// 参数配置折叠/展开状态（默认折叠）
const parametersExpanded = ref(false);
// 使用场景输入
const showNewUseCaseInput = ref(false);
const newUseCase = ref("");
const newUseCaseInput = ref<HTMLInputElement | null>(null);

// 使用场景详情对话框
const showUseCasesDetailDialog = ref(false);
const useCasesToShow = ref<string[]>([]);

const formData = reactive<ChunkingStrategyCreate & { id?: number }>({
  strategy_code: "",
  display_name: "",
  category: null,
  icon: null,
  description: null,
  use_cases: [""],
  class_path: null,
  parameters: null,
  is_enable: true,
});

// 参数配置 JSON 字符串（用于编辑）
const parametersJson = ref("");
const jsonError = ref<string | null>(null);

// 将 parametersJson 转换为 parameters
const parseParameters = (): Array<Record<string, any>> | null => {
  if (!parametersJson.value.trim()) {
    return null;
  }
  try {
    const parsed = JSON.parse(parametersJson.value);
    return Array.isArray(parsed) ? parsed : null;
  } catch (e) {
    return null;
  }
};

// 将 parameters 转换为 JSON 字符串
const formatParameters = (
  params: Array<Record<string, any>> | null
): string => {
  if (!params || !Array.isArray(params)) {
    return "";
  }
  try {
    return JSON.stringify(params, null, 2);
  } catch (e) {
    return "";
  }
};

// 加载数据
const loadChunkStrategies = async () => {
  loading.value = true;
  try {
    const response = await getChunkStrategies(
      currentPage.value,
      pageSize.value
    );
    if (response.success) {
      chunkStrategies.value = response.data.items;
      pagination.value = response.data.pagination;
    }
  } catch (error) {
    console.error("加载分块策略失败:", error);
    toast.error("加载分块策略失败，请稍后重试");
  } finally {
    loading.value = false;
  }
};

// 切换页码
const changePage = (page: number) => {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page;
    loadChunkStrategies();
  }
};

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false;
  formData.strategy_code = "";
  formData.display_name = "";
  formData.category = null;
  formData.icon = null;
  formData.description = null;
  formData.use_cases = [];
  formData.class_path = null;
  formData.parameters = null;
  formData.is_enable = true;
  parametersJson.value = "";
  showNewUseCaseInput.value = false;
  newUseCase.value = "";
  showDialog.value = true;
};

// 打开编辑对话框
const openEditDialog = (item: ChunkingStrategy) => {
  isEditMode.value = true;
  formData.id = item.id;
  formData.strategy_code = item.strategy_code;
  formData.display_name = item.display_name;
  formData.category = item.category || null;
  formData.icon = item.icon || null;
  formData.description = item.description || null;
  formData.use_cases =
    item.use_cases && item.use_cases.length > 0 ? [...item.use_cases] : [];
  formData.class_path = item.class_path || null;
  formData.parameters = item.parameters;
  // 注意：编辑时不允许修改 is_enable，所以不设置它
  parametersJson.value = formatParameters(item.parameters);
  showNewUseCaseInput.value = false;
  newUseCase.value = "";
  showDialog.value = true;
};

// 关闭对话框
const closeDialog = () => {
  showDialog.value = false;
  submitting.value = false;
  parametersExpanded.value = false;
  showNewUseCaseInput.value = false;
  newUseCase.value = "";
};

// 获取参数配置预览文本
const getParametersPreview = (): string => {
  try {
    const parsed = JSON.parse(parametersJson.value);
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

// 添加使用场景
const handleAddUseCase = () => {
  const useCase = newUseCase.value.trim();
  if (useCase) {
    // 检查是否已存在
    if (!formData.use_cases.includes(useCase)) {
      formData.use_cases.push(useCase);
      newUseCase.value = "";
      showNewUseCaseInput.value = false;
    } else {
      toast.warning("该使用场景已存在");
      newUseCase.value = "";
    }
  } else {
    showNewUseCaseInput.value = false;
  }
};

// 非空使用场景列表（用于标签显示）
const nonEmptyUseCases = computed(() => {
  return formData.use_cases.filter((uc) => uc.trim() !== "");
});

// 根据值删除使用场景
const removeUseCaseByValue = (value: string) => {
  const index = formData.use_cases.findIndex((uc) => uc === value);
  if (index !== -1) {
    formData.use_cases.splice(index, 1);
  }
};

// 获取使用场景的颜色类
const getUseCaseColorClass = (useCase: string): string => {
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
  for (let i = 0; i < useCase.length; i++) {
    hash = useCase.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % colors.length;
  return colors[index];
};

// JSON错误处理
const handleJsonError = (error: string | null) => {
  jsonError.value = error;
};

// 提交表单
const handleSubmit = async () => {
  submitting.value = true;
  try {
    // 过滤空使用场景
    const useCases = formData.use_cases.filter((uc) => uc && uc.trim() !== "");

    // 解析参数配置
    const parameters = parseParameters();
    if (parametersJson.value.trim() && !parameters) {
      toast.warning("参数配置格式不正确，请输入有效的 JSON 格式");
      submitting.value = false;
      return;
    }
    if (jsonError.value) {
      toast.warning("请先修复 JSON 格式错误");
      submitting.value = false;
      return;
    }

    if (isEditMode.value) {
      // 更新（注意：不允许修改 is_enable）
      const updateData: ChunkingStrategyUpdate = {
        display_name: formData.display_name.trim(),
        category: formData.category?.trim() || null,
        icon: formData.icon?.trim() || null,
        description: formData.description?.trim() || null,
        use_cases: useCases.length > 0 ? useCases : null,
        class_path: formData.class_path?.trim() || null,
        parameters: parameters,
      };
      const response = await updateChunkStrategy(
        formData.strategy_code,
        updateData
      );
      if (response.success) {
        toast.success("分块策略更新成功");
        closeDialog();
        loadChunkStrategies();
      } else {
        toast.error(response.message || "更新失败");
      }
    } else {
      // 创建
      const createData: ChunkingStrategyCreate = {
        strategy_code: formData.strategy_code.trim(),
        display_name: formData.display_name.trim(),
        category: formData.category?.trim() || null,
        icon: formData.icon?.trim() || null,
        description: formData.description?.trim() || null,
        use_cases: useCases.length > 0 ? useCases : null,
        class_path: formData.class_path?.trim() || null,
        parameters: parameters,
        is_enable: formData.is_enable ?? true,
      };
      const response = await createChunkStrategy(createData);
      if (response.success) {
        toast.success("分块策略创建成功");
        closeDialog();
        loadChunkStrategies();
      } else {
        toast.error(response.message || "创建失败");
      }
    }
  } catch (error: any) {
    console.error("提交失败:", error);
    const message =
      error.response?.data?.detail || error.message || "操作失败，请稍后重试";
    toast.error(message);
  } finally {
    submitting.value = false;
  }
};

// 启用策略
const handleEnable = async (item: ChunkingStrategy) => {
  try {
    const response = await enableChunkStrategy(item.strategy_code);
    if (response.success) {
      toast.success("分块策略已启用");
      loadChunkStrategies();
    } else {
      toast.error(response.message || "启用失败");
    }
  } catch (error: any) {
    console.error("启用失败:", error);
    const message =
      error.response?.data?.detail || error.message || "启用失败，请稍后重试";
    toast.error(message);
  }
};

// 禁用策略
const handleDisable = async (item: ChunkingStrategy) => {
  try {
    const response = await disableChunkStrategy(item.strategy_code);
    if (response.success) {
      toast.success("分块策略已禁用");
      loadChunkStrategies();
    } else {
      toast.error(response.message || "禁用失败");
    }
  } catch (error: any) {
    console.error("禁用失败:", error);
    const message =
      error.response?.data?.detail || error.message || "禁用失败，请稍后重试";
    toast.error(message);
  }
};

// 格式化日期时间 (yyyy-MM-dd HH:mm:ss)
const formatDateTime = (dateString: string) => {
  const date = new Date(dateString);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  const hours = String(date.getHours()).padStart(2, "0");
  const minutes = String(date.getMinutes()).padStart(2, "0");
  const seconds = String(date.getSeconds()).padStart(2, "0");
  return `${year}-${month}-${day} ${hours}:${minutes}:${seconds}`;
};

// 获取策略代码的颜色类
const getStrategyCodeColorClass = (strategyCode: string): string => {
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
  // 根据策略代码的哈希值选择颜色
  let hash = 0;
  for (let i = 0; i < strategyCode.length; i++) {
    hash = strategyCode.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % colors.length;
  return colors[index];
};

// 格式化使用场景显示（带省略）
const formatUseCases = (useCases: string[]): string => {
  if (!useCases || useCases.length === 0) {
    return "-";
  }
  const text = useCases.join("；");
  if (text.length <= 30) {
    return text;
  }
  return text.substring(0, 30) + "...";
};

// 显示使用场景详情
const openUseCasesDetailDialog = (useCases: string[]) => {
  useCasesToShow.value = useCases || [];
  showUseCasesDetailDialog.value = true;
};

// 关闭使用场景详情对话框
const closeUseCasesDetailDialog = () => {
  showUseCasesDetailDialog.value = false;
  useCasesToShow.value = [];
};

// 监听新使用场景输入框显示，自动聚焦
watch(showNewUseCaseInput, (newVal) => {
  if (newVal) {
    nextTick(() => {
      newUseCaseInput.value?.focus();
    });
  }
});

// 初始化
onMounted(() => {
  loadChunkStrategies();
});
</script>
