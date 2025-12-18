<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">文档类型管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理支持的文档类型</p>
        </div>
        <button
          @click="openCreateDialog"
          class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9 gap-2"
        >
          <Plus class="h-4 w-4" />
          新增类型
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
                  类型代码
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  显示名称
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  文件扩展名
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  排序顺序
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
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="fileTypes.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in fileTypes"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getTypeCodeColorClass(item.type_code)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.type_code }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ item.display_name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex flex-wrap gap-1.5">
                    <span
                      v-for="(ext, idx) in item.extensions"
                      :key="idx"
                      :class="getExtensionColorClass(ext)"
                      class="inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium border"
                    >
                      {{ ext }}
                    </span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ item.sort_order }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  {{ formatDateTime(item.created_at) }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 font-mono">
                  {{ formatDateTime(item.updated_at) }}
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <button
                    @click="openEditDialog(item)"
                    class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                  >
                    编辑
                  </button>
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
    >
      <div
        class="bg-white rounded-2xl shadow-xl w-full max-w-2xl mx-4 overflow-hidden"
        @click.stop
      >
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
          <h3 class="text-lg font-semibold text-gray-900">
            {{ isEditMode ? '编辑文件类型' : '新增文件类型' }}
          </h3>
          <button
            @click="closeDialog"
            type="button"
            class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单内容 -->
        <div class="p-6 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSubmit" class="space-y-5">
            <!-- 类型代码、排序顺序、显示名称 - 同一行 -->
            <div class="grid grid-cols-[120px_60px_1fr] gap-4">
              <!-- 类型代码 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  类型代码<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.type_code"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed"
                  placeholder="txt"
                />
                <p v-if="isEditMode" class="text-xs text-gray-500 mt-2 px-3 py-1.5 bg-blue-50 border border-blue-100 rounded-lg inline-block">
                  类型代码创建后不可修改
                </p>
              </div>

              <!-- 排序顺序 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  排序顺序
                </label>
                <input
                  v-model.number="formData.sort_order"
                  type="number"
                  min="0"
                  class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="1"
                />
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
                  class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="纯文本"
                />
              </div>
            </div>

            <!-- 文件扩展名 -->
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-2">
                文件扩展名<span class="text-red-500 ml-1">*</span>
              </label>
              <div class="flex flex-wrap items-center gap-2.5 mb-3">
                <!-- 已添加的扩展名标签块 -->
                <div
                  v-for="ext in formData.extensions.filter(e => e.trim() !== '')"
                  :key="ext"
                  :class="getExtensionColorClass(ext)"
                  class="relative inline-flex items-center px-4 py-2 pr-1 rounded-lg text-sm font-medium border transition-colors"
                >
                  <span class="mr-1">{{ ext }}</span>
                  <button
                    @click.stop="removeExtension(ext)"
                    type="button"
                    class="absolute -top-2 -right-2 w-5 h-5 flex items-center justify-center bg-white border border-gray-300 rounded-full text-gray-400 hover:text-red-600 hover:border-red-300 transition-colors text-xs shadow-sm"
                  >
                    <X class="w-3.5 h-3.5" />
                  </button>
                </div>
                <!-- 添加扩展名按钮 -->
                <button
                  @click="showNewExtensionInput = true"
                  v-if="!showNewExtensionInput"
                  type="button"
                  class="inline-flex items-center gap-1.5 px-4 py-2 text-sm text-blue-600 hover:text-blue-700 border border-dashed border-blue-300 rounded-lg hover:bg-blue-50 transition-colors font-medium"
                >
                  <Plus class="w-4 h-4" />
                  添加扩展名
                </button>
                <!-- 新扩展名输入框 -->
                <div
                  v-if="showNewExtensionInput"
                  class="inline-flex items-center gap-2"
                >
                  <input
                    v-model="newExtension"
                    @keyup.enter="handleAddExtension"
                    @blur="handleAddExtension"
                    type="text"
                    class="w-24 px-3 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder=".txt"
                    ref="newExtensionInput"
                  />
                </div>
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
    createFileType,
    getFileTypes,
    updateFileType,
    type FileType,
    type FileTypeCreate,
    type FileTypeUpdate,
    type PaginationResponse,
} from '@/api/fileTypeApi'
import { useToast } from '@/composables/useToast'
import { Plus, X } from 'lucide-vue-next'
import { nextTick, onMounted, reactive, ref, watch } from 'vue'

// Toast 通知
const toast = useToast()

// 数据
const fileTypes = ref<FileType[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)

