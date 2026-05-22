<template>
  <div class="flex flex-col h-full">
    <PageHead title="嵌入模型管理" subtitle="本地与第三方嵌入服务">
      <template #meta>
        <button
          @click="openCreateDialog"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors"
        >
          <Plus class="h-4 w-4" />
          新增模型
        </button>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <!-- 筛选条件 -->
      <div class="mb-4 flex items-center gap-3">
        <label class="text-sm font-medium text-gray-700">供应商筛选：</label>
        <select
          v-model="selectedProvider"
          @change="handleProviderChange"
          class="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 w-60"
        >
          <option value="">全部供应商</option>
          <option v-for="item in availableProviders" :key="item.provider" :value="item.provider">
            {{ item.displayName }}
          </option>
        </select>
        <button
          v-if="selectedProvider"
          @click="clearFilter"
          class="inline-flex items-center gap-1 px-3 py-2 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
        >
          <X class="h-4 w-4" />
          清除筛选
        </button>
      </div>

      <!-- 表格 -->
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  供应商
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  模型名称
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  描述信息
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  维度
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  最大输入长度
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  类型
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  状态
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
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="embeddingModels.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in embeddingModels"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <div>
                    <div
                      :class="getProviderColorClass(item.provider)"
                      class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                    >
                      {{ item.provider_display_name }}
                    </div>
                    <div class="text-xs text-gray-500 mt-0.5 font-mono">{{ item.model_name }}</div>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="font-medium text-gray-900">{{ item.model_display_name }}</span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600 max-w-[300px]">
                  <div class="truncate" :title="item.description || ''">
                    {{ item.description || '-' }}
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex flex-wrap gap-1 items-center max-w-[200px]">
                    <template v-if="!expandedModels[item.id]">
                      <span
                        v-for="dim in (item.dimensions || []).slice(0, 2)"
                        :key="dim"
                        class="inline-flex items-center px-2 py-0.5 rounded bg-gray-100 text-gray-700 text-xs font-medium border border-gray-200"
                      >
                        {{ dim }}
                      </span>
                      <button
                        v-if="(item.dimensions || []).length > 2"
                        @click="expandedModels[item.id] = true"
                        class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-600 hover:bg-blue-100 transition-colors border border-blue-100"
                        :title="(item.dimensions || []).slice(2).join(', ')"
                      >
                        +{{ (item.dimensions || []).length - 2 }}
                      </button>
                    </template>
                    <template v-else>
                      <span
                        v-for="dim in (item.dimensions || [])"
                        :key="dim"
                        class="inline-flex items-center px-2 py-0.5 rounded bg-gray-100 text-gray-700 text-xs font-medium border border-gray-200"
                      >
                        {{ dim }}
                      </span>
                      <button
                        @click="expandedModels[item.id] = false"
                        class="text-blue-600 hover:text-blue-800 text-[10px] font-medium ml-1 hover:underline"
                      >
                        收起
                      </button>
                    </template>
                    <span v-if="!(item.dimensions || []).length" class="text-gray-400 italic text-xs">暂无</span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ item.max_input_length ? formatNumber(item.max_input_length) : '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_local ? 'bg-blue-100 text-blue-800' : 'bg-purple-100 text-purple-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.is_local ? '本地' : '云端' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_enabled ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.is_enabled ? '启用' : '禁用' }}
                  </span>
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
                      v-if="item.is_enabled"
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
          {{ Math.min(pagination.page * pagination.page_size, pagination.total) }}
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
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
          <h3 class="text-xl font-semibold text-gray-900">
            {{ isEditMode ? '编辑嵌入模型' : '新增嵌入模型' }}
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
        <div class="flex-1 overflow-y-auto px-6 py-6 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSubmit" class="space-y-4">

            <!-- 区块 A：基础信息 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="space-y-4">
                <!-- 第一行：供应商、模型名称 -->
                <div class="grid grid-cols-2 gap-4">
                  <!-- 供应商 -->
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      供应商<span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.provider"
                      type="text"
                      :disabled="isEditMode"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed"
                      placeholder="例如: OpenAI"
                    />
                    <p v-if="isEditMode" class="text-xs text-gray-500 mt-2 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg inline-block">
                      供应商创建后不可修改
                    </p>
                  </div>

                  <!-- 模型名称 -->
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      模型名称<span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.model_name"
                      type="text"
                      :disabled="isEditMode"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed font-mono"
                      placeholder="例如: text-embedding-3-large"
                    />
                    <p v-if="isEditMode" class="text-xs text-gray-500 mt-2 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg inline-block">
                      模型名称创建后不可修改
                    </p>
                  </div>
                </div>

                <!-- 第二行：供应商显示名称、模型显示名称 -->
                <div class="grid grid-cols-2 gap-4">
                  <!-- 供应商显示名称 -->
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      供应商显示名称<span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.provider_display_name"
                      type="text"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="例如: OpenAI"
                    />
                  </div>

                  <!-- 模型显示名称 -->
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      模型显示名称<span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.model_display_name"
                      type="text"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="例如: text-embedding-3-large"
                    />
                  </div>
                </div>

                <!-- 第三行：模型类型、最大输入长度 -->
                <div class="grid grid-cols-2 gap-4">
                  <!-- 模型类型 -->
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      模型类型
                    </label>
                    <div class="flex items-center gap-4 py-1">
                      <label class="flex items-center gap-2 cursor-pointer">
                        <input
                          v-model="formData.is_local"
                          type="radio"
                          :value="true"
                          class="w-4 h-4 text-blue-600 focus:ring-blue-500"
                        />
                        <span class="text-sm text-gray-700">本地模型</span>
                      </label>
                      <label class="flex items-center gap-2 cursor-pointer">
                        <input
                          v-model="formData.is_local"
                          type="radio"
                          :value="false"
                          class="w-4 h-4 text-blue-600 focus:ring-blue-500"
                        />
                        <span class="text-sm text-gray-700">云端模型</span>
                      </label>
                    </div>
                  </div>

                  <!-- 最大输入长度 -->
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      最大输入长度 (Tokens)
                    </label>
                    <input
                      v-model.number="formData.max_input_length"
                      type="number"
                      min="0"
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="例如: 8191"
                    />
                  </div>
                </div>

                <!-- 第四行：描述（全宽） -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">描述</label>
                  <textarea
                    v-model="formData.description"
                    rows="2"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder="请输入模型描述"
                  ></textarea>
                </div>
              </div>
            </div>

            <!-- 区块 B：维度配置 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">维度配置</h4>
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-2">
                  支持的维度列表<span class="text-red-500 ml-1">*</span>
                </label>
                <div class="flex flex-wrap items-center gap-2.5 mb-3">
                  <!-- 已添加的维度标签块 -->
                  <div
                    v-for="dimension in formData.dimensions"
                    :key="dimension"
                    class="relative inline-flex items-center px-4 py-2 pr-1 rounded-lg text-sm font-medium bg-blue-100 text-blue-700 border border-blue-200 transition-colors"
                  >
                    <span class="mr-1">{{ dimension }}</span>
                    <button
                      @click.stop="removeDimension(dimension)"
                      type="button"
                      class="absolute -top-2 -right-2 w-5 h-5 flex items-center justify-center bg-white border border-gray-300 rounded-full text-gray-400 hover:text-red-600 hover:border-red-300 transition-colors text-xs shadow-sm"
                    >
                      <X class="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <!-- 添加维度按钮 -->
                  <button
                    @click="showNewDimensionInput = true"
                    v-if="!showNewDimensionInput"
                    type="button"
                    class="inline-flex items-center gap-1.5 px-4 py-2 text-sm text-blue-600 hover:text-blue-700 border border-dashed border-blue-300 rounded-lg hover:bg-blue-50 transition-colors font-medium"
                  >
                    <Plus class="w-4 h-4" />
                    添加维度
                  </button>
                  <!-- 新维度输入框 -->
                  <div
                    v-if="showNewDimensionInput"
                    class="inline-flex items-center gap-2"
                  >
                    <input
                      v-model.number="newDimension"
                      @keyup.enter="handleAddDimension"
                      @blur="handleAddDimension"
                      type="number"
                      min="1"
                      class="w-32 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="输入维度"
                      ref="newDimensionInput"
                    />
                  </div>
                </div>
                <p class="text-xs text-gray-500">
                  第一个维度值将作为默认值
                </p>
              </div>
            </div>

            <!-- 启用状态（仅创建时显示） -->
            <div v-if="!isEditMode" class="flex items-center gap-3 px-1">
              <input
                v-model="formData.is_enabled"
                type="checkbox"
                id="is_enabled"
                class="w-4 h-4 text-blue-600 focus:ring-blue-500 border-gray-300 rounded"
              />
              <label for="is_enabled" class="text-sm font-medium text-gray-700 cursor-pointer">
                创建后立即启用
              </label>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-3 pt-2 border-t border-gray-200">
              <button
                @click="closeDialog"
                type="button"
                class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 h-9"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="submitting"
                class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md shadow-blue-500/30 transition-all duration-200 hover:from-blue-700 hover:to-blue-800 hover:shadow-lg hover:shadow-blue-500/40 hover:-translate-y-0.5 active:translate-y-0 active:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 disabled:hover:shadow-md h-9"
              >
                {{ submitting ? '提交中...' : isEditMode ? '更新' : '创建' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  createEmbeddingModel,
  disableEmbeddingModel,
  enableEmbeddingModel,
  getEmbeddingModels,
  updateEmbeddingModel,
  type EmbeddingModel,
  type EmbeddingModelCreate,
  type EmbeddingModelUpdate,
  type PaginationResponse,
} from '@/services/configuration/embeddingModelApi'
import PageHead from '@/components/ui/PageHead.vue'
import { useToast } from '@/composables/useToast'
import { getProviderColorClass } from '@/utils/colorUtils'
import { Plus, X } from 'lucide-vue-next'
import { nextTick, onMounted, reactive, ref, watch } from 'vue'

// Toast 通知
const toast = useToast()

// 数据
const embeddingModels = ref<EmbeddingModel[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)

// 筛选条件
const selectedProvider = ref<string>('')
const availableProviders = ref<Array<{ provider: string; displayName: string }>>([])


// 展开状态记录
const expandedModels = reactive<Record<number, boolean>>({})

// 对话框
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
// 维度输入
const showNewDimensionInput = ref(false)
const newDimension = ref<number | null>(null)
const newDimensionInput = ref<HTMLInputElement | null>(null)

const formData = reactive<EmbeddingModelCreate & { id?: number }>({
  provider: '',
  provider_display_name: '',
  model_name: '',
  model_display_name: '',
  is_local: true,
  description: null,
  dimensions: [],
  max_input_length: null,
  is_enabled: true,
})

// 当前编辑的模型（用于保存原始 provider 和 model_name）
const currentProvider = ref('')
const currentModelName = ref('')

// 加载数据
const loadEmbeddingModels = async () => {
  loading.value = true
  try {
    const response = await getEmbeddingModels(
      currentPage.value,
      pageSize.value,
      selectedProvider.value || undefined
    )
    if (response.success) {
      embeddingModels.value = response.data.items
      pagination.value = response.data.pagination

      // 提取所有唯一的供应商（provider 和 display_name）
      const providersMap = new Map<string, string>()
      response.data.items.forEach((item) => {
        if (item.provider && !providersMap.has(item.provider)) {
          providersMap.set(item.provider, item.provider_display_name)
        }
      })
      // 如果当前没有筛选，更新供应商列表
      if (!selectedProvider.value) {
        availableProviders.value = Array.from(providersMap.entries())
          .map(([provider, displayName]) => ({ provider, displayName }))
          .sort((a, b) => a.displayName.localeCompare(b.displayName))
      }
    }
  } catch (_error) {
    toast.error('加载嵌入模型失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 加载所有供应商（不分页，用于筛选下拉框）
const loadAllProviders = async () => {
  try {
    // 获取第一页大量数据以获取所有供应商
    const response = await getEmbeddingModels(1, 1000)
    if (response.success) {
      const providersMap = new Map<string, string>()
      response.data.items.forEach((item) => {
        if (item.provider && !providersMap.has(item.provider)) {
          providersMap.set(item.provider, item.provider_display_name)
        }
      })
      availableProviders.value = Array.from(providersMap.entries())
        .map(([provider, displayName]) => ({ provider, displayName }))
        .sort((a, b) => a.displayName.localeCompare(b.displayName))
    }
  } catch (_error) {
    // 静默处理错误，供应商筛选失败时显示所有模型
  }
}

// 处理供应商筛选变更
const handleProviderChange = () => {
  currentPage.value = 1 // 重置到第一页
  loadEmbeddingModels()
}

// 清除筛选
const clearFilter = () => {
  selectedProvider.value = ''
  currentPage.value = 1
  loadEmbeddingModels()
}

// 切换页码
const changePage = (page: number) => {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadEmbeddingModels()
  }
}

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false
  formData.provider = ''
  formData.provider_display_name = ''
  formData.model_name = ''
  formData.model_display_name = ''
  formData.is_local = true
  formData.description = null
  formData.dimensions = []
  formData.max_input_length = null
  formData.is_enabled = true
  showNewDimensionInput.value = false
  newDimension.value = null
  currentProvider.value = ''
  currentModelName.value = ''
  showDialog.value = true
}

// 打开编辑对话框
const openEditDialog = (item: EmbeddingModel) => {
  isEditMode.value = true
  formData.id = item.id
  formData.provider = item.provider
  formData.provider_display_name = item.provider_display_name
  formData.model_name = item.model_name
  formData.model_display_name = item.model_display_name
  formData.is_local = item.is_local
  formData.description = item.description || null
  formData.dimensions = [...item.dimensions]
  formData.max_input_length = item.max_input_length || null
  // 注意：编辑时不允许修改 is_enabled，所以不设置它
  currentProvider.value = item.provider
  currentModelName.value = item.model_name
  showNewDimensionInput.value = false
  newDimension.value = null
  showDialog.value = true
}

// 关闭对话框
const closeDialog = () => {
  showDialog.value = false
  submitting.value = false
  showNewDimensionInput.value = false
  newDimension.value = null
}

// 添加维度
const handleAddDimension = () => {
  const dimension = newDimension.value
  if (dimension && dimension > 0) {
    // 检查是否已存在
    if (!formData.dimensions.includes(dimension)) {
      formData.dimensions.push(dimension)
      // 按降序排序
      formData.dimensions.sort((a, b) => b - a)
      newDimension.value = null
      showNewDimensionInput.value = false
    } else {
      toast.warning('该维度已存在')
      newDimension.value = null
    }
  } else {
    showNewDimensionInput.value = false
  }
}

// 删除维度
const removeDimension = (dimension: number) => {
  const index = formData.dimensions.findIndex((d) => d === dimension)
  if (index !== -1) {
    formData.dimensions.splice(index, 1)
  }
}

// 提交表单
const handleSubmit = async () => {
  submitting.value = true
  try {
    if (formData.dimensions.length === 0) {
      toast.warning('请至少添加一个维度')
      submitting.value = false
      return
    }

    if (isEditMode.value) {
      // 更新（注意：不允许修改 is_enabled）
      const updateData: EmbeddingModelUpdate = {
        provider_display_name: formData.provider_display_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        is_local: formData.is_local,
        description: formData.description?.trim() || null,
        dimensions: formData.dimensions,
        max_input_length: formData.max_input_length || null,
      }
      const response = await updateEmbeddingModel(
        currentProvider.value,
        currentModelName.value,
        updateData
      )
      if (response.success) {
        toast.success('嵌入模型更新成功')
        closeDialog()
        loadEmbeddingModels()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      // 创建
      const createData: EmbeddingModelCreate = {
        provider: formData.provider.trim(),
        provider_display_name: formData.provider_display_name.trim(),
        model_name: formData.model_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        is_local: formData.is_local ?? true,
        description: formData.description?.trim() || null,
        dimensions: formData.dimensions,
        max_input_length: formData.max_input_length || null,
        is_enabled: formData.is_enabled ?? true,
      }
      const response = await createEmbeddingModel(createData)
      if (response.success) {
        toast.success('嵌入模型创建成功')
        closeDialog()
        loadEmbeddingModels()
      } else {
        toast.error(response.message || '创建失败')
      }
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    const message =
      err.response?.data?.detail || err.message || '操作失败，请稍后重试'
    toast.error(message)
  } finally {
    submitting.value = false
  }
}

// 启用模型
const handleEnable = async (item: EmbeddingModel) => {
  try {
    const response = await enableEmbeddingModel(item.provider, item.model_name)
    if (response.success) {
      toast.success('嵌入模型已启用')
      loadEmbeddingModels()
    } else {
      toast.error(response.message || '启用失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    const message =
      err.response?.data?.detail || err.message || '启用失败，请稍后重试'
    toast.error(message)
  }
}

// 禁用模型
const handleDisable = async (item: EmbeddingModel) => {
  try {
    const response = await disableEmbeddingModel(item.provider, item.model_name)
    if (response.success) {
      toast.success('嵌入模型已禁用')
      loadEmbeddingModels()
    } else {
      toast.error(response.message || '禁用失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    const message =
      err.response?.data?.detail || err.message || '禁用失败，请稍后重试'
    toast.error(message)
  }
}

// 格式化数字（添加千位分隔符）
const formatNumber = (num: number): string => {
  return num.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}


// 监听新维度输入框显示，自动聚焦
watch(showNewDimensionInput, (newVal) => {
  if (newVal) {
    nextTick(() => {
      newDimensionInput.value?.focus()
    })
  }
})

// 初始化
onMounted(() => {
  loadAllProviders() // 先加载供应商列表
  loadEmbeddingModels()
})
</script>
