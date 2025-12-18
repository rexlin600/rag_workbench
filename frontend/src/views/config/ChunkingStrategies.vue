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
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  策略代码
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  显示名称
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  分类
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  图标
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  状态
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  创建时间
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
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="chunkStrategies.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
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
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ item.display_name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ item.category || '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span v-if="item.icon" class="text-lg">{{ item.icon }}</span>
                  <span v-else class="text-gray-400">-</span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_enable ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.is_enable ? '启用' : '禁用' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  {{ formatDateTime(item.created_at) }}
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
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
      @click.self="closeDialog"
    >
      <div
        class="bg-white rounded-lg shadow-xl w-full max-w-2xl mx-4 max-h-[90vh] overflow-y-auto"
        @click.stop
      >
        <div class="p-4">
          <h3 class="text-lg font-semibold mb-3">
            {{ isEditMode ? '编辑分块策略' : '新增分块策略' }}
          </h3>

          <form @submit.prevent="handleSubmit" class="space-y-3">
            <!-- 策略代码 -->
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1">
                策略代码 <span class="text-red-500">*</span>
              </label>
              <input
                v-model="formData.strategy_code"
                type="text"
                :disabled="isEditMode"
                required
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:bg-gray-100"
                placeholder="例如: fixed_size"
              />
              <p v-if="isEditMode" class="text-xs text-gray-500 mt-1">
                策略代码创建后不可修改
              </p>
            </div>

            <!-- 显示名称 -->
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1">
                显示名称 <span class="text-red-500">*</span>
              </label>
              <input
                v-model="formData.display_name"
                type="text"
                required
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                placeholder="例如: 固定大小分块"
              />
            </div>

            <!-- 分类 -->
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1">
                分类
              </label>
              <input
                v-model="formData.category"
                type="text"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                placeholder="例如: 基础分块"
              />
            </div>

            <!-- 图标 -->
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1">
                图标
              </label>
              <input
                v-model="formData.icon"
                type="text"
                maxlength="10"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                placeholder="例如: 📄"
              />
              <p class="text-xs text-gray-500 mt-1">
                最多10个字符，可以是 emoji 或图标代码
              </p>
            </div>

            <!-- 描述 -->
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1">
                描述
              </label>
              <textarea
                v-model="formData.description"
                rows="3"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                placeholder="请输入策略描述"
              ></textarea>
            </div>

            <!-- 使用场景 -->
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1">
                使用场景
              </label>
              <div class="space-y-2">
                <div
                  v-for="(_, index) in formData.use_cases"
                  :key="index"
                  class="flex gap-2"
                >
                  <input
                    v-model="formData.use_cases[index]"
                    type="text"
                    class="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                    placeholder="例如: 长文档处理"
                  />
                  <button
                    v-if="formData.use_cases.length > 1"
                    @click="removeUseCase(index)"
                    type="button"
                    class="px-3 py-2 text-red-600 hover:bg-red-50 rounded-lg"
                  >
                    <X class="w-5 h-5" />
                  </button>
                </div>
                <button
                  @click="addUseCase"
                  type="button"
                  class="text-sm text-blue-600 hover:text-blue-700 flex items-center gap-1"
                >
                  <Plus class="w-4 h-4" />
                  添加使用场景
                </button>
              </div>
            </div>

            <!-- 参数配置 -->
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1">
                参数配置
              </label>
              <textarea
                v-model="parametersJson"
                rows="5"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent font-mono text-sm"
                placeholder='请输入 JSON 格式的参数配置，例如: [{"name": "chunk_size", "label": "分块大小", "type": "number", "default": 1000}]'
              ></textarea>
              <p class="text-xs text-gray-500 mt-1">
                JSON 格式的参数配置列表
              </p>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-2 pt-3">
              <button
                @click="closeDialog"
                type="button"
                class="px-3 py-1.5 border border-gray-300 rounded-lg hover:bg-gray-50 text-sm"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="submitting"
                class="px-3 py-1.5 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm"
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
  createChunkStrategy,
  disableChunkStrategy,
  enableChunkStrategy,
  getChunkStrategies,
  updateChunkStrategy,
  type ChunkingStrategy,
  type ChunkingStrategyCreate,
  type ChunkingStrategyUpdate,
  type PaginationResponse,
} from '@/api/chunkStrategyApi'
import { useToast } from '@/composables/useToast'
import { Plus, X } from 'lucide-vue-next'
import { onMounted, reactive, ref } from 'vue'

// Toast 通知
const toast = useToast()

// 数据
const chunkStrategies = ref<ChunkingStrategy[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)

// 对话框
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
const formData = reactive<ChunkingStrategyCreate & { id?: number }>({
  strategy_code: '',
  display_name: '',
  category: null,
  icon: null,
  description: null,
  use_cases: [''],
  parameters: null,
  is_enable: true,
})

// 参数配置 JSON 字符串（用于编辑）
const parametersJson = ref('')

