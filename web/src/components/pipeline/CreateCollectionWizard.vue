<template>
  <div class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
    <div
      class="bg-white rounded-lg shadow-xl w-full max-w-6xl mx-4 max-h-[92vh] flex flex-col"
      @click.stop
    >
      <!-- 头部 -->
      <div class="flex items-center justify-between px-5 py-3 border-b border-gray-200">
        <div>
          <h3 class="text-lg font-semibold text-gray-900">新建集合</h3>
          <p class="text-xs text-gray-500 mt-0.5" v-if="vectorDb">
            {{ vectorDb.provider_display_name }} - {{ vectorDb.vector_db_display_name }}
          </p>
        </div>
        <button class="p-1 text-gray-400 hover:text-gray-600 transition-colors" @click="$emit('close')">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <!-- 内容区：单页填写 -->
      <div class="flex-1 overflow-y-auto px-5 py-3 space-y-3">
        <div class="grid grid-cols-12 gap-3">
        <!-- 基本信息 -->
        <div class="col-span-6 min-w-0 border border-gray-200 rounded-lg p-3 space-y-2.5">
          <h4 class="text-sm font-semibold text-gray-900">基本信息</h4>

          <div class="grid grid-cols-2 gap-2">
            <div class="col-span-2">
              <label class="block text-xs font-medium text-gray-700 mb-1">
                集合名称 <span class="text-red-500">*</span>
              </label>
              <input
                v-model="formData.name"
                type="text"
                placeholder="3-32位字母、数字、下划线、中划线"
                class="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                :class="{ 'border-red-300': errors.name }"
              />
              <p v-if="errors.name" class="mt-1 text-xs text-red-600">{{ errors.name }}</p>
            </div>
            <div class="col-span-2">
              <label class="block text-xs font-medium text-gray-700 mb-1">集合描述</label>
              <input
                v-model="formData.description"
                type="text"
                placeholder="可选"
                class="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
              />
            </div>
          </div>

          <!-- 动态渲染基本信息字段 -->
          <div class="grid grid-cols-2 gap-2">
            <template v-for="param in basicParams" :key="param.name">
              <div>
                <label class="block text-xs font-medium text-gray-700 mb-1 flex items-center gap-1">
                  <span>{{ param.label }}</span>
                  <span v-if="param.required" class="text-red-500">*</span>
                  <span v-if="isMetricFieldLocked(param)" class="text-[10px] text-purple-600">锁定</span>
                </label>
                <select
                  v-if="param.widget === 'select'"
                  v-model="formData.parameters[param.name]"
                  :disabled="isMetricFieldLocked(param)"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  :class="{ 'border-red-300': errors[param.name], 'bg-gray-100 cursor-not-allowed text-gray-500': isMetricFieldLocked(param) }"
                >
                  <option disabled value="">请选择</option>
                  <option
                    v-for="opt in normalizeSelectOptions(param.options)"
                    :key="String(opt.value)"
                    :value="opt.value"
                  >
                    {{ opt.label }}
                  </option>
                </select>
                <input
                  v-else-if="param.type === 'number' || param.name === 'dimension'"
                  v-model.number="formData.parameters[param.name]"
                  type="number"
                  min="1"
                  step="1"
                  class="w-full px-2.5 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                  :class="{ 'border-red-300': errors[param.name] }"
                />
                <p v-if="isMetricFieldLocked(param)" class="mt-0.5 text-[11px] text-purple-700">混合检索仅支持 dotproduct</p>
                <p v-if="errors[param.name]" class="mt-0.5 text-xs text-red-600">{{ errors[param.name] }}</p>
              </div>
            </template>
          </div>
        </div>

        <!-- 高级配置 -->
        <div class="col-span-6 min-w-0 border border-gray-200 rounded-lg p-3 space-y-2.5">
          <h4 class="text-sm font-semibold text-gray-900">高级配置</h4>

          <!-- DashVector 高级参数（dtype / quantize_type / timeout） -->
          <div v-if="isDashVector" class="grid grid-cols-3 gap-3">
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5">向量数据类型</label>
              <select v-model="dashDtype" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                <option value="FLOAT">FLOAT（默认）</option>
                <option value="INT">INT</option>
              </select>
            </div>
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5">量化类型</label>
              <select v-model="dashQuantize" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                <option :value="''">不量化</option>
                <option value="DUODECIM">DUODECIM</option>
                <option value="FLOAT16">FLOAT16</option>
              </select>
            </div>
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5">建表超时（秒）</label>
              <input v-model.number="dashTimeout" type="number" min="-1" step="1" placeholder="留空=同步默认"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm" />
            </div>
          </div>

          <div class="flex items-center justify-between bg-purple-50 border border-purple-200 rounded-lg px-3 py-2">
            <div class="pr-3 min-w-0">
              <h5 class="text-sm font-medium text-purple-900">混合检索</h5>
              <p class="text-[11px] text-purple-700">BM25 + 向量；DashVector 开启后度量锁定 dotproduct</p>
            </div>
            <label class="relative inline-flex items-center cursor-pointer flex-shrink-0">
              <input type="checkbox" v-model="enableHybridSearch" class="sr-only peer">
              <div class="w-10 h-5 bg-gray-200 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-purple-600"></div>
            </label>
          </div>

          <div class="flex items-center justify-between bg-sky-50 border border-sky-200 rounded-lg px-3 py-2">
            <div class="pr-3 min-w-0">
              <h5 class="text-sm font-medium text-sky-900">父子切块</h5>
              <p class="text-[11px] text-sky-700">自动声明 chunk_level / parent_id，检索可回捞父块</p>
            </div>
            <label class="relative inline-flex items-center cursor-pointer flex-shrink-0">
              <input type="checkbox" v-model="enableParentChild" class="sr-only peer">
              <div class="w-10 h-5 bg-gray-200 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-sky-600"></div>
            </label>
          </div>

          <template v-for="param in advancedParams" :key="param.name">
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5 flex items-center gap-2">
                <span>{{ param.label }}</span>
                <span v-if="param.required" class="text-red-500">*</span>
                <span v-if="isMetricFieldLocked(param)" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-700">
                  <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/></svg>
                  混合检索锁定
                </span>
              </label>

              <!-- Select 类型 -->
              <select
                v-if="param.widget === 'select'"
                v-model="formData.parameters[param.name]"
                :disabled="isMetricFieldLocked(param)"
                class="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all"
                :class="{ 'bg-gray-100 cursor-not-allowed text-gray-500': isMetricFieldLocked(param) }"
              >
                <option
                  v-for="opt in normalizeSelectOptions(param.options)"
                  :key="String(opt.value)"
                  :value="opt.value"
                >
                  {{ opt.label }}
                </option>
              </select>

              <!-- Boolean 类型 -->
              <div v-else-if="param.type === 'boolean'" class="flex items-center gap-4">
                <label class="flex items-center">
                  <input
                    type="radio"
                    :name="param.name"
                    :value="true"
                    v-model="formData.parameters[param.name]"
                    class="mr-2"
                  />
                  启用
                </label>
                <label class="flex items-center">
                  <input
                    type="radio"
                    :name="param.name"
                    :value="false"
                    v-model="formData.parameters[param.name]"
                    class="mr-2"
                  />
                  禁用
                </label>
              </div>

              <!-- Number 类型 -->
              <input
                v-else-if="param.type === 'number'"
                v-model.number="formData.parameters[param.name]"
                type="number"
                class="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all"
              />

              <p v-if="isMetricFieldLocked(param)" class="mt-1 text-xs text-purple-700">
                混合检索仅支持 <code class="px-1 bg-purple-100 rounded">dotproduct</code>
              </p>
              <p v-else-if="param.description" class="mt-1 text-sm text-gray-500">{{ param.description }}</p>
            </div>
          </template>
        </div>
        </div>

        <!-- Schema 配置 -->
        <div class="border border-gray-200 rounded-lg p-3">
          <h4 class="text-sm font-semibold text-gray-900 mb-2">Schema 配置</h4>
          <div class="grid grid-cols-12 gap-3">
          <div class="col-span-5 min-w-0 space-y-3">
            <div class="flex items-center justify-between bg-blue-50 border border-blue-200 rounded-lg px-3 py-2">
              <div class="pr-3 min-w-0">
                <h5 class="text-sm font-medium text-blue-900">启用动态字段</h5>
                <p class="text-xs text-blue-700">允许插入未声明字段。默认关闭，需要列过滤时请先声明字段再入库映射。</p>
              </div>
              <label class="relative inline-flex items-center cursor-pointer flex-shrink-0">
                <input type="checkbox" v-model="enableDynamicField" class="sr-only peer">
                <div class="w-10 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-blue-600"></div>
              </label>
            </div>
            <div
              v-if="enableDynamicField"
              class="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] leading-5 text-amber-900"
            >
              动态字段只解决「没声明的列也能写进去」。列投射（把记录字段写入 Schema 列、以后按列过滤）只支持
              <span class="font-medium">JSON / JSONL / CSV / Excel（按行）</span>
              加载，并在切块时选择「按记录切分」。小说等纯文本不会自动抽章号；空值过滤会误伤召回。
            </div>

            <div v-if="hasSystemFields" class="border border-gray-200 rounded-lg px-3 py-2">
              <p class="text-xs font-medium text-gray-500 mb-1.5">系统预置（只读）</p>
              <div class="flex flex-wrap gap-1">
                <span
                  v-for="f in visibleBaseFields"
                  :key="f.name"
                  class="inline-flex items-center gap-1 px-1.5 py-0.5 bg-gray-50 border border-gray-200 rounded text-[11px] text-gray-700"
                  :title="f.note"
                >
                  <span class="font-mono font-semibold">{{ f.name }}</span>
                  <span class="text-gray-400">{{ f.note }}</span>
                </span>
                <span
                  v-for="f in autoInjectedFields"
                  :key="f.name"
                  class="inline-flex items-center gap-1 px-1.5 py-0.5 bg-sky-50 border border-sky-200 rounded text-[11px] text-sky-700"
                  :title="f.note"
                >
                  <span class="font-mono font-semibold">{{ f.name }}</span>
                  <span class="text-sky-500">{{ f.note }}</span>
                </span>
              </div>
            </div>

            <p class="text-[11px] leading-5 text-gray-500 px-1">
              需要按列过滤时，在右侧手动添加字段；入库页再把结构化记录映射到这些列。不要依赖预置类型自动抽取。
            </p>
          </div>

          <div class="col-span-7 min-w-0">
            <div class="flex items-center justify-between mb-2">
              <h5 class="text-sm font-medium text-gray-900">预定义字段</h5>
              <button
                type="button"
                @click="addSchemaField"
                class="inline-flex items-center px-2.5 py-1 text-xs font-medium text-blue-600 bg-blue-50 rounded-lg hover:bg-blue-100 transition-colors"
              >
                <svg class="w-3.5 h-3.5 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
                </svg>
                添加字段
              </button>
            </div>

            <div v-if="formData.schema_fields.length === 0" class="text-center py-8 bg-gray-50 rounded-lg text-gray-500 text-sm">
              还没有预定义字段。点「添加字段」声明列；入库时再映射结构化记录。
            </div>

            <div v-else class="border border-gray-200 rounded-lg overflow-hidden">
              <div class="grid grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_7.5rem_2rem] gap-2 px-2 py-1.5 bg-gray-50 text-[11px] text-gray-500">
                <span>字段名</span>
                <span>中文说明</span>
                <span>类型</span>
                <span></span>
              </div>
              <div class="divide-y divide-gray-100">
                <div
                  v-for="(field, index) in formData.schema_fields"
                  :key="index"
                  class="grid grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_7.5rem_2rem] gap-2 px-2 py-1.5 items-center"
                >
                  <input
                    v-model="field.name"
                    type="text"
                    placeholder="chapter_no"
                    class="w-full min-w-0 px-2 py-1 border border-gray-300 rounded text-xs font-mono focus:ring-1 focus:ring-blue-500 focus:border-blue-500"
                    @blur="syncFieldLabel(field)"
                  />
                  <input
                    v-model="field.label"
                    type="text"
                    placeholder="章号"
                    class="w-full min-w-0 px-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-blue-500 focus:border-blue-500"
                  />
                  <select
                    v-model="field.type"
                    class="w-full min-w-0 px-1.5 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-blue-500 focus:border-blue-500"
                  >
                    <option value="">类型</option>
                    <option
                      v-for="type in availableFieldTypes"
                      :key="type.value"
                      :value="type.value"
                    >
                      {{ type.label }}
                    </option>
                  </select>
                  <button
                    type="button"
                    @click="removeSchemaField(index)"
                    class="p-1 text-red-500 hover:bg-red-50 rounded"
                  >
                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                    </svg>
                  </button>
                </div>
              </div>
            </div>
          </div>
          </div>
        </div>
      </div>

      <!-- 底部按钮 -->
      <div class="flex items-center justify-end gap-3 px-5 py-3 border-t border-gray-200">
        <button
          type="button"
          @click="$emit('close')"
          class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
        >
          取消
        </button>
        <button
          type="button"
          @click="submitCreate"
          :disabled="!canCreate || creating"
          class="px-6 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
        >
          <svg v-if="creating" class="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
          {{ creating ? '创建中...' : '创建集合' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch } from 'vue'
import { createCollection, type CollectionCreate } from '@/services/pipeline/collectionApi'
import { useToast } from '@/composables/useToast'

const props = defineProps<{
  vectorDb: any
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'created'): void
}>()

