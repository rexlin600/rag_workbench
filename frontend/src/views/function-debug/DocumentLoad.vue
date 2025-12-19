<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (20%) -->
    <div class="w-1/5 bg-white rounded-lg shadow p-6 space-y-6 overflow-y-auto">
      <h2 class="text-2xl font-bold text-gray-900">文档加载</h2>

      <!-- 文件上传区域 -->
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">
            上传文件
          </label>
          <div
            class="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-blue-400 transition-colors cursor-pointer"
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
            <div class="space-y-2">
              <svg
                class="mx-auto h-12 w-12 text-gray-400"
                stroke="currentColor"
                fill="none"
                viewBox="0 0 48 48"
              >
                <path
                  d="M28 8H12a4 4 0 00-4 4v20m32-12v8m0 0v8a4 4 0 01-4 4H12a4 4 0 01-4-4v-4m32-4l-3.172-3.172a4 4 0 00-5.656 0L28 28M8 32l9.172-9.172a4 4 0 015.656 0L28 28m0 0l4 4m4-24h8m-4-4v8m-12 4h.02"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              <p class="text-sm text-gray-600">
                点击或拖拽文件到此处上传
              </p>
            </div>
          </div>
        </div>

        <!-- 文件信息预览 -->
        <div v-if="uploadedFile" class="space-y-3">
          <div
            class="p-4 rounded-lg border"
            :class="getFileExtensionColorClass(uploadedFile.extension)"
          >
            <div class="flex items-center justify-between mb-2">
              <span class="text-sm font-medium">文件名</span>
              <span
                class="px-2 py-1 rounded text-xs font-semibold"
                :class="getFileExtensionColorClass(uploadedFile.extension)"
              >
                {{ uploadedFile.extension }}
              </span>
            </div>
            <p class="text-sm text-gray-700 truncate" :title="uploadedFile.name">
              {{ uploadedFile.name }}
            </p>
            <div class="mt-2 flex items-center justify-between text-xs text-gray-500">
              <span>大小: {{ formatFileSize(uploadedFile.size) }}</span>
              <span>类型: {{ fileTypeInfo?.display_name || '未知' }}</span>
            </div>
          </div>
        </div>

        <!-- 加载器选择 -->
        <div v-if="loaders.length > 0" class="space-y-2">
          <label class="block text-sm font-medium text-gray-700">
            选择加载器
          </label>
          <select
            v-model="selectedLoader"
            class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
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
        </div>

        <!-- 切块策略选择 -->
        <div v-if="chunkStrategies.length > 0" class="space-y-2">
          <label class="block text-sm font-medium text-gray-700">
            选择切块策略
          </label>
          <select
            v-model="selectedChunkStrategy"
            class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option
              v-for="strategy in chunkStrategies"
              :key="strategy.strategy_code"
              :value="strategy"
            >
              {{ strategy.display_name }}
            </option>
          </select>
        </div>

        <!-- 操作按钮 -->
        <div v-if="uploadedFile && selectedLoader && selectedChunkStrategy">
          <button
            class="w-full px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-50 disabled:cursor-not-allowed"
            :disabled="loading"
            @click="handleLoadDocument"
          >
            {{ loading ? '加载中...' : '开始加载' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 右侧数据预览区 (80%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto">
      <h3 class="text-xl font-bold text-gray-900 mb-4">数据预览</h3>

      <div v-if="!loadResult" class="text-center text-gray-500 py-12">
        <p>请上传文件并选择加载器和切块策略后开始加载</p>
      </div>

      <div v-else class="space-y-4">
        <!-- 加载结果元数据 -->
        <div class="bg-gray-50 rounded-lg p-4">
          <h4 class="font-semibold text-gray-900 mb-3">加载结果</h4>
          <div class="grid grid-cols-2 gap-4 text-sm">
            <div>
              <span class="text-gray-600">文件ID:</span>
              <span class="ml-2 font-mono text-gray-900">
                {{ loadResult.metadata.file_id }}
              </span>
            </div>
            <div>
              <span class="text-gray-600">文件名:</span>
              <span class="ml-2 text-gray-900">
                {{ loadResult.metadata.file_name }}
              </span>
            </div>
            <div>
              <span class="text-gray-600">文档数量:</span>
              <span class="ml-2 text-gray-900">
                {{ loadResult.metadata.total_documents }}
              </span>
            </div>
            <div>
              <span class="text-gray-600">切块数量:</span>
              <span class="ml-2 text-gray-900">
                {{ loadResult.metadata.total_chunks }}
              </span>
            </div>
            <div>
              <span class="text-gray-600">加载耗时:</span>
              <span class="ml-2 text-gray-900">
                {{ loadResult.metadata.load_duration }}秒
              </span>
            </div>
            <div>
              <span class="text-gray-600">时间戳:</span>
              <span class="ml-2 text-gray-900">
                {{ formatTimestamp(loadResult.metadata.timestamp) }}
              </span>
            </div>
          </div>
        </div>

        <!-- 切块列表 -->
        <div>
          <h4 class="font-semibold text-gray-900 mb-3">
            切块列表 ({{ loadResult.chunks.length }})
          </h4>
          <div class="space-y-3 max-h-96 overflow-y-auto">
            <div
              v-for="(chunk, index) in loadResult.chunks"
              :key="chunk.chunk_id"
              class="border border-gray-200 rounded-lg p-4 hover:bg-gray-50"
            >
              <div class="flex items-center justify-between mb-2">
                <span class="text-sm font-medium text-gray-700">
                  Chunk #{{ index + 1 }}
                </span>
                <span class="text-xs text-gray-500">
                  ID: {{ chunk.chunk_id }}
                </span>
              </div>
              <div class="text-sm text-gray-600 mb-2">
                <span class="font-medium">内容:</span>
                <p class="mt-1 text-gray-900 line-clamp-3">
                  {{ chunk.content }}
                </p>
              </div>
              <div class="flex items-center gap-4 text-xs text-gray-500">
                <span>字符数: {{ chunk.metadata.word_count }}</span>
                <span v-if="chunk.metadata.page_number">
                  页码: {{ chunk.metadata.page_number }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
    getChunkStrategiesByCodes,
    type ChunkingStrategy,
} from '@/api/chunkStrategyApi'
import {
    getDocumentLoadersByFileType,
    type DocumentLoader,
} from '@/api/documentLoaderApi'
import {
    getFileTypeByExtension,
    type FileType,
} from '@/api/fileTypeApi'
import { loadDocument } from '@/api/loadDocumentApi'
import { useToast } from '@/composables/useToast'
import { formatFileSize } from '@/utils/formatters'
import { ref } from 'vue'

const toast = useToast()

// 文件上传相关
const fileInputRef = ref<HTMLInputElement | null>(null)
const uploadedFile = ref<{
  name: string
  size: number
  extension: string
  file: File
} | null>(null)

// 文件类型信息
const fileTypeInfo = ref<FileType | null>(null)

// 加载器相关
const loaders = ref<DocumentLoader[]>([])
const selectedLoader = ref<DocumentLoader | null>(null)
const loadingLoaders = ref(false)

// 切块策略相关
const chunkStrategies = ref<ChunkingStrategy[]>([])
const selectedChunkStrategy = ref<ChunkingStrategy | null>(null)
const loadingChunkStrategies = ref(false)

// 加载结果
const loadResult = ref<any>(null)
const loading = ref(false)

// 触发文件选择
const triggerFileInput = () => {
  fileInputRef.value?.click()
}

// 处理文件选择
const handleFileSelect = (event: Event) => {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (file) {
    processFile(file)
  }
}

// 处理拖拽
const handleDrop = (event: DragEvent) => {
  const file = event.dataTransfer?.files[0]
  if (file) {
    processFile(file)
  }
}

// 处理文件
const processFile = async (file: File) => {
  const extension = file.name.split('.').pop()?.toLowerCase() || ''
  
  uploadedFile.value = {
    name: file.name,
    size: file.size,
    extension: extension,
    file: file,
  }

  // 重置状态
  fileTypeInfo.value = null
  loaders.value = []
  selectedLoader.value = null
  chunkStrategies.value = []
  selectedChunkStrategy.value = null
  loadResult.value = null

  // 根据扩展名获取文件类型
  try {
    const response = await getFileTypeByExtension(extension)
    if (response.success && response.data) {
      fileTypeInfo.value = response.data
      
      // 根据文件类型代码获取加载器列表
      await loadLoadersByFileType(response.data.type_code)
    } else {
      toast.warning(`未找到支持扩展名 "${extension}" 的文件类型`)
    }
  } catch (error: any) {
    console.error('获取文件类型失败:', error)
    toast.error(error.response?.data?.detail || '获取文件类型失败')
  }
}

// 根据文件类型代码加载加载器列表
const loadLoadersByFileType = async (fileTypeCode: string) => {
  loadingLoaders.value = true
  try {
    const response = await getDocumentLoadersByFileType(fileTypeCode)
    if (response.success && response.data) {
      loaders.value = response.data
      // 默认选中第一个
      if (response.data.length > 0) {
        selectedLoader.value = response.data[0]
        await handleLoaderChange()
      } else {
        toast.warning('该文件类型没有可用的加载器')
      }
    }
  } catch (error: any) {
    console.error('加载加载器列表失败:', error)
    toast.error(error.response?.data?.detail || '加载加载器列表失败')
  } finally {
    loadingLoaders.value = false
  }
}

// 处理加载器变更
const handleLoaderChange = async () => {
  if (!selectedLoader.value) {
    chunkStrategies.value = []
    selectedChunkStrategy.value = null
    return
  }

  const supportedStrategies = selectedLoader.value.supported_chunk_strategy
  if (!supportedStrategies || supportedStrategies.length === 0) {
    chunkStrategies.value = []
    selectedChunkStrategy.value = null
    toast.warning('该加载器没有支持的切块策略')
    return
  }

  // 根据策略代码列表获取切块策略
  loadingChunkStrategies.value = true
  try {
    const response = await getChunkStrategiesByCodes(supportedStrategies)
    if (response.success && response.data) {
      chunkStrategies.value = response.data
      // 默认选中第一个
      if (response.data.length > 0) {
        selectedChunkStrategy.value = response.data[0]
      }
    }
  } catch (error: any) {
    console.error('加载切块策略列表失败:', error)
    toast.error(error.response?.data?.detail || '加载切块策略列表失败')
  } finally {
    loadingChunkStrategies.value = false
  }
}

// 获取文件扩展名的颜色类
const getFileExtensionColorClass = (ext: string): string => {
  const extLower = ext.toLowerCase()
  const colorMap: Record<string, string> = {
    pdf: 'bg-red-100 text-red-700 border-red-200',
    doc: 'bg-blue-100 text-blue-700 border-blue-200',
    docx: 'bg-blue-100 text-blue-700 border-blue-200',
    xls: 'bg-green-100 text-green-700 border-green-200',
    xlsx: 'bg-green-100 text-green-700 border-green-200',
    ppt: 'bg-orange-100 text-orange-700 border-orange-200',
    pptx: 'bg-orange-100 text-orange-700 border-orange-200',
    txt: 'bg-gray-100 text-gray-700 border-gray-200',
    md: 'bg-gray-100 text-gray-700 border-gray-200',
    csv: 'bg-green-100 text-green-700 border-green-200',
    json: 'bg-purple-100 text-purple-700 border-purple-200',
    xml: 'bg-indigo-100 text-indigo-700 border-indigo-200',
    yaml: 'bg-purple-100 text-purple-700 border-purple-200',
    yml: 'bg-purple-100 text-purple-700 border-purple-200',
  }
  
  return colorMap[extLower] || 'bg-gray-100 text-gray-700 border-gray-200'
}

// 格式化时间戳
const formatTimestamp = (timestamp: string): string => {
  return new Date(timestamp).toLocaleString('zh-CN')
}

// 处理文档加载
const handleLoadDocument = async () => {
  if (!uploadedFile.value || !selectedLoader.value || !selectedChunkStrategy.value) {
    return
  }

  loading.value = true
  try {
    const response = await loadDocument({
      file: uploadedFile.value.file,
      loader_id: selectedLoader.value.loader_code,
      chunk_strategy: selectedChunkStrategy.value.strategy_code,
    })
    
    if (response.success && response.data) {
      loadResult.value = response.data
      toast.success('文档加载成功')
    } else {
      toast.error(response.message || '文档加载失败')
    }
  } catch (error: any) {
    console.error('文档加载失败:', error)
    toast.error(error.response?.data?.detail || '文档加载失败')
  } finally {
    loading.value = false
  }
}
</script>
