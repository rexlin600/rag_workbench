<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">向量数据库管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理向量数据库配置</p>
        </div>
        <button
          @click="openCreateDialog"
          class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9 gap-2"
        >
          <Plus class="h-4 w-4" />
          新增数据库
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
                  数据库名称
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  显示名称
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
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="vectorDatabases.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in vectorDatabases"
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
                    :class="getNameColorClass(item.vector_db_name)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.vector_db_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ item.vector_db_display_name }}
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
                    :class="item.enable ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.enable ? '启用' : '禁用' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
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
                      v-if="item.enable"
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
            {{ isEditMode ? '编辑向量数据库' : '新增向量数据库' }}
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
          <form @submit.prevent="handleSubmit" class="space-y-6">
            <!-- 第一行：供应商、数据库名称 -->
            <div class="grid grid-cols-2 gap-4">
              <!-- 供应商 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  供应商<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.provider"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed"
                  placeholder="例如: Chroma"
                />
                <p v-if="isEditMode" class="text-xs text-gray-500 mt-2 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg inline-block">
                  供应商创建后不可修改
                </p>
              </div>

              <!-- 数据库名称 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  数据库名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.vector_db_name"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed font-mono"
                  placeholder="例如: Chroma"
                />
                <p v-if="isEditMode" class="text-xs text-gray-500 mt-2 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg inline-block">
                  数据库名称创建后不可修改
                </p>
              </div>
            </div>

            <!-- 第二行：供应商显示名称、数据库显示名称 -->
            <div class="grid grid-cols-2 gap-4">
              <!-- 供应商显示名称 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  供应商显示名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.provider_display_name"
                  type="text"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: Chroma Open Source"
                />
              </div>

              <!-- 数据库显示名称 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  数据库显示名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.vector_db_display_name"
                  type="text"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: Chroma"
                />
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
                placeholder="请输入向量数据库描述"
              ></textarea>
            </div>

            <!-- 第三行：类型、启用状态 -->
            <div class="grid grid-cols-2 gap-4">
              <!-- 类型 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  类型
                </label>
                <div class="flex items-center gap-4">
                  <label class="flex items-center gap-2 cursor-pointer">
                    <input
                      v-model="formData.is_local"
                      type="radio"
                      :value="true"
                      class="w-4 h-4 text-blue-600 focus:ring-blue-500"
                    />
                    <span class="text-sm text-gray-700">本地</span>
                  </label>
                  <label class="flex items-center gap-2 cursor-pointer">
                    <input
                      v-model="formData.is_local"
                      type="radio"
                      :value="false"
                      class="w-4 h-4 text-blue-600 focus:ring-blue-500"
                    />
                    <span class="text-sm text-gray-700">云端</span>
                  </label>
                </div>
              </div>

              <!-- 启用状态（仅创建时显示） -->
              <div v-if="!isEditMode">
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  启用状态
                </label>
                <div class="flex items-center gap-2">
                  <input
                    v-model="formData.enable"
                    type="checkbox"
                    class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                  />
                  <span class="text-sm text-gray-700">{{ formData.enable ? '启用' : '禁用' }}</span>
                </div>
              </div>
              <div v-else class="flex items-center">
                <p class="text-xs text-gray-500 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg">
                  启用状态请通过列表中的启用/禁用按钮操作
                </p>
              </div>
            </div>

            <!-- 参数配置（默认折叠） -->
            <div>
              <div class="flex items-center justify-between mb-2">
                <label class="block text-sm font-semibold text-gray-700">
                  参数配置<span class="text-red-500 ml-1">*</span>
                </label>
                <button
                  @click="parametersExpanded = !parametersExpanded"
                  type="button"
                  class="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-all"
                >
                  <span>{{ parametersExpanded ? '折叠' : '展开' }}</span>
                  <ChevronDown
                    :class="[
                      'h-4 w-4 transition-transform duration-200',
                      parametersExpanded ? '' : '-rotate-90'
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
  createVectorDatabase,
  disableVectorDatabase,
  enableVectorDatabase,
  getVectorDatabases,
  updateVectorDatabase,
  type VectorDatabase,
  type VectorDatabaseCreate,
  type VectorDatabaseUpdate,
  type PaginationResponse,
} from '@/api/vectorDatabaseApi'
import JsonEditor from '@/components/ui/JsonEditor.vue'
import { useToast } from '@/composables/useToast'
import { formatDateTime } from '@/utils/formatters'
import { ChevronDown, Plus, X } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref } from 'vue'

// Toast 通知
const toast = useToast()

// 数据
const vectorDatabases = ref<VectorDatabase[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)

// 对话框
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
// 参数配置折叠/展开状态（默认折叠）
const parametersExpanded = ref(false)

// 当前编辑的数据库（用于保存原始 provider 和 vector_db_name）
const currentProvider = ref('')
const currentVectorDbName = ref('')

const formData = reactive<VectorDatabaseCreate & { id?: number }>({
  provider: '',
  provider_display_name: '',
  vector_db_name: '',
  vector_db_display_name: '',
  description: null,
  is_local: true,
  parameters: [],
  enable: true,
})

// 参数配置 JSON 字符串（用于编辑）
const parametersJson = ref('')
const jsonError = ref<string | null>(null)

// 将 parametersJson 转换为 parameters
const parseParameters = (): Array<Record<string, any>> | null => {
  if (!parametersJson.value.trim()) {
    return []
  }
  try {
    const parsed = JSON.parse(parametersJson.value)
    return Array.isArray(parsed) ? parsed : []
  } catch (e) {
    return null
  }
}