const toast = useToast()

const creating = ref(false)
const enableDynamicField = ref(false)
const enableHybridSearch = ref(false)
const enableParentChild = ref(false)

const dbNameLower = computed(() => props.vectorDb?.vector_db_name?.toLowerCase() || '')
const isDashVector = computed(() => dbNameLower.value.includes('dashvector'))
const isMilvus = computed(() => dbNameLower.value.includes('milvus'))

// DashVector 高级参数
const dashDtype = ref<'FLOAT' | 'INT'>('FLOAT')
const dashQuantize = ref<string>('')
const dashTimeout = ref<number | null>(null)

// Milvus 始终创建的基础字段（flat 格式对齐）
const MILVUS_BASE_FIELDS = [
  { name: 'id',           type: 'INT64',   note: '主键，自增' },
  { name: 'vector',       type: 'FLOAT_VECTOR', note: '向量数据' },
  { name: 'content',      type: 'VARCHAR', note: '文本内容' },
  { name: 'embedding_id', type: 'VARCHAR', note: '嵌入 ID' },
  { name: 'word_count',   type: 'INT64',   note: '字符数' },
  { name: 'token_count',  type: 'INT64',   note: 'Token 数' },
  { name: 'dimension',    type: 'INT64',   note: '向量维度' },
  { name: 'ref_chunk_id', type: 'VARCHAR', note: '来源切块 ID' },
]

