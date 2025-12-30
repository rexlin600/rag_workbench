<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (26%) -->
    <div class="w-[26%] bg-gradient-to-br from-gray-50 to-gray-100 rounded-xl shadow-lg border border-gray-200 p-4 space-y-3 overflow-y-auto">
      <div class="flex items-center gap-3 pb-3 border-b border-gray-200 mb-3">
        <div class="p-2 bg-indigo-100 rounded-lg">
          <svg
            class="h-6 w-6 text-indigo-600"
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
        </div>
        <h2 class="text-2xl font-bold bg-gradient-to-r from-gray-900 to-gray-700 bg-clip-text text-transparent">
          集合管理
        </h2>
      </div>

      <!-- 向量数据库选择 -->
      <div class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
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
              d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4"
            />
          </svg>
          选择向量数据库
        </label>
        <div class="relative">
          <select
            v-model="selectedVectorDb"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleVectorDbChange"
            :disabled="loadingVectorDbs"
          >
            <option :value="null">请选择数据库</option>
            <option
              v-for="db in vectorDbs"
              :key="db.id"
              :value="db"
            >
              {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
            </option>
          </select>
          <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none">
            <svg v-if="loadingVectorDbs" class="animate-spin h-5 w-5 text-gray-400" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <svg v-else class="h-5 w-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </div>
        </div>
      </div>

      <!-- 新增集合按钮 -->
      <div v-if="selectedVectorDb" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4">
        <button
          class="w-full px-6 py-3 bg-gradient-to-r from-indigo-600 to-indigo-700 text-white rounded-lg font-semibold shadow-lg hover:from-indigo-700 hover:to-indigo-800 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 transition-all duration-200 transform hover:scale-[1.02] active:scale-[0.98]"
          @click="showCreateModal = true"
        >
          <span class="flex items-center justify-center gap-2">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
            </svg>
            新增集合
          </span>
        </button>
      </div>
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!selectedVectorDb" class="text-center text-gray-500 py-12">
        <p>请选择向量数据库后查看集合列表</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">集合列表</h3>
            <p class="text-sm text-gray-500 mt-1">
              {{ selectedVectorDb.provider_display_name }} - {{ selectedVectorDb.vector_db_display_name }}
            </p>
          </div>
          <div class="flex items-center gap-4">
            <button 
              class="p-2 text-gray-400 hover:text-indigo-600 transition-colors bg-gray-50 rounded-full"
              @click="fetchCollections"
              :disabled="loadingCollections"
              title="刷新列表"
            >
              <svg :class="{'animate-spin': loadingCollections}" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
            </button>
            <span class="text-sm text-gray-600">总数: {{ collectionsPagination.total }}</span>
          </div>
        </div>

        <!-- 集合列表 -->
        <div v-if="loadingCollections && collections.length === 0" class="flex justify-center py-12">
          <svg class="animate-spin h-8 w-8 text-indigo-600" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
        </div>

        <div v-else-if="collections.length === 0" class="text-center py-12 text-gray-500 bg-gray-50 rounded-xl border-2 border-dashed border-gray-200">
          <p>暂无集合数据</p>
        </div>

        <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div
            v-for="col in collections"
            :key="col.name"
            class="bg-white border border-gray-200 rounded-xl p-5 hover:shadow-lg transition-all duration-200 group relative"
          >
            <div class="flex justify-between items-start mb-4">
              <div class="flex items-center gap-3">
                <div class="p-2 bg-blue-50 rounded-lg group-hover:bg-blue-100 transition-colors">
                  <svg class="w-5 h-5 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
                  </svg>
                </div>
                <div>
                  <h4 class="font-bold text-gray-900 group-hover:text-indigo-600 transition-colors">{{ col.name }}</h4>
                  <p class="text-xs text-gray-500 truncate max-w-[200px]" :title="col.description || ''">
                    {{ col.description || '无描述' }}
                  </p>
                </div>
              </div>
              <div class="flex gap-1 transition-opacity">
                <button 
                  class="p-1.5 text-gray-400 hover:text-indigo-600 transition-colors"
                  @click="handleViewSchema(col.fields_schema)"
                  title="查看 Schema"
                  v-if="col.fields_schema && Object.keys(col.fields_schema).length > 0"
                >
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
                  </svg>
                </button>
                <button 
                  class="p-1.5 text-gray-400 hover:text-red-600 transition-colors"
                  @click="handleDeleteCollection(col.name)"
                  title="删除集合"
                >
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                </button>
              </div>
            </div>

            <div class="grid grid-cols-2 md:grid-cols-3 gap-3 text-sm">
              <div class="bg-gray-50 rounded-lg p-2 flex flex-col">
                <span class="text-xs text-gray-500 font-semibold mb-1">向量维度</span>
                <span class="text-gray-900 font-mono">{{ col.dimension }}</span>
              </div>
              <div class="bg-gray-50 rounded-lg p-2 flex flex-col">
                <span class="text-xs text-gray-500 font-semibold mb-1">度量方式</span>
                <span class="text-gray-900 font-mono uppercase">{{ col.metric_type || '-' }}</span>
              </div>
              <div class="bg-gray-50 rounded-lg p-2 flex flex-col">
                <span class="text-xs text-gray-500 font-semibold mb-1">数据类型</span>
                <span class="text-gray-900 font-mono uppercase">{{ col.vector_type || 'FLOAT' }}</span>
              </div>
              <div class="bg-gray-50 rounded-lg p-2 flex flex-col">
                <span class="text-xs text-gray-500 font-semibold mb-1">向量数量</span>
                <span class="text-gray-900 font-mono">{{ col.count !== null ? col.count : '-' }}</span>
              </div>
              <div class="bg-gray-50 rounded-lg p-2 flex flex-col">
                <span class="text-xs text-gray-500 font-semibold mb-1">运行状态</span>
                <span :class="getStatusClass(col.status)" class="text-xs font-medium px-2 py-0.5 rounded-full inline-block text-center mt-1">
                  {{ col.status || '-' }}
                </span>
              </div>
            </div>
          </div>
        </div>

        <!-- 分页控制 -->
        <div v-if="collectionsPagination.total_pages > 1" class="flex items-center justify-center gap-2 pt-4">
          <button
            class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
            :disabled="collectionsPagination.page === 1"
            @click="handlePageChange(collectionsPagination.page - 1)"
          >
            上一页
          </button>
          <span class="text-sm text-gray-600">
            第 {{ collectionsPagination.page }} 页 / 共 {{ collectionsPagination.total_pages }} 页
          </span>
          <button
            class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
            :disabled="collectionsPagination.page === collectionsPagination.total_pages"
            @click="handlePageChange(collectionsPagination.page + 1)"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 新增集合弹窗 -->
    <div v-if="showCreateModal" class="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden transform transition-all duration-300 scale-100">
        <div class="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
          <h3 class="text-xl font-bold text-gray-900 flex items-center gap-2">
            <div class="p-1.5 bg-indigo-100 rounded-lg">
              <svg class="w-5 h-5 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
              </svg>
            </div>
            新增集合
          </h3>
          <button @click="showCreateModal = false" class="text-gray-400 hover:text-gray-600 transition-colors">
            <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div class="p-6 space-y-4">
          <div>
            <label class="block text-sm font-semibold text-gray-700 mb-1.5">集合名称</label>
            <input v-model="createFormData.name" type="text" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none" placeholder="输入集合名称 (字母、数字、下划线)" />
          </div>
          <div class="grid grid-cols-2 gap-4">
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-1.5">向量维度</label>
              <input v-model.number="createFormData.dimension" type="number" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none" placeholder="输入向量维度 (如 768)" />
            </div>
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-1.5">向量数据类型</label>
              <select v-model="createFormData.vector_type" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none appearance-none cursor-pointer">
                <option value="FLOAT">FLOAT</option>
                <option value="INT8">INT8</option>
              </select>
            </div>
          </div>
          <div>
            <label class="block text-sm font-semibold text-gray-700 mb-1.5">度量类型</label>
            <select v-model="createFormData.metric_type" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none appearance-none cursor-pointer text-sm">
              <option value="Cosine">Cosine (余弦距离) - 常用于语义搜索</option>
              <option value="DotProduct">DotProduct (点积/内积) - 常用于推荐场景</option>
              <option value="Euclidean">Euclidean (欧氏距离) - 常用于图像、多模态搜索</option>
            </select>
          </div>
          <div>
            <div class="flex items-center justify-between mb-1.5">
              <label class="block text-sm font-semibold text-gray-700">定义 Schema (可选)</label>
              <button @click="addSchemaField" type="button" class="text-xs text-indigo-600 font-bold hover:text-indigo-800 flex items-center gap-1">
                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
                </svg>
                添加字段
              </button>
            </div>
            <div class="space-y-2 max-h-40 overflow-y-auto pr-1">
              <div v-for="(field, index) in createFormData.schema_fields" :key="index" class="flex gap-2 items-center">
                <input v-model="field.name" type="text" class="flex-1 px-3 py-1.5 bg-gray-50 border border-gray-200 rounded-lg text-sm outline-none focus:border-indigo-500" placeholder="字段名称" />
                <select v-model="field.type" class="w-32 px-2 py-1.5 bg-gray-50 border border-gray-200 rounded-lg text-sm outline-none cursor-pointer">
                  <option value="INT">INT</option>
                  <option value="LONG">LONG</option>
                  <option value="FLOAT">FLOAT</option>
                  <option value="STRING">STRING</option>
                  <option value="BOOL">BOOL</option>
                  <option value="ARRAY_INT">ARRAY_INT</option>
                  <option value="ARRAY_LONG">ARRAY_LONG</option>
                  <option value="ARRAY_FLOAT">ARRAY_FLOAT</option>
                  <option value="ARRAY_STRING">ARRAY_STRING</option>
                </select>
                <button @click="removeSchemaField(index)" class="p-1.5 text-gray-400 hover:text-red-500 transition-colors">
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              <div v-if="createFormData.schema_fields.length === 0" class="text-center py-2 text-xs text-gray-400 bg-gray-50 rounded-lg border border-dashed border-gray-200">
                暂无自定义字段
              </div>
            </div>
          </div>
          <div>
            <label class="block text-sm font-semibold text-gray-700 mb-1.5">描述 (可选)</label>
            <textarea v-model="createFormData.description" rows="3" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none resize-none" placeholder="输入集合描述..."></textarea>
          </div>
        </div>
        <div class="px-6 py-4 bg-gray-50 border-t border-gray-100 flex items-center justify-end gap-3">
          <button @click="showCreateModal = false" class="px-5 py-2 text-gray-600 font-semibold hover:text-gray-800 transition-colors">取消</button>
          <button @click="handleCreateCollection" :disabled="creating" class="px-6 py-2 bg-indigo-600 text-white font-bold rounded-xl shadow-lg hover:bg-indigo-700 disabled:opacity-50 disabled:scale-100 transition-all active:scale-95 flex items-center gap-2">
            <svg v-if="creating" class="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            确认创建
          </button>
        </div>
      </div>
    </div>

    <!-- 查看 Schema 弹窗 -->
    <div v-if="showSchemaModal" class="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden transform transition-all duration-300 scale-100">
        <div class="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
          <h3 class="text-xl font-bold text-gray-900 flex items-center gap-2">
            <div class="p-1.5 bg-blue-100 rounded-lg">
              <svg class="w-5 h-5 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
              </svg>
            </div>
            Schema 详情
          </h3>
          <button @click="showSchemaModal = false" class="text-gray-400 hover:text-gray-600 transition-colors">
            <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div class="p-6">
          <div class="bg-gray-50 rounded-xl border border-gray-200 overflow-hidden">
            <table class="min-w-full divide-y divide-gray-200">
              <thead class="bg-gray-100">
                <tr>
                  <th scope="col" class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">字段名称</th>
                  <th scope="col" class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">数据类型</th>
                </tr>
              </thead>
              <tbody class="bg-white divide-y divide-gray-200">
                <tr v-for="(type, name) in currentSchema" :key="name">
                  <td class="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">{{ name }}</td>
                  <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-500 font-mono">{{ type }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="px-6 py-4 bg-gray-50 border-t border-gray-100 flex justify-end">
          <button @click="showSchemaModal = false" class="px-5 py-2 bg-gray-200 text-gray-700 font-semibold rounded-lg hover:bg-gray-300 transition-colors">关闭</button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteConfirm"
      :title="collectionToDelete"
      :loading="isDeleting"
      @confirm="confirmDelete"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { getVectorDatabases, type VectorDatabase } from '@/api/vectorDatabaseApi'
import { listCollections, createCollection, deleteCollection, type CollectionInfo } from '@/api/collectionApi'
import { useToast } from '@/composables/useToast'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'

const toast = useToast()

// 向量数据库列表
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// 集合列表相关
const collections = ref<CollectionInfo[]>([])
const loadingCollections = ref(false)
const collectionsPagination = reactive({
  page: 1,
  page_size: 10,
  total: 0,
  total_pages: 0
})

// 删除集合相关
const showDeleteConfirm = ref(false)
const collectionToDelete = ref('')
const isDeleting = ref(false)

// Schema 查看相关
const showSchemaModal = ref(false)
const currentSchema = ref<Record<string, string>>({})

const handleViewSchema = (schema: Record<string, string> | undefined) => {
  if (schema) {
    currentSchema.value = schema
    showSchemaModal.value = true
  }
}

// 新增集合相关
const showCreateModal = ref(false)
const creating = ref(false)
const createFormData = reactive({
  name: '',
  dimension: 768,
  vector_type: 'FLOAT',
  metric_type: 'Cosine',
  description: '',
  schema_fields: [] as Array<{name: string, type: string}>
})

// 新增 Schema 字段
const addSchemaField = () => {
  createFormData.schema_fields.push({ name: '', type: 'string' })
}

// 移除 Schema 字段
const removeSchemaField = (index: number) => {
  createFormData.schema_fields.splice(index, 1)
}

// 加载向量数据库
const loadVectorDbs = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success) {
      // 过滤掉未启用的
      vectorDbs.value = res.data.items.filter(db => db.enable)
    }
  } catch (error: any) {
    toast.error('获取向量数据库失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingVectorDbs.value = false
  }
}

