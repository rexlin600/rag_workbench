<template>
  <div class="flex flex-col h-full">
    <PageHead title="向量数据库" subtitle="注册与管理向量数据库实例，默认内置 PostgreSQL（本服务数据库）">
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="load"
            :disabled="loading"
            class="btn"
          >
            <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loading }" />
            {{ loading ? '刷新中...' : '刷新' }}
          </button>
          <button
            @click="openCreate"
            class="btn btn-primary"
          >
            <Plus class="h-4 w-4" />
            新增数据库
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">数据库</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">部署方式</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">混合检索</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">描述</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">操作</th>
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
              <tr v-else-if="items.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="7" class="h-24 px-4 text-center align-middle text-sm text-gray-500">暂无数据</td>
              </tr>
              <tr
                v-else
                v-for="item in items"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex items-center gap-2">
                    <span class="font-medium text-gray-900">{{ item.vector_db_display_name }}</span>
                    <span v-if="isBuiltin(item)" class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200">DEFAULT</span>
                  </div>
                  <div class="text-xs text-gray-400 font-mono">{{ item.vector_db_name }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="text-gray-700">{{ item.provider_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono">{{ item.provider }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_local ? 'bg-blue-100 text-blue-800' : 'bg-purple-100 text-purple-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium whitespace-nowrap"
                  >
                    {{ item.is_local ? '本地' : '云端' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.hybrid_support === 'native' ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-gray-50 text-gray-500 border-gray-200'"
                    class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border whitespace-nowrap"
                  >
                    {{ item.hybrid_support === 'native' ? '原生混合' : '纯向量' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  <div class="truncate max-w-[240px]" :title="item.description || ''">{{ item.description || '-' }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.enable ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium whitespace-nowrap"
                  >
                    {{ item.enable ? '启用' : '禁用' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex items-center gap-2 whitespace-nowrap">
                    <button @click="openEdit(item)" class="text-blue-600 hover:text-blue-900 hover:underline text-sm font-medium">编辑</button>
                    <button @click="handleTestFromList(item)" class="text-indigo-600 hover:text-indigo-900 hover:underline text-sm font-medium">测试连接</button>
                    <button v-if="item.enable" @click="handleToggle(item)" class="text-orange-600 hover:text-orange-900 hover:underline text-sm font-medium">禁用</button>
                    <button v-else @click="handleToggle(item)" class="text-green-600 hover:text-green-900 hover:underline text-sm font-medium">启用</button>
                    <button
                      v-if="!isBuiltin(item)"
                      @click="confirmDelete(item)"
                      class="text-red-600 hover:text-red-900 hover:underline text-sm font-medium"
                    >删除</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 新增/编辑对话框：左右两栏（左基础信息、右连接配置） -->
    <div v-if="showDrawer" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-5xl max-h-[92vh] flex flex-col" @click.stop>
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
          <h3 class="text-lg font-semibold text-gray-900">{{ editing ? '编辑' : '添加' }}向量数据库</h3>
          <button @click="closeDrawer" type="button" class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="flex-1 overflow-y-auto px-6 py-5 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSave">
            <div class="grid grid-cols-2 gap-5 items-start">
              <!-- 左栏：基础信息 -->
              <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50 space-y-3">
                <h4 class="text-sm font-semibold text-gray-700">基础信息</h4>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">引擎类型 <span class="text-red-500">*</span></label>
                  <ProviderSelect
                    v-if="!legacyMode"
                    v-model="form.type"
                    :options="typeOptions"
                    @update:model-value="onTypeChange"
                  />
                  <input v-else v-model="form.provider" disabled class="w-full px-2.5 py-2 border border-gray-200 rounded-lg bg-gray-100 text-xs font-mono text-gray-500" />
                  <div v-if="selectedType" class="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-gray-500">
                    <span>{{ selectedType.description }}</span>
                    <span
                      v-if="selectedType.runtime_ready"
                      class="inline-flex items-center px-1.5 py-0.5 rounded border border-emerald-200 bg-emerald-50 text-emerald-700"
                    >检索引擎已适配</span>
                    <span
                      v-else
                      class="inline-flex items-center px-1.5 py-0.5 rounded border border-amber-200 bg-amber-50 text-amber-700"
                    >检索引擎适配中，当前可注册与测试连接</span>
                  </div>
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">显示名称 <span class="text-red-500">*</span></label>
                  <input v-model="form.vector_db_display_name" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" placeholder="选择引擎类型后自动带出" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">描述</label>
                  <textarea v-model="form.description" rows="3" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs resize-none bg-white transition-all"></textarea>
                </div>
                <div class="grid grid-cols-2 gap-3">
                  <div class="flex items-end pb-1">
                    <label class="flex items-center gap-2 cursor-pointer">
                      <input v-model="form.is_local" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                      <span class="text-xs text-gray-700">本地部署</span>
                    </label>
                  </div>
                  <div class="flex items-end pb-1">
                    <label class="flex items-center gap-2 cursor-pointer">
                      <input v-model="form.hybrid_support" true-value="native" false-value="none" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                      <span class="text-xs text-gray-700">原生混合检索（BM25 + 向量 RRF）</span>
                    </label>
                  </div>
                </div>
              </div>

              <!-- 右栏：连接配置 + 测试 -->
              <div class="space-y-3">
                <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50 space-y-3">
                  <div class="flex items-center justify-between">
                    <h4 class="text-sm font-semibold text-gray-700">连接配置</h4>
                    <button
                      type="button"
                      :disabled="testing"
                      @click="handleTestConnection"
                      class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-300 bg-white text-xs font-medium text-indigo-700 hover:bg-indigo-50 transition-colors disabled:opacity-50"
                    >
                      <Loader2 v-if="testing" class="h-3.5 w-3.5 animate-spin" />
                      {{ testing ? '测试中...' : '测试连接' }}
                    </button>
                  </div>
                  <p
                    v-if="testResult"
                    class="rounded-lg px-3 py-2 text-xs border"
                    :class="testResult.ok ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-red-50 border-red-200 text-red-600'"
                  >{{ testResult.message }}</p>
                  <p v-if="selectedType?.use_default_connection" class="rounded-lg px-3 py-2 text-xs bg-blue-50 border border-blue-200 text-blue-700">
                    内置默认库：主机留空即继承本服务数据库连接（DATABASE_URL），无需填写。
                  </p>

                  <div v-if="!legacyMode" class="space-y-3">
                    <div v-for="field in allFields" :key="field.name">
                      <label class="block text-xs font-medium text-gray-600 mb-1">
                        {{ field.name }}
                        <span v-if="field.required" class="text-red-500">*</span>
                        <span class="text-gray-400 font-normal">（{{ field.description || field.type }}）</span>
                      </label>
                      <!-- boolean -->
                      <label v-if="field.type === 'boolean'" class="flex items-center gap-2 cursor-pointer">
                        <input
                          v-model="fieldValues[field.name]"
                          type="checkbox"
                          class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded"
                        />
                        <span class="text-xs text-gray-600">启用</span>
                      </label>
                      <!-- enum select -->
                      <select
                        v-else-if="field.enum?.length"
                        v-model="fieldValues[field.name]"
                        class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all"
                      >
                        <option v-for="opt in field.enum" :key="opt" :value="opt">{{ opt }}</option>
                      </select>
                      <!-- number / password / string -->
                      <input
                        v-else
                        v-model="fieldValues[field.name]"
                        :type="field.sensitive ? 'password' : (field.type === 'number' ? 'number' : 'text')"
                        :min="field.min"
                        :max="field.max"
                        class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all font-mono"
                      />
                    </div>
                    <p v-if="!allFields.length" class="text-xs text-gray-400">该类型无额外连接参数</p>
                  </div>

                  <!-- 历史自定义配置：保留 JSON 编辑 -->
                  <div v-else class="space-y-2">
                    <p class="text-xs text-amber-600">该配置来自历史版本（类型不在当前目录中），仅支持以 JSON 维护参数。</p>
                    <textarea
                      v-model="form.parametersStr"
                      rows="8"
                      spellcheck="false"
                      class="w-full px-2.5 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs font-mono bg-white transition-all resize-y"
                      :class="paramsError ? 'border-red-400' : 'border-gray-300'"
                    ></textarea>
                    <p v-if="paramsError" class="text-xs text-red-500">{{ paramsError }}</p>
                  </div>
                </div>
              </div>
            </div>

            <div class="flex justify-end gap-3 pt-4 mt-4 border-t border-gray-200">
              <button @click="closeDrawer" type="button" class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9">取消</button>
              <button type="submit" :disabled="saving" class="btn">
                {{ saving ? '保存中...' : '保存' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <div v-if="showDelete" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-auto p-6" @click.stop>
        <h3 class="text-xl font-semibold text-gray-900 mb-4">确认删除</h3>
        <p class="text-gray-600 mb-6">确定要删除向量数据库 "{{ deleteTarget?.vector_db_display_name }}" 吗？此操作不可撤销。</p>
        <div class="flex justify-end gap-3">
          <button @click="showDelete = false" type="button" class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9">取消</button>
          <button @click="handleDelete" type="button" :disabled="deleting" class="inline-flex items-center justify-center rounded-xl bg-red-600 px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed h-9">
            {{ deleting ? '删除中...' : '确认删除' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, reactive, onMounted } from 'vue'
import { Plus, RefreshCw, X, Loader2 } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import ProviderSelect, { type ProviderOption } from '@/components/ai-config/ProviderSelect.vue'
import { useToast } from '@/composables/useToast'
import {
  getVectorDatabases,
  createVectorDatabase,
  updateVectorDatabase,
  enableVectorDatabase,
  disableVectorDatabase,
  deleteVectorDatabase,
  getVectorStoreTypes,
  testVectorStoreConnection,
  type VectorDatabase,
  type VectorStoreTypeInfo,
  type VectorStoreFieldInfo,
} from '@/services/ai-config/vectorDatabaseApi'
import { createLogger } from '@/utils/logger'

const logger = createLogger('VectorConfigManage')

const toast = useToast()
const loading = ref(true)
const items = ref<VectorDatabase[]>([])
const showDrawer = ref(false)
const editing = ref<VectorDatabase | null>(null)
const saving = ref(false)
const showDelete = ref(false)
const deleteTarget = ref<VectorDatabase | null>(null)
const deleting = ref(false)

// ---- 类型目录 ----
const types = ref<VectorStoreTypeInfo[]>([])
const testing = ref(false)
const testResult = ref<{ ok: boolean; message: string } | null>(null)
const paramsError = ref('')

const defaultForm = () => ({
  type: '',
  provider: '',
  provider_display_name: '',
  vector_db_name: '',
  vector_db_display_name: '',
  description: '',
  parametersStr: '[]',
  is_local: false,
  hybrid_support: 'none' as 'native' | 'none',
})
const form = ref(defaultForm())
const fieldValues = reactive<Record<string, unknown>>({})

const typeOptions = computed<ProviderOption[]>(() =>
  // 内置 PostgreSQL 随服务自动注册，不在「新增」清单中重复提供
  types.value
    .filter((t) => !t.builtin)
    .map((t) => ({
      value: t.type,
      label: t.display_name,
      typesLabel: t.runtime_ready ? '已适配' : '待适配',
    })),
)

const selectedType = computed(() => types.value.find((t) => t.type === form.value.type) || null)

/** 历史自定义配置（对不上类型目录）→ 退化为 JSON 编辑 */
const legacyMode = computed(() => !!editing.value && !typeInfoOf(editing.value))

const allFields = computed<VectorStoreFieldInfo[]>(() => {
  const t = selectedType.value
  if (!t) return []
  return [...(t.connection_fields || []), ...(t.index_fields || [])]
})

function isBuiltin(item: VectorDatabase): boolean {
  return item.provider.toLowerCase() === 'postgresql' && item.vector_db_name.toLowerCase() === 'postgresql'
}

function typeInfoOf(item: VectorDatabase): VectorStoreTypeInfo | null {
  const byProvider = types.value.find((t) => t.type === item.provider.toLowerCase())
  if (byProvider) return byProvider
  // 历史行（如 Alibaba/DashVector）：按 vector_db_name 对齐类型目录，
  // 使其也能用动态表单编辑
  return types.value.find((t) => t.display_name.toLowerCase() === item.vector_db_name.toLowerCase()) || null
}

function handleTestFromList(item: VectorDatabase) {
  const info = typeInfoOf(item)
  const params: Record<string, unknown> = {}
  for (const p of item.parameters || []) {
    if (p && typeof p.name === 'string' && p.value !== undefined && p.value !== '') params[p.name] = p.value
  }
  testing.value = true
  testResult.value = null
  testVectorStoreConnection(info?.type || item.provider.toLowerCase(), params)
    .then((r) => {
      testResult.value = r
      if (r.ok) toast.success(r.message)
      else toast.error(r.message)
    })
    .catch(() => toast.error('连接测试请求失败'))
    .finally(() => (testing.value = false))
}

/** 由字段 schema 生成默认值表 */
function resetFieldValues(type: VectorStoreTypeInfo, existing?: Array<Record<string, unknown>>) {
  Object.keys(fieldValues).forEach((k) => delete fieldValues[k])
  const existingByName: Record<string, unknown> = {}
  for (const p of existing || []) {
    if (p && typeof p.name === 'string') existingByName[p.name] = p.value
  }
  for (const f of [...(type.connection_fields || []), ...(type.index_fields || [])]) {
    if (existingByName[f.name] !== undefined && existingByName[f.name] !== '') {
      fieldValues[f.name] = existingByName[f.name]
    } else {
      fieldValues[f.name] = f.default ?? (f.type === 'boolean' ? false : '')
    }
  }
}

/** 字段值 → parameters 列表（后端按 name/value/default 读取） */
function buildParameters(): Array<Record<string, unknown>> {
  return allFields.value
    .filter((f) => fieldValues[f.name] !== '' && fieldValues[f.name] !== undefined)
    .map((f) => ({ name: f.name, value: fieldValues[f.name], type: f.type, label: f.description || f.name }))
}

const load = async () => {
  loading.value = true
  try {
    const [res, typeList] = await Promise.all([getVectorDatabases(1, 100), getVectorStoreTypes()])
    types.value = typeList
    if (res.data && Array.isArray(res.data.items)) {
      items.value = res.data.items
    } else if (Array.isArray(res.data)) {
      items.value = res.data
    } else {
      items.value = []
    }
  } catch (e) {
    logger.error('Vector load failed:', e)
    toast.error('加载失败')
  } finally {
    loading.value = false
  }
}

const openCreate = () => {
  editing.value = null
  form.value = defaultForm()
  Object.keys(fieldValues).forEach((k) => delete fieldValues[k])
  testResult.value = null
  showDrawer.value = true
}

const openEdit = (item: VectorDatabase) => {
  editing.value = item
  testResult.value = null
  const type = typeInfoOf(item)
  if (type) {
    form.value = {
      ...defaultForm(),
      type: type.type,
      provider: item.provider,
      provider_display_name: item.provider_display_name,
      vector_db_name: item.vector_db_name,
      vector_db_display_name: item.vector_db_display_name,
      description: item.description || '',
      is_local: item.is_local,
      hybrid_support: item.hybrid_support ?? 'none',
    }
    resetFieldValues(type, item.parameters || [])
  } else {
    form.value = {
      ...defaultForm(),
      provider: item.provider,
      provider_display_name: item.provider_display_name,
      vector_db_name: item.vector_db_name,
      vector_db_display_name: item.vector_db_display_name,
      description: item.description || '',
      parametersStr: JSON.stringify(item.parameters || [], null, 2),
      is_local: item.is_local,
      hybrid_support: item.hybrid_support ?? 'none',
    }
  }
  showDrawer.value = true
}
const closeDrawer = () => { showDrawer.value = false; editing.value = null }

/** 切换引擎类型：清空上一类型的连接配置，带入新类型默认值 */
function onTypeChange(type: string) {
  const info = types.value.find((t) => t.type === type)
  if (!info) return
  form.value.provider = info.type
  form.value.provider_display_name = info.display_name
  form.value.vector_db_name = info.display_name
  form.value.vector_db_display_name = info.display_name
  form.value.description = info.description || ''
  // 自托管引擎默认本地部署；托管云服务（腾讯 VectorDB）默认云端
  form.value.is_local = info.type !== 'tencent_vectordb'
  resetFieldValues(info)
  testResult.value = null
}

async function handleTestConnection() {
  if (!selectedType.value) { toast.error('请先选择引擎类型'); return }
  testing.value = true
  testResult.value = null
  try {
    const params: Record<string, unknown> = {}
    for (const f of allFields.value) params[f.name] = fieldValues[f.name]
    testResult.value = await testVectorStoreConnection(selectedType.value.type, params)
  } catch {
    testResult.value = { ok: false, message: '连接测试请求失败' }
  } finally {
    testing.value = false
  }
}

const handleToggle = async (item: VectorDatabase) => {
  try {
    if (item.enable) { await disableVectorDatabase(item.provider, item.vector_db_name) }
    else { await enableVectorDatabase(item.provider, item.vector_db_name) }
    await load()
  } catch { toast.error('操作失败') }
}

const handleSave = async () => {
  if (!form.value.vector_db_display_name) { toast.error('请填写显示名称'); return }
  saving.value = true
  try {
    let payload: Record<string, unknown>
    if (legacyMode.value) {
      let params: unknown
      try { params = JSON.parse(form.value.parametersStr || '[]') } catch { toast.error('参数 JSON 格式不正确'); saving.value = false; return }
      payload = { ...form.value, parameters: params }
      delete payload.parametersStr
      delete payload.type
    } else {
      if (!form.value.type) { toast.error('请选择引擎类型'); saving.value = false; return }
      payload = {
        provider: form.value.provider,
        provider_display_name: form.value.provider_display_name,
        vector_db_name: form.value.vector_db_name,
        vector_db_display_name: form.value.vector_db_display_name,
        description: form.value.description,
        parameters: buildParameters(),
        is_local: form.value.is_local,
        enable: true,
        hybrid_support: form.value.hybrid_support,
      }
    }

    if (editing.value) {
      await updateVectorDatabase(editing.value.provider, editing.value.vector_db_name, payload)
    } else {
      await createVectorDatabase(payload)
    }
    toast.success(editing.value ? '已更新' : '已创建'); closeDrawer(); await load()
  } catch (e: any) { toast.error(e?.response?.data?.detail || '保存失败') }
  finally { saving.value = false }
}

const confirmDelete = (item: VectorDatabase) => { deleteTarget.value = item; showDelete.value = true }
const handleDelete = async () => {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await deleteVectorDatabase(deleteTarget.value.provider, deleteTarget.value.vector_db_name)
    showDelete.value = false
    toast.success('已删除')
    await load()
  } catch (e: any) { toast.error(e?.response?.data?.detail || '删除失败') }
  finally { deleting.value = false }
}

onMounted(load)
</script>