// 父子切块自动注入的字段（enable_parent_child=true 时生效）
const PARENT_CHILD_INJECTED_FIELDS = [
  { name: 'chunk_level', type: 'string', note: 'parent / child' },
  { name: 'parent_id',   type: 'string', note: '父块 embedding_id' },
]

// 当前向量库展示的基础字段（Milvus 有 schema，DashVector/Chroma schema-free 不展示）
const visibleBaseFields = computed(() =>
  isMilvus.value ? MILVUS_BASE_FIELDS : []
)

// 当前自动注入的字段
const autoInjectedFields = computed(() =>
  enableParentChild.value ? PARENT_CHILD_INJECTED_FIELDS : []
)

// 是否有任何系统预置字段需要展示
const hasSystemFields = computed(() =>
  visibleBaseFields.value.length > 0 || autoInjectedFields.value.length > 0
)

// 判断字段是否被「混合检索」锁定（DashVector hybrid 强制 metric=dotproduct）
const METRIC_FIELD_NAMES = new Set(['metric', 'metric_type', 'distance_metric'])
const isMetricFieldLocked = (param: any): boolean => {
  if (!param || !isDashVector.value || !enableHybridSearch.value) return false
  return METRIC_FIELD_NAMES.has(param.name)
}

const DEFAULT_DIMENSION_OPTIONS = [
  { label: '64', value: 64 },
  { label: '128', value: 128 },
  { label: '256', value: 256 },
  { label: '384 (MiniLM)', value: 384 },
  { label: '512', value: 512 },
  { label: '768 (Base)', value: 768 },
  { label: '1024 (Large)', value: 1024 },
  { label: '1536 (OpenAI)', value: 1536 },
  { label: '2048', value: 2048 },
  { label: '3072 (text-embedding-3)', value: 3072 }
]