// 将 parametersJson 转换为 parameters
const parseParameters = (): Array<Record<string, any>> | null => {
  if (!parametersJson.value.trim()) {
    return null
  }
  try {
    const parsed = JSON.parse(parametersJson.value)
    return Array.isArray(parsed) ? parsed : null
  } catch (e) {
    return null
  }
}

// 将 parameters 转换为 JSON 字符串
const formatParameters = (params: Array<Record<string, any>> | null): string => {
  if (!params || !Array.isArray(params)) {
    return ''
  }
  try {
    return JSON.stringify(params, null, 2)
  } catch (e) {
    return ''
  }
}

// 加载数据
const loadChunkStrategies = async () => {
  loading.value = true
  try {
    const response = await getChunkStrategies(currentPage.value, pageSize.value)
    if (response.success) {
      chunkStrategies.value = response.data.items
      pagination.value = response.data.pagination
    }
  } catch (error) {
    console.error('加载分块策略失败:', error)
    toast.error('加载分块策略失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 切换页码
const changePage = (page: number) => {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadChunkStrategies()
  }
}

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false
  formData.strategy_code = ''
  formData.display_name = ''
  formData.category = null
  formData.icon = null
  formData.description = null
  formData.use_cases = ['']
  formData.parameters = null
  formData.is_enable = true
  parametersJson.value = ''
  showDialog.value = true
}

// 打开编辑对话框
const openEditDialog = (item: ChunkingStrategy) => {
  isEditMode.value = true
  formData.id = item.id
  formData.strategy_code = item.strategy_code
  formData.display_name = item.display_name
  formData.category = item.category || null
  formData.icon = item.icon || null
  formData.description = item.description || null
  formData.use_cases = item.use_cases && item.use_cases.length > 0 ? [...item.use_cases] : ['']
  formData.parameters = item.parameters
  // 注意：编辑时不允许修改 is_enable，所以不设置它
  parametersJson.value = formatParameters(item.parameters)
  showDialog.value = true
}

// 关闭对话框
const closeDialog = () => {
  showDialog.value = false
  submitting.value = false
}

// 添加使用场景
const addUseCase = () => {
  formData.use_cases.push('')
}

// 删除使用场景
const removeUseCase = (index: number) => {
  formData.use_cases.splice(index, 1)
}

// 提交表单
const handleSubmit = async () => {
  submitting.value = true
  try {
    // 过滤空使用场景
    const useCases = formData.use_cases.filter((uc) => uc.trim() !== '')

    // 解析参数配置
    const parameters = parseParameters()
    if (parametersJson.value.trim() && !parameters) {
      toast.warning('参数配置格式不正确，请输入有效的 JSON 格式')
      submitting.value = false
      return
    }

    if (isEditMode.value) {
      // 更新（注意：不允许修改 is_enable）
      const updateData: ChunkingStrategyUpdate = {
        display_name: formData.display_name.trim(),
        category: formData.category?.trim() || null,
        icon: formData.icon?.trim() || null,
        description: formData.description?.trim() || null,
        use_cases: useCases.length > 0 ? useCases : null,
        parameters: parameters,
      }
      const response = await updateChunkStrategy(formData.strategy_code, updateData)
      if (response.success) {
        toast.success('分块策略更新成功')
        closeDialog()
        loadChunkStrategies()
      } else {
        toast.error(response.message || '更新失败')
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
        parameters: parameters,
        is_enable: formData.is_enable ?? true,
      }
      const response = await createChunkStrategy(createData)
      if (response.success) {
        toast.success('分块策略创建成功')
        closeDialog()
        loadChunkStrategies()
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

// 启用策略
const handleEnable = async (item: ChunkingStrategy) => {
  try {
    const response = await enableChunkStrategy(item.strategy_code)
    if (response.success) {
      toast.success('分块策略已启用')
      loadChunkStrategies()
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

// 禁用策略
const handleDisable = async (item: ChunkingStrategy) => {
  try {
    const response = await disableChunkStrategy(item.strategy_code)
    if (response.success) {
      toast.success('分块策略已禁用')
      loadChunkStrategies()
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

// 格式化日期时间 (yyyy-MM-dd HH:mm:ss)
const formatDateTime = (dateString: string) => {
  const date = new Date(dateString)
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  const hours = String(date.getHours()).padStart(2, '0')
  const minutes = String(date.getMinutes()).padStart(2, '0')
  const seconds = String(date.getSeconds()).padStart(2, '0')
  return `${year}-${month}-${day} ${hours}:${minutes}:${seconds}`
}

// 获取策略代码的颜色类
const getStrategyCodeColorClass = (strategyCode: string): string => {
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
  // 根据策略代码的哈希值选择颜色
  let hash = 0
  for (let i = 0; i < strategyCode.length; i++) {
    hash = strategyCode.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

// 初始化
onMounted(() => {
  loadChunkStrategies()
})
</script>