// 切换数据库
const handleVectorDbChange = () => {
  collectionsPagination.page = 1
  if (selectedVectorDb.value) {
    fetchCollections()
  } else {
    collections.value = []
    collectionsPagination.total = 0
    collectionsPagination.total_pages = 0
  }
}

// 获取集合列表
const fetchCollections = async () => {
  if (!selectedVectorDb.value) return
  
  loadingCollections.value = true
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      collectionsPagination.page,
      collectionsPagination.page_size
    )
    if (res.success) {
      collections.value = res.data.items
      Object.assign(collectionsPagination, res.data.pagination)
    }
  } catch (error: any) {
    toast.error('获取集合列表失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingCollections.value = false
  }
}

// 分页切换
const handlePageChange = (newPage: number) => {
  collectionsPagination.page = newPage
  fetchCollections()
}

// 创建集合
const handleCreateCollection = async () => {
  if (!selectedVectorDb.value) return
  if (!createFormData.name) {
    toast.warning('请输入集合名称')
    return
  }
  if (!createFormData.dimension || createFormData.dimension <= 0) {
    toast.warning('请输入有效的向量维度')
    return
  }

  creating.value = true
  try {
    const res = await createCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      { ...createFormData }
    )
    if (res.success) {
      toast.success('集合创建成功')
      showCreateModal.value = false
      // 重置表单
      createFormData.name = ''
      createFormData.description = ''
      createFormData.schema_fields = []
      // 刷新列表
      fetchCollections()
    }
  } catch (error: any) {
    toast.error('创建集合失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    creating.value = false
  }
}