const MILVUS_METRIC_OPTIONS = [
  { label: 'COSINE (余弦相似度)', value: 'COSINE' },
  { label: 'L2 (欧氏距离)', value: 'L2' },
  { label: 'IP (内积)', value: 'IP' }
]

const DASHVECTOR_METRIC_OPTIONS = [
  { label: 'cosine (余弦相似度)', value: 'cosine' },
  { label: 'euclidean (欧氏距离)', value: 'euclidean' },
  { label: 'dotproduct (内积)', value: 'dotproduct' }
]

const MILVUS_INDEX_OPTIONS = [
  { label: 'AUTOINDEX (自动选择，推荐)', value: 'AUTOINDEX' },
  { label: 'HNSW (高性能)', value: 'HNSW' },
  { label: 'IVF_FLAT (高召回率)', value: 'IVF_FLAT' },
  { label: 'FLAT (精确搜索)', value: 'FLAT' }
]

const normalizeSelectOptions = (options: any): Array<{ label: string; value: string | number }> => {
  if (!Array.isArray(options) || options.length === 0) return []
  return options.map((opt: any) => {
    if (opt && typeof opt === 'object') {
      const value = opt.value ?? opt
      return { label: String(opt.label ?? value), value }
    }
    return { label: String(opt), value: opt }
  })
}

const hasSelectOptions = (param: any): boolean =>
  Array.isArray(param?.options) && param.options.length > 0

const ensureSelectOptions = (param: any, options: Array<{ label: string; value: string | number }>) => {
  if (param.widget === 'select' && !hasSelectOptions(param)) {
    param.options = options
  }
}

// 表单数据
const formData = reactive({
  name: '',
  description: '',
  dimension: 0,
  metric_type: '',
  vector_type: 'FLOAT',
  parameters: {} as Record<string, any>,
  schema_fields: [] as Array<{name: string, type: string, label: string}>
})

// 错误信息
const errors = reactive<Record<string, string>>({})

// 获取向量数据库参数配置
const vectorDbParams = computed(() => {
  const raw = props.vectorDb?.parameters
  const params = (Array.isArray(raw) ? raw : []).map((p: any) => ({
    ...p,
    options: Array.isArray(p?.options) ? [...p.options] : p?.options
  }))
  const dbName = props.vectorDb?.vector_db_name?.toLowerCase() || ''
  const has = (name: string) => params.some((p: any) => p.name === name)

  // 缺字段时补齐；已有字段但 options 为空时在后面统一回填
  if (dbName.includes('milvus')) {
    if (!has('dimension')) {
      params.push({
        name: 'dimension',
        type: 'number',
        label: '向量维度',
        widget: 'select',
        default: 768,
        options: DEFAULT_DIMENSION_OPTIONS,
        required: true,
        description: '向量维度，必须与嵌入模型的输出维度一致。范围：1-32768'
      })
    }
    if (!has('metric_type')) {
      params.push({
        name: 'metric_type',
        type: 'string',
        label: '距离度量类型',
        widget: 'select',
        default: 'COSINE',
        options: MILVUS_METRIC_OPTIONS,
        required: true,
        description: '向量距离度量方式，影响搜索结果的相关性计算'
      })
    }
    if (!has('index_type')) {
      params.push({
        name: 'index_type',
        type: 'string',
        label: '索引类型',
        widget: 'select',
        default: 'AUTOINDEX',
        options: MILVUS_INDEX_OPTIONS,
        required: true,
        description: '索引类型决定了查询性能和资源消耗'
      })
    }
  }

  if (dbName.includes('dashvector')) {
    if (!has('dimension')) {
      params.push({
        name: 'dimension',
        type: 'number',
        label: '向量维度',
        widget: 'select',
        default: 1536,
        options: DEFAULT_DIMENSION_OPTIONS,
        required: true,
        description: '向量维度，必须与嵌入模型的输出维度一致'
      })
    }
    if (!has('metric') && !has('metric_type')) {
      params.push({
        name: 'metric',
        type: 'string',
        label: '距离度量方式',
        widget: 'select',
        default: 'cosine',
        options: DASHVECTOR_METRIC_OPTIONS,
        required: true,
        description: '向量距离度量方式，影响搜索结果的相关性计算'
      })
    }
  }

  for (const param of params) {
    if (param.name === 'dimension') {
      ensureSelectOptions(param, DEFAULT_DIMENSION_OPTIONS)
    } else if (METRIC_FIELD_NAMES.has(param.name)) {
      ensureSelectOptions(
        param,
        dbName.includes('dashvector') ? DASHVECTOR_METRIC_OPTIONS : MILVUS_METRIC_OPTIONS
      )
    } else if (param.name === 'index_type') {
      ensureSelectOptions(param, MILVUS_INDEX_OPTIONS)
    }
  }

  return params
})

// 基本信息字段（维度、度量类型、索引类型等）
const basicParams = computed(() => {
  return vectorDbParams.value.filter((p: any) =>
    ['dimension', 'metric_type', 'metric', 'index_type', 'dtype', 'vector_type'].includes(p.name)
  )
})

