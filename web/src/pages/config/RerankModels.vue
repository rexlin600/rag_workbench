<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">Rerank 模型管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理 Rerank 模型配置</p>
        </div>
        <button
          @click="openCreateDialog"
          class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9 gap-2"
        >
          <Plus class="h-4 w-4" />
          新增模型
        </button>
      </div>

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
      <div class="rounded-md border border-gray-200 overflow-hidden">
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
                  类型
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  批处理大小
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  默认 Top-N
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
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="rerankModels.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in rerankModels"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getProviderColorClass(item.provider)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.provider_display_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getModelNameColorClass(item.model_name)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium font-mono"
                  >
                    {{ item.model_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_local ? 'bg-blue-100 text-blue-800' : 'bg-purple-100 text-purple-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.is_local ? '本地' : '云端' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ item.batch_size ?? '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ item.default_top_n ?? '-' }}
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
        class="bg-white rounded-2xl shadow-xl w-full max-w-5xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
        @click.stop
      >
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-5 py-3 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
          <h3 class="text-lg font-semibold text-gray-900">
            {{ isEditMode ? '编辑 Rerank 模型' : '新增 Rerank 模型' }}
          </h3>
          <button
            @click="closeDialog"
            type="button"
            class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg"
          >
            <X class="w-4 h-4" />
          </button>
        </div>

        <!-- 表单内容区域 -->
        <div class="flex-1 overflow-y-auto px-5 py-4 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSubmit" class="space-y-3">
            <!-- 第一行：供应商、模型名称 -->
            <div class="grid grid-cols-2 gap-3">
              <!-- 供应商 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  供应商<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.provider"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed"
                  placeholder="例如: jina"
                />
                <p v-if="isEditMode" class="text-xs text-gray-500 mt-1 px-1.5 py-0.5 bg-blue-50 border border-blue-100 rounded inline-block">
                  供应商创建后不可修改
                </p>
              </div>

              <!-- 模型名称 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  模型名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.model_name"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed font-mono text-xs"
                  placeholder="例如: jina-reranker-v1-base-en"
                />
                <p v-if="isEditMode" class="text-xs text-gray-500 mt-1 px-1.5 py-0.5 bg-blue-50 border border-blue-100 rounded inline-block">
                  模型名称创建后不可修改
                </p>
              </div>
            </div>

            <!-- 第二行：供应商显示名称、模型显示名称 -->
            <div class="grid grid-cols-2 gap-3">
              <!-- 供应商显示名称 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  供应商显示名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.provider_display_name"
                  type="text"
                  required
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: Jina AI"
                />
              </div>

              <!-- 模型显示名称 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  模型显示名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.model_display_name"
                  type="text"
                  required
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: Jina Reranker v1 base en"
                />
              </div>
            </div>

            <!-- 第三行：是否本地模型、认证方式 -->
            <div class="grid grid-cols-2 gap-3">
              <!-- 是否本地模型 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  模型类型
                </label>
                <div class="flex items-center gap-3">
                  <label class="flex items-center gap-1.5 cursor-pointer">
                    <input
                      v-model="formData.is_local"
                      type="radio"
                      :value="true"
                      class="w-3.5 h-3.5 text-blue-600 focus:ring-blue-500"
                    />
                    <span class="text-xs text-gray-700">本地模型</span>
                  </label>
                  <label class="flex items-center gap-1.5 cursor-pointer">
                    <input
                      v-model="formData.is_local"
                      type="radio"
                      :value="false"
                      class="w-3.5 h-3.5 text-blue-600 focus:ring-blue-500"
                    />
                    <span class="text-xs text-gray-700">云端模型</span>
                  </label>
                </div>
              </div>

              <!-- 认证方式 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  认证方式
                </label>
                <select
                  v-model="formData.auth_type"
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                >
                  <option value="bearer">Bearer Token</option>
                  <option value="api_key">API Key</option>
                  <option value="none">无认证</option>
                </select>
              </div>
            </div>

            <!-- 第四行：API地址、描述（合并节省空间） -->
            <div class="grid grid-cols-2 gap-3">
              <!-- API地址 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  API 地址
                </label>
                <input
                  v-model="formData.base_url"
                  type="text"
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: https://api.jina.ai/v1"
                />
              </div>

              <!-- 描述 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  描述
                </label>
                <textarea
                  v-model="formData.description"
                  rows="1"
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="请输入模型描述"
                ></textarea>
              </div>
            </div>

            <!-- 第五行：最大查询长度、单文档最大长度、批处理大小、默认 Top-N -->
            <div class="grid grid-cols-4 gap-3">
              <!-- 最大查询长度 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  最大查询长度
                </label>
                <input
                  v-model.number="formData.max_query_length"
                  type="number"
                  min="0"
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="512"
                />
              </div>

              <!-- 单文档最大长度 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  单文档最大长度
                </label>
                <input
                  v-model.number="formData.max_doc_length"
                  type="number"
                  min="0"
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="2048"
                />
              </div>

              <!-- 批处理大小 -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  批处理大小
                </label>
                <input
                  v-model.number="formData.batch_size"
                  type="number"
                  min="1"
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="10"
                />
              </div>

              <!-- 默认 Top-N -->
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1">
                  默认 Top-N
                </label>
                <input
                  v-model.number="formData.default_top_n"
                  type="number"
                  min="1"
                  class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="10"
                />
              </div>
            </div>

            <!-- 第六行：分数范围 -->
            <div>
              <label class="block text-xs font-semibold text-gray-700 mb-1">
                分数范围
              </label>
              <div class="grid grid-cols-2 gap-3">
                <div>
                  <input
                    v-model.number="formData.score_range.min"
                    type="number"
                    step="0.01"
                    class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder="0.0"
                  />
                </div>
                <div>
                  <input
                    v-model.number="formData.score_range.max"
                    type="number"
                    step="0.01"
                    class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder="1.0"
                  />
                </div>
              </div>
            </div>

            <!-- 模型参数元数据（默认折叠） -->
            <div>
              <div class="flex items-center justify-between mb-1.5">
                <label class="block text-xs font-semibold text-gray-700">
                  模型参数元数据<span class="text-red-500 ml-1">*</span>
                </label>
                <button
                  @click="parametersExpanded = !parametersExpanded"
                  type="button"
                  class="flex items-center gap-1 px-2 py-1 text-xs font-medium text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded transition-all"
                >
                  <span>{{ parametersExpanded ? '折叠' : '展开' }}</span>
                  <ChevronDown
                    :class="[
                      'h-3.5 w-3.5 transition-transform duration-200',
                      parametersExpanded ? '' : '-rotate-90'
                    ]"
                  />
                </button>
              </div>
              <!-- 折叠状态预览 -->
              <div
                v-if="!parametersExpanded"
                @click="parametersExpanded = true"
                class="rounded-lg border-2 border-dashed border-gray-300 bg-gradient-to-br from-gray-50 to-gray-100/50 hover:border-blue-400 hover:from-blue-50 hover:to-blue-100/50 cursor-pointer transition-all shadow-sm hover:shadow-md"
              >
                <div class="px-3 py-2">
                  <div class="flex items-center justify-between">
                    <div class="flex items-center gap-1.5">
                      <div class="w-1.5 h-1.5 rounded-full bg-blue-500"></div>
                      <span class="text-xs font-medium text-gray-600">
                        {{ getParametersPreview() }}
                      </span>
                    </div>
                    <span class="text-xs text-gray-400">
                      点击展开
                    </span>
                  </div>
                </div>
              </div>
              <!-- 展开状态 -->
              <div
                v-show="parametersExpanded"
                class="rounded-lg border border-gray-200 bg-white shadow-sm overflow-hidden"
              >
                <JsonEditor
                  v-model="parametersJson"
                  label=""
                  hint="JSON 格式的参数配置列表，必须是数组格式"
                  :height="'280px'"
                  @error="handleJsonError"
                />
              </div>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-2 pt-3 border-t border-gray-200">
              <button
                @click="closeDialog"
                type="button"
                class="inline-flex items-center justify-center rounded-lg border-2 border-gray-300 bg-white px-4 py-1.5 text-xs font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 h-8"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="submitting || jsonError !== null"
                class="inline-flex items-center justify-center rounded-lg bg-gradient-to-r from-blue-600 to-blue-700 px-4 py-1.5 text-xs font-semibold text-white shadow-md shadow-blue-500/30 transition-all duration-200 hover:from-blue-700 hover:to-blue-800 hover:shadow-lg hover:shadow-blue-500/40 hover:-translate-y-0.5 active:translate-y-0 active:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 disabled:hover:shadow-md h-8"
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
  createRerankModel,
  disableRerankModel,
  enableRerankModel,
  getRerankModels,
  type RerankModel,
  type RerankModelCreate,
  type RerankModelUpdate,
  type PaginationResponse,
} from '@/services/rerankModelApi'
import JsonEditor from '@/components/ui/JsonEditor.vue'
import { useToast } from '@/composables/useToast'
import { getModelNameColorClass, getProviderColorClass } from '@/utils/colorUtils'
import { ChevronDown, Plus, X } from 'lucide-vue-next'
import { onMounted, reactive, ref } from 'vue'