// 删除集合
const handleDeleteCollection = (name: string) => {
  collectionToDelete.value = name
  showDeleteConfirm.value = true
}

const confirmDelete = async () => {
  if (!selectedVectorDb.value || !collectionToDelete.value) return

  isDeleting.value = true
  try {
    const res = await deleteCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      collectionToDelete.value
    )
    if (res.success) {
      toast.success('集合删除成功')
      showDeleteConfirm.value = false
      fetchCollections()
    }
  } catch (error: any) {
    toast.error('删除集合失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    isDeleting.value = false
  }
}

// 状态样式
const getStatusClass = (status: string | null) => {
  if (!status) return 'bg-gray-100 text-gray-600'
  const s = status.toLowerCase()
  if (s === 'loaded' || s === 'running' || s === 'online') return 'bg-green-100 text-green-700'
  if (s === 'loading' || s === 'creating') return 'bg-yellow-100 text-yellow-700'
  if (s === 'error' || s === 'offline') return 'bg-red-100 text-red-700'
  return 'bg-blue-100 text-blue-700'
}

onMounted(() => {
  loadVectorDbs()
})
</script>

<style scoped>
/* 滚动条美化 */
.overflow-y-auto::-webkit-scrollbar {
  width: 6px;
}
.overflow-y-auto::-webkit-scrollbar-track {
  background: transparent;
}
.overflow-y-auto::-webkit-scrollbar-thumb {
  background: #e2e8f0;
  border-radius: 10px;
}
.overflow-y-auto::-webkit-scrollbar-thumb:hover {
  background: #cbd5e1;
}
</style>