// 将 parameters 转换为 JSON 字符串
const formatParameters = (params: Array<Record<string, any>> | null): string => {
  if (!params || !Array.isArray(params) || params.length === 0) {
    return '[]'
  }
  try {
    return JSON.stringify(params, null, 2)
  } catch (e) {
    return '[]'
  }
}

// 加载数据
const loadVectorDatabases = async () => {
  loading.value = true
  try {
    const response = await getVectorDatabases(currentPage.value, pageSize.value)
    if (response.success) {
      vectorDatabases.value = response.data.items
      pagination.value = response.data.pagination
    }
  } catch (error) {
    console.error('加载向量数据库失败:', error)
    toast.error('加载向量数据库失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 切换页码
const changePage = (page: number) => {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadVectorDatabases()
  }
}

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false
  formData.provider = ''
  formData.provider_display_name = ''
  formData.vector_db_name = ''
  formData.vector_db_display_name = ''
  formData.description = null
  formData.is_local = true
  formData.parameters = []
  formData.enable = true
  parametersJson.value = '[]'
  jsonError.value = null
  parametersExpanded.value = false
  currentProvider.value = ''
  currentVectorDbName.value = ''
  showDialog.value = true
}

// 打开编辑对话框
const openEditDialog = (item: VectorDatabase) => {
  isEditMode.value = true
  formData.id = item.id
  formData.provider = item.provider
  formData.provider_display_name = item.provider_display_name
  formData.vector_db_name = item.vector_db_name
  formData.vector_db_display_name = item.vector_db_display_name
  formData.description = item.description || null
  formData.is_local = item.is_local
  formData.parameters = item.parameters || []
  // 注意：编辑时不允许修改 enable，所以不设置它
  currentProvider.value = item.provider
  currentVectorDbName.value = item.vector_db_name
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
      // 更新（注意：不允许修改 enable）
      const updateData: VectorDatabaseUpdate = {
        provider_display_name: formData.provider_display_name.trim(),
        vector_db_display_name: formData.vector_db_display_name.trim(),
        description: formData.description?.trim() || null,
        is_local: formData.is_local,
        parameters: parameters,
        // 注意：编辑时不允许修改 enable，所以不设置它
      }
      const response = await updateVectorDatabase(
        currentProvider.value,
        currentVectorDbName.value,
        updateData
      )
      if (response.success) {
        toast.success('向量数据库更新成功')
        closeDialog()
        loadVectorDatabases()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      // 创建
      const createData: VectorDatabaseCreate = {
        provider: formData.provider.trim(),
        provider_display_name: formData.provider_display_name.trim(),
        vector_db_name: formData.vector_db_name.trim(),
        vector_db_display_name: formData.vector_db_display_name.trim(),
        description: formData.description?.trim() || null,
        is_local: formData.is_local ?? true,
        parameters: parameters,
        enable: formData.enable ?? true,
      }
      const response = await createVectorDatabase(createData)
      if (response.success) {
        toast.success('向量数据库创建成功')
        closeDialog()
        loadVectorDatabases()
      } else {
        toast.error(response.message || '创建失败')
      }
    }
  } catch (error: any) {
    console.error('提交失败:', error)
    const message =
      error.response?.data?.detail || error.message || '操作失败，请稍后重试'
    toast.error(message)
  } finally {
    submitting.value = false
  }
}

// 启用数据库
const handleEnable = async (item: VectorDatabase) => {
  try {
    const response = await enableVectorDatabase(item.provider, item.vector_db_name)
    if (response.success) {
      toast.success('向量数据库已启用')
      loadVectorDatabases()
    } else {
      toast.error(response.message || '启用失败')
    }
  } catch (error: any) {
    console.error('启用失败:', error)
    const message =
      error.response?.data?.detail || error.message || '启用失败，请稍后重试'
    toast.error(message)
  }
}

// 禁用数据库
const handleDisable = async (item: VectorDatabase) => {
  try {
    const response = await disableVectorDatabase(item.provider, item.vector_db_name)
    if (response.success) {
      toast.success('向量数据库已禁用')
      loadVectorDatabases()
    } else {
      toast.error(response.message || '禁用失败')
    }
  } catch (error: any) {
    console.error('禁用失败:', error)
    const message =
      error.response?.data?.detail || error.message || '禁用失败，请稍后重试'
    toast.error(message)
  }
}

// 获取供应商颜色类
const getProviderColorClass = (provider: string): string => {
  const colors = [
    'bg-blue-100 text-blue-800',
    'bg-green-100 text-green-800',
    'bg-purple-100 text-purple-800',
    'bg-pink-100 text-pink-800',
    'bg-indigo-100 text-indigo-800',
    'bg-yellow-100 text-yellow-800',
    'bg-red-100 text-red-800',
    'bg-teal-100 text-teal-800',
    'bg-orange-100 text-orange-800',
    'bg-cyan-100 text-cyan-800',
  ]
  // 根据供应商的哈希值选择颜色
  let hash = 0
  for (let i = 0; i < provider.length; i++) {
    hash = provider.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

// 获取数据库名称的颜色类
const getNameColorClass = (name: string): string => {
  const colors = [
    'bg-blue-100 text-blue-800',
    'bg-green-100 text-green-800',
    'bg-purple-100 text-purple-800',
    'bg-pink-100 text-pink-800',
    'bg-indigo-100 text-indigo-800',
    'bg-yellow-100 text-yellow-800',
    'bg-red-100 text-red-800',
    'bg-teal-100 text-teal-800',
    'bg-orange-100 text-orange-800',
    'bg-cyan-100 text-cyan-800',
  ]
  // 根据名称的哈希值选择颜色
  let hash = 0
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

// 初始化
onMounted(() => {
  loadVectorDatabases()
})
</script>