// Toast 通知
const toast = useToast()

// 数据
const rerankModels = ref<RerankModel[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)

// 筛选条件
const selectedProvider = ref<string>('')
const availableProviders = ref<Array<{ provider: string; displayName: string }>>([])

// 对话框
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
// 参数配置折叠/展开状态（默认折叠）
const parametersExpanded = ref(false)

// 表单数据
const formData = reactive<RerankModelCreate & { id?: number }>({
  provider: '',
  provider_display_name: '',
  model_name: '',
  model_display_name: '',
  description: null,
  is_local: false,
  base_url: null,
  auth_type: 'bearer',
  max_query_length: null,
  max_doc_length: null,
  batch_size: 10,
  default_top_n: 10,
  score_range: { min: 0.0, max: 1.0 },
  parameters: {},
  is_enabled: true,
})

// 参数 JSON 字符串（用于编辑）
const parametersJson = ref('')
const jsonError = ref<string | null>(null)

// 当前编辑的模型（用于保存原始 provider 和 model_name）
const currentProvider = ref('')
const currentModelName = ref('')

// 将 parametersJson 转换为 parameters
const parseParameters = (): any => {
  if (!parametersJson.value.trim()) {
    return []
  }
  try {
    const parsed = JSON.parse(parametersJson.value)
    return Array.isArray(parsed) ? parsed : []
  } catch (_e) {
    return null
  }
}