// 对话框
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
const showNewExtensionInput = ref(false)
const newExtension = ref('')
const newExtensionInput = ref<HTMLInputElement | null>(null)
const formData = reactive<FileTypeCreate & { id?: number }>({
  type_code: '',
  display_name: '',
  extensions: [],
  sort_order: 0,
})

// 加载数据
const loadFileTypes = async () => {
  loading.value = true
  try {
    const response = await getFileTypes(currentPage.value, pageSize.value)
    if (response.success) {
      fileTypes.value = response.data.items
      pagination.value = response.data.pagination
    }
  } catch (error) {
    console.error('加载文件类型失败:', error)
    toast.error('加载文件类型失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 切换页码
const changePage = (page: number) => {
  if (page >= 1 && pagination.value && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadFileTypes()
  }
}

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false
  formData.type_code = ''
  formData.display_name = ''
  formData.extensions = []
  formData.sort_order = 0
  showNewExtensionInput.value = false
  newExtension.value = ''
  showDialog.value = true
}

// 打开编辑对话框
const openEditDialog = (item: FileType) => {
  isEditMode.value = true
  formData.id = item.id
  formData.type_code = item.type_code
  formData.display_name = item.display_name
  formData.extensions = [...item.extensions]
  formData.sort_order = item.sort_order
  showNewExtensionInput.value = false
  newExtension.value = ''
  showDialog.value = true
}

// 关闭对话框
const closeDialog = () => {
  showDialog.value = false
  submitting.value = false
  showNewExtensionInput.value = false
  newExtension.value = ''
}

// 添加扩展名
const handleAddExtension = () => {
  const ext = newExtension.value.trim()
  if (ext) {
    // 确保扩展名以点开头
    const formattedExt = ext.startsWith('.') ? ext : `.${ext}`
    // 检查是否已存在
    if (!formData.extensions.includes(formattedExt)) {
      formData.extensions.push(formattedExt)
      newExtension.value = ''
      showNewExtensionInput.value = false
    } else {
      toast.warning('该扩展名已存在')
      newExtension.value = ''
    }
  } else {
    showNewExtensionInput.value = false
  }
}

// 删除扩展名
const removeExtension = (ext: string) => {
  const index = formData.extensions.indexOf(ext)
  if (index !== -1) {
    formData.extensions.splice(index, 1)
  }
}

// 提交表单
const handleSubmit = async () => {
  submitting.value = true
  try {
    // 过滤空扩展名
    const extensions = formData.extensions.filter((ext) => ext.trim() !== '')

    if (extensions.length === 0) {
      toast.warning('请至少添加一个文件扩展名')
      submitting.value = false
      return
    }

    if (isEditMode.value) {
      // 更新
      const updateData: FileTypeUpdate = {
        display_name: formData.display_name,
        extensions: extensions,
        sort_order: formData.sort_order,
      }
      const response = await updateFileType(formData.type_code, updateData)
      if (response.success) {
        toast.success('文件类型更新成功')
        closeDialog()
        loadFileTypes()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      // 创建
      const createData: FileTypeCreate = {
        type_code: formData.type_code.trim(),
        display_name: formData.display_name.trim(),
        extensions: extensions,
        sort_order: formData.sort_order || 0,
      }
      const response = await createFileType(createData)
      if (response.success) {
        toast.success('文件类型创建成功')
        closeDialog()
        loadFileTypes()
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

// 获取类型代码的颜色类
const getTypeCodeColorClass = (typeCode: string): string => {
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
  // 根据类型代码的哈希值选择颜色
  let hash = 0
  for (let i = 0; i < typeCode.length; i++) {
    hash = typeCode.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

// 获取扩展名的颜色类
const getExtensionColorClass = (ext: string): string => {
  // 去掉点号并转换为小写
  const extLower = ext.toLowerCase().replace(/^\./, '')
  const colorMap: Record<string, string> = {
    // 文档类型
    pdf: 'bg-red-100 text-red-700 border-red-200',
    doc: 'bg-blue-100 text-blue-700 border-blue-200',
    docx: 'bg-blue-100 text-blue-700 border-blue-200',
    xls: 'bg-green-100 text-green-700 border-green-200',
    xlsx: 'bg-green-100 text-green-700 border-green-200',
    ppt: 'bg-orange-100 text-orange-700 border-orange-200',
    pptx: 'bg-orange-100 text-orange-700 border-orange-200',
    odt: 'bg-blue-100 text-blue-700 border-blue-200',
    ods: 'bg-green-100 text-green-700 border-green-200',
    odp: 'bg-orange-100 text-orange-700 border-orange-200',
    // 文本类型
    txt: 'bg-gray-100 text-gray-700 border-gray-200',
    md: 'bg-gray-100 text-gray-700 border-gray-200',
    rtf: 'bg-gray-100 text-gray-700 border-gray-200',
    // 代码类型
    py: 'bg-yellow-100 text-yellow-700 border-yellow-200',
    js: 'bg-yellow-100 text-yellow-700 border-yellow-200',
    jsx: 'bg-yellow-100 text-yellow-700 border-yellow-200',
    ts: 'bg-blue-100 text-blue-700 border-blue-200',
    tsx: 'bg-blue-100 text-blue-700 border-blue-200',
    java: 'bg-red-100 text-red-700 border-red-200',
    cpp: 'bg-blue-100 text-blue-700 border-blue-200',
    c: 'bg-blue-100 text-blue-700 border-blue-200',
    cs: 'bg-purple-100 text-purple-700 border-purple-200',
    go: 'bg-cyan-100 text-cyan-700 border-cyan-200',
    rs: 'bg-orange-100 text-orange-700 border-orange-200',
    php: 'bg-indigo-100 text-indigo-700 border-indigo-200',
    rb: 'bg-red-100 text-red-700 border-red-200',
    swift: 'bg-orange-100 text-orange-700 border-orange-200',
    kt: 'bg-purple-100 text-purple-700 border-purple-200',
    // 数据格式
    csv: 'bg-green-100 text-green-700 border-green-200',
    json: 'bg-purple-100 text-purple-700 border-purple-200',
    xml: 'bg-indigo-100 text-indigo-700 border-indigo-200',
    yaml: 'bg-purple-100 text-purple-700 border-purple-200',
    yml: 'bg-purple-100 text-purple-700 border-purple-200',
    toml: 'bg-gray-100 text-gray-700 border-gray-200',
    // 网页类型
    html: 'bg-pink-100 text-pink-700 border-pink-200',
    htm: 'bg-pink-100 text-pink-700 border-pink-200',
    css: 'bg-blue-100 text-blue-700 border-blue-200',
    scss: 'bg-pink-100 text-pink-700 border-pink-200',
    sass: 'bg-pink-100 text-pink-700 border-pink-200',
    less: 'bg-blue-100 text-blue-700 border-blue-200',
    // 图片类型
    jpg: 'bg-pink-100 text-pink-700 border-pink-200',
    jpeg: 'bg-pink-100 text-pink-700 border-pink-200',
    png: 'bg-blue-100 text-blue-700 border-blue-200',
    gif: 'bg-purple-100 text-purple-700 border-purple-200',
    svg: 'bg-orange-100 text-orange-700 border-orange-200',
    webp: 'bg-green-100 text-green-700 border-green-200',
    // 压缩文件
    zip: 'bg-yellow-100 text-yellow-700 border-yellow-200',
    rar: 'bg-red-100 text-red-700 border-red-200',
    '7z': 'bg-green-100 text-green-700 border-green-200',
    tar: 'bg-gray-100 text-gray-700 border-gray-200',
    gz: 'bg-gray-100 text-gray-700 border-gray-200',
    // 其他
    ini: 'bg-gray-100 text-gray-700 border-gray-200',
    conf: 'bg-gray-100 text-gray-700 border-gray-200',
    log: 'bg-gray-100 text-gray-700 border-gray-200',
  }
  
  // 如果找到映射，直接返回
  if (colorMap[extLower]) {
    return colorMap[extLower]
  }
  
  // 对于未映射的扩展名，使用基于哈希的颜色（类似类型代码）
  const colors = [
    'bg-blue-100 text-blue-700 border-blue-200',
    'bg-green-100 text-green-700 border-green-200',
    'bg-purple-100 text-purple-700 border-purple-200',
    'bg-pink-100 text-pink-700 border-pink-200',
    'bg-indigo-100 text-indigo-700 border-indigo-200',
    'bg-yellow-100 text-yellow-700 border-yellow-200',
    'bg-red-100 text-red-700 border-red-200',
    'bg-teal-100 text-teal-700 border-teal-200',
    'bg-orange-100 text-orange-700 border-orange-200',
    'bg-cyan-100 text-cyan-700 border-cyan-200',
  ]
  
  let hash = 0
  for (let i = 0; i < extLower.length; i++) {
    hash = extLower.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % colors.length
  return colors[index]
}

// 监听新扩展名输入框显示，自动聚焦
watch(showNewExtensionInput, (newVal) => {
  if (newVal) {
    nextTick(() => {
      newExtensionInput.value?.focus()
    })
  }
})

// 初始化
onMounted(() => {
  loadFileTypes()
})
</script>