// 高级配置字段（排除不应该在表单中显示的特殊参数）
const advancedParams = computed(() => {
  // 这些参数不应该作为普通表单字段显示：
  // - dimension, metric_type, index_type, dtype, vector_type: 基本参数，已在第1步处理
  // - fields_schema, schema_fields: 在第3步 Schema 配置中处理
  // - collection_name, collection_description: 直接使用 formData.name 和 formData.description
  // - vectorize, vectorize_config: 向量化配置，需要特殊处理
  const excludedParams = [
    // 基本参数
    'dimension', 'metric_type', 'metric', 'index_type', 'dtype', 'vector_type',
    // Schema 相关参数
    'fields_schema', 'schema_fields', 'field_schema', 'fields_definition', 'field_definition',
    'collection_fields', 'schema', 'field_types',
    // 名称和描述参数
    'collection_name', 'collection_description', 'collection_name_alias',
    'description', 'collection_desc', 'desc', 'name',
    // 向量化配置
    'vectorize', 'vectorize_config', 'embedding_config',
    // 其他特殊参数
    'enable_dynamic_field', 'auto_id', 'primary_key'
  ]

  // 同时检查参数名和标签
  return vectorDbParams.value.filter((p: any) => {
    // 如果参数名在排除列表中，过滤掉
    if (excludedParams.includes(p.name)) {
      return false
    }

    // 检查标签是否包含需要特殊处理的字段
    const label = (p.label || '').toLowerCase()
    const desc = (p.description || '').toLowerCase()

    // 排除标签为"字段定义"、"集合名称"、"集合描述"、"向量化配置"等的参数
    const excludedLabels = [
      '字段定义', '集合名称', '集合描述', '向量化配置',
      'fields definition', 'collection name', 'collection description',
      'schema', 'vectorize'
    ]

    const isExcludedByLabel = excludedLabels.some(excluded =>
      label.includes(excluded) || excluded.includes(label)
    )

    // 排除描述中包含"必须包含一个主键字段"等的参数（这是 fields_schema 的特征描述）
    const isExcludedByDesc = desc.includes('主键字段') || desc.includes('向量化字段')

    return !isExcludedByLabel && !isExcludedByDesc
  })
})

// 可用的字段类型（根据向量数据库类型返回）
const availableFieldTypes = computed(() => {
  const dbName = props.vectorDb?.vector_db_name?.toLowerCase() || ''

  if (dbName.includes('dashvector')) {
    // 阿里云 DashVector 支持的类型
    // 参考：https://help.aliyun.com/document_detail/2510228.html
    // 列表类型不支持 Schema Free，必须预定义
    return [
      // ===== 基础类型（支持 Schema Free） =====
      { label: 'Str (字符串)', value: 'str', description: '字符串类型，支持动态字段' },
      { label: 'Float (浮点数)', value: 'float', description: '浮点数类型，支持动态字段' },
      { label: 'Int (32位整数)', value: 'int', description: '整数类型，支持动态字段' },
      { label: 'Long (64位整数)', value: 'long', description: '长整数类型，支持动态字段' },
      { label: 'Bool (布尔值)', value: 'bool', description: '布尔值类型，支持动态字段' },
      // ===== 列表类型（不支持 Schema Free，必须预定义） =====
      // 注意：value 必须与后端 list_type_map 的键完全一致，使用方括号形式
      { label: 'List[Str] (字符串数组)', value: 'list[str]', description: '字符串列表，必须预定义' },
      { label: 'List[Int] (整数数组)', value: 'list[int]', description: '整数列表，必须预定义' },
      { label: 'List[Long] (长整数数组)', value: 'list[long]', description: '长整数列表，必须预定义' },
      { label: 'List[Float] (浮点数数组)', value: 'list[float]', description: '浮点数列表，必须预定义' },
      { label: 'List[Bool] (布尔数组)', value: 'list[bool]', description: '布尔值列表，必须预定义' }
    ]
  } else if (dbName.includes('milvus')) {
    // Milvus 支持的类型（参考官方文档：https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/DataType.md）
    return [
      { label: 'Bool (布尔值)', value: 'bool', description: 'Boolean 类型' },
      { label: 'Int8 (8位整数)', value: 'int8', description: 'Int8 类型，范围 -128 到 127' },
      { label: 'Int16 (16位整数)', value: 'int16', description: 'Int16 类型' },
      { label: 'Int32 (32位整数)', value: 'int32', description: 'Int32 类型' },
      { label: 'Int64 (64位整数)', value: 'int64', description: 'Int64 类型' },
      { label: 'Float (浮点数)', value: 'float', description: 'Float 类型' },
      { label: 'Double (双精度)', value: 'double', description: 'Double 类型' },
      { label: 'VarChar (可变字符串)', value: 'varchar', description: 'VarChar 类型，最大长度 65535' },
      { label: 'JSON (JSON对象)', value: 'json', description: 'JSON 类型，用于存储复杂结构' },
      { label: 'Array (数组)', value: 'array', description: 'Array 类型' }
    ]
  } else {
    // 默认类型
    return [
      { label: 'String (字符串)', value: 'string' },
      { label: 'Integer (整数)', value: 'integer' },
      { label: 'Float (浮点数)', value: 'float' },
      { label: 'Boolean (布尔值)', value: 'boolean' }
    ]
  }
})

// 初始化表单默认值 - 监听所有参数（包括自动添加的）
watch(() => vectorDbParams.value, (params) => {
  if (params && params.length > 0) {
    params.forEach((param: any) => {
      if (param.name === 'enable_dynamic_field') {
        return
      }
      if (param.default !== undefined && param.default !== null) {
        // 处理布尔值的转换（数据库可能存储为 0/1）
        let value = param.default
        if (param.type === 'boolean') {
          value = Boolean(param.default)
        }
        // 直接赋值给响应式对象
        formData.parameters[param.name] = value
      }
    })
    formData.parameters.enable_dynamic_field = enableDynamicField.value
  }
}, { immediate: true, deep: true })