// 将 parameters 转换为 JSON 字符串
const formatParameters = (params: any): string => {
  if (!params || (Array.isArray(params) && params.length === 0)) {
    return '[]'
  }
  try {
    return JSON.stringify(params, null, 2)
  } catch (_e) {
    return '[]'
  }
}

// 加载数据
const loadRerankModels = async () => {
  loading.value = true
  try {
    const response = await getRerankModels(
      currentPage.value,
      pageSize.value,
      selectedProvider.value || undefined
    )
    if (response.success) {
      rerankModels.value = response.data.items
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
  } catch (error) {
    toast.error('加载 Rerank 模型失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 加载所有供应商（不分页，用于筛选下拉框）
const loadAllProviders = async () => {
  try {
    // 获取第一页大量数据以获取所有供应商
    const response = await getRerankModels(1, 1000)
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
  } catch (error) {
  }
}

// 处理供应商筛选变更
const handleProviderChange = () => {
  currentPage.value = 1 // 重置到第一页
  loadRerankModels()
}

// 清除筛选
const clearFilter = () => {
  selectedProvider.value = ''
  currentPage.value = 1
  loadRerankModels()
}

// 切换页码
const changePage = (page: number) => {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadRerankModels()
  }
}

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false
  formData.provider = ''
  formData.provider_display_name = ''
  formData.model_name = ''
  formData.model_display_name = ''
  formData.description = null
  formData.is_local = false
  formData.base_url = null
  formData.auth_type = 'bearer'
  formData.max_query_length = null
  formData.max_doc_length = null
  formData.batch_size = 10
  formData.default_top_n = 10
  formData.score_range = { min: 0.0, max: 1.0 }
  formData.parameters = []
  formData.is_enabled = true
  parametersJson.value = '[]'
  jsonError.value = null
  parametersExpanded.value = false
  currentProvider.value = ''
  currentModelName.value = ''
  showDialog.value = true
}

// 打开编辑对话框
const openEditDialog = (item: RerankModel) => {
  isEditMode.value = true
  formData.id = item.id
  formData.provider = item.provider
  formData.provider_display_name = item.provider_display_name
  formData.model_name = item.model_name
  formData.model_display_name = item.model_display_name
  formData.description = item.description || null
  formData.is_local = item.is_local
  formData.base_url = item.base_url || null
  formData.auth_type = item.auth_type
  formData.max_query_length = item.max_query_length || null
  formData.max_doc_length = item.max_doc_length || null
  formData.batch_size = item.batch_size || null
  formData.default_top_n = item.default_top_n || null
  formData.score_range = item.score_range || { min: 0.0, max: 1.0 }
  formData.parameters = item.parameters || []
  // 注意：编辑时不允许修改 is_enabled，所以不设置它
  currentProvider.value = item.provider
  currentModelName.value = item.model_name
  parametersJson.value = formatParameters(item.parameters)
  jsonError.value = null
  parametersExpanded.value = false
  showDialog.value = true
}

// 关闭对话框
const closeDialog = () => {
  showDialog.value = false
  submitting.value = false
  parametersExpanded.value = false
  jsonError.value = null
}

// 获取参数配置预览文本
const getParametersPreview = (): string => {
  try {
    const parsed = JSON.parse(parametersJson.value)
    if (Array.isArray(parsed) && parsed.length > 0) {
      const count = parsed.length
      return `已配置 ${count} 个参数项`
    }
    return '空配置（点击展开编辑）'
  } catch {
    return '无效的JSON格式（点击展开编辑）'
  }
}

// JSON错误处理
const handleJsonError = (error: string | null) => {
  jsonError.value = error
}

// 提交表单
const handleSubmit = async () => {
  submitting.value = true
  try {
    // 解析参数配置
    const parameters = parseParameters()
    if (parameters === null) {
      toast.warning('参数配置格式不正确，请输入有效的 JSON 格式')
      submitting.value = false
      return
    }
    if (jsonError.value) {
      toast.warning('请先修复 JSON 格式错误')
      submitting.value = false
      return
    }

    if (isEditMode.value) {
      // 更新（注意：不允许修改 is_enabled）
      const updateData: RerankModelUpdate = {
        provider_display_name: formData.provider_display_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        description: formData.description?.trim() || null,
        is_local: formData.is_local,
        base_url: formData.base_url?.trim() || null,
        auth_type: formData.auth_type,
        max_query_length: formData.max_query_length || null,
        max_doc_length: formData.max_doc_length || null,
        batch_size: formData.batch_size || null,
        default_top_n: formData.default_top_n || null,
        score_range: formData.score_range,
        parameters: parameters,
      }
      const response = await updateRerankModel(
        currentProvider.value,
        currentModelName.value,
        updateData
      )
      if (response.success) {
        toast.success('Rerank 模型更新成功')
        closeDialog()
        loadRerankModels()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      // 创建
      const createData: RerankModelCreate = {
        provider: formData.provider.trim(),
        provider_display_name: formData.provider_display_name.trim(),
        model_name: formData.model_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        description: formData.description?.trim() || null,
        is_local: formData.is_local ?? false,
        base_url: formData.base_url?.trim() || null,
        auth_type: formData.auth_type || 'bearer',
        max_query_length: formData.max_query_length || null,
        max_doc_length: formData.max_doc_length || null,
        batch_size: formData.batch_size ?? 10,
        default_top_n: formData.default_top_n ?? 10,
        score_range: formData.score_range,
        parameters: parameters,
        is_enabled: formData.is_enabled ?? true,
      }
      const response = await createRerankModel(createData)
      if (response.success) {
        toast.success('Rerank 模型创建成功')
        closeDialog()
        loadRerankModels()
      } else {
        toast.error(response.message || '创建失败')
      }
    }
  } catch (error: unknown) {
    const message =
      error.response?.data?.detail || error.message || '操作失败，请稍后重试'
    toast.error(message)
  } finally {
    submitting.value = false
  }
}

// 启用模型
const handleEnable = async (item: RerankModel) => {
  try {
    const response = await enableRerankModel(item.provider, item.model_name)
    if (response.success) {
      toast.success('Rerank 模型已启用')
      loadRerankModels()
    } else {
      toast.error(response.message || '启用失败')
    }
  } catch (error: unknown) {
    const message =
      error.response?.data?.detail || error.message || '启用失败，请稍后重试'
    toast.error(message)
  }
}

// 禁用模型
const handleDisable = async (item: RerankModel) => {
  try {
    const response = await disableRerankModel(item.provider, item.model_name)
    if (response.success) {
      toast.success('Rerank 模型已禁用')
      loadRerankModels()
    } else {
      toast.error(response.message || '禁用失败')
    }
  } catch (error: unknown) {
    const message =
      error.response?.data?.detail || error.message || '禁用失败，请稍后重试'
    toast.error(message)
  }
}

// 初始化
onMounted(() => {
  loadAllProviders() // 先加载供应商列表
  loadRerankModels()
})
</script>