// 监听 dimension 和 metric_type 变化
watch(() => formData.parameters, (params) => {
  formData.dimension = params.dimension || 0
  formData.metric_type = params.metric_type || params.metric || ''
  formData.vector_type = params.dtype || params.vector_type || 'FLOAT'
}, { deep: true, immediate: true })

// 监听动态字段开关，同步到 parameters
watch(enableDynamicField, (val) => {
  formData.parameters.enable_dynamic_field = val
}, { immediate: true })

// 混合检索开关：DashVector 启用时联动锁 metric=dotproduct
watch(enableHybridSearch, (val) => {
  if (val && isDashVector.value) {
    formData.parameters.metric = 'dotproduct'
    formData.metric_type = 'dotproduct'
  }
})

const canCreate = computed(() => {
  if (!formData.name || formData.name.length < 3 || !/^[a-zA-Z0-9_-]+$/.test(formData.name)) {
    return false
  }
  const requiredParams = [
    ...basicParams.value.filter((p: any) => p.required),
    ...advancedParams.value.filter((p: any) => p.required)
  ]
  for (const param of requiredParams) {
    const value = formData.parameters[param.name]
    if (value === undefined || value === null || value === '') {
      return false
    }
  }
  if (formData.schema_fields.some(f => !f.name || !f.type)) return false
  if (isDashVector.value && formData.schema_fields.length > 64) return false
  return true
})

const submitCreate = () => {
  validateBasicInfo()
  validateAdvancedInfo()
  validateSchemaInfo()
  if (Object.keys(errors).length > 0) return
  handleCreate()
}

// 验证基本信息
const validateBasicInfo = () => {
  delete errors.name

  if (!formData.name) {
    errors.name = '请输入集合名称'
    return
  }

  if (formData.name.length < 3) {
    errors.name = '集合名称至少需要3个字符'
    return
  }

  if (formData.name.length > 32) {
    errors.name = '集合名称不能超过32个字符'
    return
  }

  if (!/^[a-zA-Z0-9_-]+$/.test(formData.name)) {
    errors.name = '集合名称只能包含字母、数字、下划线和中划线'
    return
  }

  // 验证必填参数
  basicParams.value.forEach((param: any) => {
    if (param.required && !formData.parameters[param.name]) {
      errors[param.name] = `请选择${param.label}`
    } else {
      delete errors[param.name]
    }
  })
}

// 验证高级信息
const validateAdvancedInfo = () => {
  advancedParams.value.forEach((param: any) => {
    if (param.required && !formData.parameters[param.name]) {
      errors[param.name] = `请选择${param.label}`
    } else {
      delete errors[param.name]
    }
  })
}

// 验证 Schema 信息
const validateSchemaInfo = () => {
  formData.schema_fields.forEach((field, index) => {
    if (!field.name) {
      errors[`field_${index}_name`] = '请输入字段名'
    } else if (!field.type) {
      errors[`field_${index}_type`] = '请选择字段类型'
    } else {
      delete errors[`field_${index}_name`]
      delete errors[`field_${index}_type`]
    }
  })
}

// 添加字段
const addSchemaField = () => {
  formData.schema_fields.push({ name: '', type: '', label: '' })
}

// 移除字段
const removeSchemaField = (index: number) => {
  formData.schema_fields.splice(index, 1)
}

type SchemaKind = 'str' | 'int'
type SchemaPresetGroup = 'narrative' | 'legal' | 'knowledge' | 'ops'
type SchemaPresetId =
  | 'novel' | 'news' | 'media'
  | 'legal' | 'announcement' | 'standard' | 'contract'
  | 'internal' | 'manual' | 'academic' | 'textbook' | 'meeting'
  | 'finance' | 'faq' | 'ticket' | 'patent' | 'code' | 'medical'

const SCHEMA_FIELD_LABELS: Record<string, string> = {
  book_title: '书名',
  volume_no: '卷号（第一卷 / 人界篇）',
  chapter_no: '章号（第108章 / 第一百零八章）',
  chapter_title: '章节标题',
  outlet: '媒体来源',
  section: '栏目 / 章节',
  region: '地区',
  publish_date: '发布日期',
  title: '标题',
  account: '账号',
  platform: '平台',
  publish_time: '发布时间',
  post_type: '内容类型',
  law_name: '法律名称',
  article_no: '条款号',
  jurisdiction: '适用辖区',
  effective_date: '生效日期',
  doc_status: '文本状态',
  org_name: '发布机关',
  announce_no: '文号',
  announce_date: '发文日期',
  announce_type: '文种',
  standard_no: '标准号',
  standard_name: '标准名称',
  version: '版本',
  committee: '归口单位',
  contract_no: '合同编号',
  contract_type: '合同类型',
  party_a: '甲方',
  sign_date: '签署日期',
  expiry_date: '到期日期',
  dept: '部门',
  doc_type: '文档类型',
  product: '产品',
  module: '模块',
  lang: '语言',
  paper_title: '论文题名',
  year: '年份',
  venue: '期刊 / 会议',
  doi: 'DOI',
  course: '课程',
  subject: '学科',
  lesson_no: '课次',
  grade: '学段 / 年级',
  meeting_date: '会议日期',
  project: '项目',
  meeting_type: '会议类型',
  organizer: '组织者',
  company: '公司',
  report_type: '报告类型',
  fiscal_period: '报告期',
  market: '市场',
  category: '分类',
  channel: '渠道',
  locale: '语言地区',
  ticket_id: '工单号',
  severity: '严重度',
  status: '状态',
  patent_no: '专利号',
  ipc: 'IPC 分类',
  apply_date: '申请日',
  inventor: '发明人',
  repo: '仓库',
  language: '编程语言',
  path: '文件路径',
  symbol: '符号 / 函数',
  guideline_name: '指南名称',
  department: '科室',
  audience: '受众'
}

const SCHEMA_PRESET_GROUP_LABELS: Record<SchemaPresetGroup, string> = {
  narrative: '叙事与媒体',
  legal: '法规与公务',
  knowledge: '知识与协作',
  ops: '经营与服务'
}

const SCHEMA_PRESETS: Array<{
  id: SchemaPresetId
  group: SchemaPresetGroup
  label: string
  hint: string
  fields: Array<{ name: string; kind: SchemaKind }>
}> = [
  {
    id: 'novel',
    group: 'narrative',
    label: '长篇小说',
    hint: '书 / 卷 / 章号，供按章过滤',
    fields: [
      { name: 'book_title', kind: 'str' },
      { name: 'volume_no', kind: 'str' },
      { name: 'chapter_no', kind: 'str' },
      { name: 'chapter_title', kind: 'str' }
    ]
  },
  {
    id: 'news',
    group: 'narrative',
    label: '新闻资讯',
    hint: '媒体 / 栏目 / 地区 / 日期',
    fields: [
      { name: 'outlet', kind: 'str' },
      { name: 'section', kind: 'str' },
      { name: 'region', kind: 'str' },
      { name: 'publish_date', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  },
  {
    id: 'media',
    group: 'narrative',
    label: '媒体推文',
    hint: '账号 / 平台 / 发布时间',
    fields: [
      { name: 'account', kind: 'str' },
      { name: 'platform', kind: 'str' },
      { name: 'publish_time', kind: 'str' },
      { name: 'post_type', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  },
  {
    id: 'legal',
    group: 'legal',
    label: '法律条文',
    hint: '法名 / 条号 / 辖区 / 时效',
    fields: [
      { name: 'law_name', kind: 'str' },
      { name: 'article_no', kind: 'str' },
      { name: 'chapter_title', kind: 'str' },
      { name: 'jurisdiction', kind: 'str' },
      { name: 'effective_date', kind: 'str' },
      { name: 'doc_status', kind: 'str' }
    ]
  },
  {
    id: 'announcement',
    group: 'legal',
    label: '官方公告',
    hint: '机关 / 文号 / 日期 / 文种',
    fields: [
      { name: 'org_name', kind: 'str' },
      { name: 'announce_no', kind: 'str' },
      { name: 'announce_date', kind: 'str' },
      { name: 'announce_type', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  },
  {
    id: 'standard',
    group: 'legal',
    label: '标准规范',
    hint: '标准号 / 名称 / 版本 / 发布日',
    fields: [
      { name: 'standard_no', kind: 'str' },
      { name: 'standard_name', kind: 'str' },
      { name: 'version', kind: 'str' },
      { name: 'publish_date', kind: 'str' },
      { name: 'committee', kind: 'str' }
    ]
  },
  {
    id: 'contract',
    group: 'legal',
    label: '合同协议',
    hint: '合同号 / 类型 / 签署与到期日',
    fields: [
      { name: 'contract_no', kind: 'str' },
      { name: 'contract_type', kind: 'str' },
      { name: 'party_a', kind: 'str' },
      { name: 'sign_date', kind: 'str' },
      { name: 'expiry_date', kind: 'str' }
    ]
  },
  {
    id: 'internal',
    group: 'knowledge',
    label: '内部知识',
    hint: '部门 / 文档类型 / 产品 / 版本',
    fields: [
      { name: 'dept', kind: 'str' },
      { name: 'doc_type', kind: 'str' },
      { name: 'product', kind: 'str' },
      { name: 'version', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  },
  {
    id: 'manual',
    group: 'knowledge',
    label: '技术手册',
    hint: '产品 / 版本 / 模块 / 章节',
    fields: [
      { name: 'product', kind: 'str' },
      { name: 'version', kind: 'str' },
      { name: 'module', kind: 'str' },
      { name: 'section', kind: 'str' },
      { name: 'lang', kind: 'str' }
    ]
  },
  {
    id: 'academic',
    group: 'knowledge',
    label: '学术论文',
    hint: '题名 / 年份 / 期刊 / 章节 / DOI',
    fields: [
      { name: 'paper_title', kind: 'str' },
      { name: 'year', kind: 'int' },
      { name: 'venue', kind: 'str' },
      { name: 'section', kind: 'str' },
      { name: 'doi', kind: 'str' }
    ]
  },
  {
    id: 'textbook',
    group: 'knowledge',
    label: '教材讲义',
    hint: '课程 / 学科 / 课次 / 章节',
    fields: [
      { name: 'course', kind: 'str' },
      { name: 'subject', kind: 'str' },
      { name: 'lesson_no', kind: 'int' },
      { name: 'chapter_title', kind: 'str' },
      { name: 'grade', kind: 'str' }
    ]
  },
  {
    id: 'meeting',
    group: 'knowledge',
    label: '会议纪要',
    hint: '日期 / 项目 / 类型 / 组织者',
    fields: [
      { name: 'meeting_date', kind: 'str' },
      { name: 'project', kind: 'str' },
      { name: 'meeting_type', kind: 'str' },
      { name: 'organizer', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  },
  {
    id: 'finance',
    group: 'ops',
    label: '财报研报',
    hint: '公司 / 报告类型 / 报告期 / 市场',
    fields: [
      { name: 'company', kind: 'str' },
      { name: 'report_type', kind: 'str' },
      { name: 'fiscal_period', kind: 'str' },
      { name: 'publish_date', kind: 'str' },
      { name: 'market', kind: 'str' }
    ]
  },
  {
    id: 'faq',
    group: 'ops',
    label: '客服 FAQ',
    hint: '产品 / 分类 / 渠道 / 语言',
    fields: [
      { name: 'product', kind: 'str' },
      { name: 'category', kind: 'str' },
      { name: 'channel', kind: 'str' },
      { name: 'locale', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  },
  {
    id: 'ticket',
    group: 'ops',
    label: '工单记录',
    hint: '单号 / 产品 / 严重度 / 状态',
    fields: [
      { name: 'ticket_id', kind: 'str' },
      { name: 'product', kind: 'str' },
      { name: 'severity', kind: 'str' },
      { name: 'status', kind: 'str' },
      { name: 'module', kind: 'str' }
    ]
  },
  {
    id: 'patent',
    group: 'ops',
    label: '专利文献',
    hint: '专利号 / IPC / 申请日 / 发明人',
    fields: [
      { name: 'patent_no', kind: 'str' },
      { name: 'ipc', kind: 'str' },
      { name: 'apply_date', kind: 'str' },
      { name: 'inventor', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  },
  {
    id: 'code',
    group: 'ops',
    label: '代码文档',
    hint: '仓库 / 语言 / 路径 / 符号',
    fields: [
      { name: 'repo', kind: 'str' },
      { name: 'language', kind: 'str' },
      { name: 'path', kind: 'str' },
      { name: 'symbol', kind: 'str' },
      { name: 'version', kind: 'str' }
    ]
  },
  {
    id: 'medical',
    group: 'ops',
    label: '医疗指南',
    hint: '指南名 / 科室 / 发布日 / 受众',
    fields: [
      { name: 'guideline_name', kind: 'str' },
      { name: 'department', kind: 'str' },
      { name: 'publish_date', kind: 'str' },
      { name: 'audience', kind: 'str' },
      { name: 'title', kind: 'str' }
    ]
  }
]

const groupedSchemaPresets = computed(() => {
  const order: SchemaPresetGroup[] = ['narrative', 'legal', 'knowledge', 'ops']
  return order.map(id => ({
    id,
    label: SCHEMA_PRESET_GROUP_LABELS[id],
    presets: SCHEMA_PRESETS.filter(preset => preset.group === id)
  }))
})

const RESERVED_SCHEMA_NAMES = new Set([
  'id', 'vector', 'content', 'metadata', 'embedding_id',
  'word_count', 'token_count', 'dimension', 'ref_chunk_id',
  'chunk_level', 'parent_id', 'sparse_vector'
])

const activePresetId = ref<SchemaPresetId | null>(null)

const resolvePresetFieldType = (kind: SchemaKind): string => {
  const dbName = props.vectorDb?.vector_db_name?.toLowerCase() || ''
  if (kind === 'int') {
    if (dbName.includes('milvus')) return 'int64'
    if (dbName.includes('dashvector')) return 'int'
    return 'integer'
  }
  if (dbName.includes('milvus')) return 'varchar'
  if (dbName.includes('dashvector')) return 'str'
  return 'string'
}

const applySchemaPreset = (presetId: SchemaPresetId) => {
  const preset = SCHEMA_PRESETS.find(item => item.id === presetId)
  if (!preset) return

  activePresetId.value = presetId
  formData.schema_fields.splice(0, formData.schema_fields.length)

  const reserved = new Set(RESERVED_SCHEMA_NAMES)
  autoInjectedFields.value.forEach(field => reserved.add(field.name))

  for (const item of preset.fields) {
    if (reserved.has(item.name)) continue
    formData.schema_fields.push({
      name: item.name,
      type: resolvePresetFieldType(item.kind),
      label: SCHEMA_FIELD_LABELS[item.name] || item.name
    })
  }

  toast.success(`已切换为「${preset.label}」，字段已替换为该类型预设`)
}

const syncFieldLabel = (field: { name: string; label: string }) => {
  const known = SCHEMA_FIELD_LABELS[field.name.trim()]
  if (known && !field.label.trim()) {
    field.label = known
  }
}

// 创建集合
const handleCreate = async () => {
  creating.value = true
  try {
    const data: CollectionCreate & Record<string, any> = {
      name: formData.name,
      description: formData.description || undefined,
      dimension: formData.dimension || 0,
      metric_type: formData.metric_type || 'COSINE',
      vector_type: formData.vector_type,
      parameters: { ...formData.parameters },
      schema_fields: [...formData.schema_fields],
      enable_hybrid_search: enableHybridSearch.value,
      enable_parent_child: enableParentChild.value
    }

    // DashVector 高级参数（顶层透传）
    if (isDashVector.value) {
      if (dashDtype.value) data.dtype = dashDtype.value
      if (dashQuantize.value) data.quantize_type = dashQuantize.value
      if (dashTimeout.value !== null && dashTimeout.value !== undefined && !Number.isNaN(dashTimeout.value)) {
        data.timeout = dashTimeout.value
      }
    }

    const res = await createCollection(
      props.vectorDb.provider,
      props.vectorDb.vector_db_name,
      data
    )

    if (res.success) {
      toast.success('集合创建成功')
      emit('created')
      emit('close')
    } else {
      toast.error(res.message || '集合创建失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '集合创建失败')
  } finally {
    creating.value = false
  }
}
</script>
