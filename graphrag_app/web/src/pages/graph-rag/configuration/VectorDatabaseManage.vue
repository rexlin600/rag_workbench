<template>
  <div class="flex flex-col h-full">
    <PageHead title="Vector 配置" subtitle="管理向量数据库提供商及其连接参数">
      <template #meta>
        <button
          @click="openCreate"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-all"
        >
          <Plus class="h-4 w-4" />
          新增配置
        </button>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">供应商</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">数据库</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">部署类型</th>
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
                  <div class="font-medium text-gray-900">{{ item.provider_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono">{{ item.provider }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="font-medium text-gray-900">{{ item.vector_db_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono">{{ item.vector_db_name }}</div>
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
                    :class="item.hybrid_support === 'native' ? 'bg-emerald-100 text-emerald-800' : 'bg-gray-100 text-gray-500'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                    :title="item.hybrid_support === 'native' ? '支持 BM25 + 向量 RRF 混合检索' : '仅支持纯向量检索'"
                  >
                    {{ item.hybrid_support === 'native' ? '✓ 混合检索' : '仅向量' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 max-w-[200px]">
                  <div class="truncate">{{ item.description || '-' }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex items-center gap-2">
                    <span
                      :class="item.enable ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                      class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                    >
                      {{ item.enable ? '启用' : '禁用' }}
                    </span>
                    <span v-if="Array.isArray(item.parameters) && item.parameters.length > 0"
                      class="inline-flex items-center px-1.5 py-0.5 rounded text-xs bg-amber-50 text-amber-700 border border-amber-200 font-mono"
                      :title="(item.parameters as any[]).map((p: any) => p.name || p.label).join(', ')"
                    >
                      {{ (item.parameters as any[]).length }} 个参数
                    </span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openEdit(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      编辑
                    </button>
                    <button
                      @click="confirmDelete(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      删除
                    </button>
                    <button
                      v-if="item.enable"
                      @click="handleToggle(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-orange-600 hover:text-orange-900 hover:underline h-9 px-3"
                    >
                      禁用
                    </button>
                    <button
                      v-else
                      @click="handleToggle(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-green-600 hover:text-green-900 hover:underline h-9 px-3"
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
    </div>

    <!-- 新增/编辑对话框 -->
    <div
      v-if="showDrawer"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div
        class="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col"
        @click.stop
      >
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
          <h3 class="text-lg font-semibold text-gray-900">{{ editing ? '编辑' : '新增' }} 向量数据库配置</h3>
          <button @click="closeDrawer" type="button" class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="flex-1 overflow-y-auto px-6 py-5 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSave" class="space-y-4">
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="space-y-4">
                <div class="grid grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">供应商标识 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all" />
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">供应商显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider_display_name" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all" />
                  </div>
                </div>
                <div class="grid grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">数据库名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.vector_db_name" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all font-mono" />
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">数据库显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.vector_db_display_name" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all" />
                  </div>
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">描述</label>
                  <textarea v-model="form.description" rows="2" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white transition-all"></textarea>
                </div>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="form.is_local" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                  <span class="text-sm text-gray-700">本地数据库</span>
                </label>
              </div>
            </div>

            <!-- 混合检索能力配置 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">混合检索能力</h4>
              <div class="space-y-3">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">BM25 混合检索支持级别</label>
                  <select
                    v-model="form.hybrid_support"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all"
                  >
                    <option value="none">不支持混合检索（纯向量检索）</option>
                    <option value="native">原生支持（BM25 + 向量 RRF 融合）</option>
                  </select>
                </div>
                <!-- 提示信息 -->
                <div v-if="form.hybrid_support === 'native'" class="rounded-lg p-3 text-xs" :class="hybridHint.cls">
                  <p class="font-medium mb-1">{{ hybridHint.title }}</p>
                  <p>{{ hybridHint.detail }}</p>
                </div>
                <div v-else class="rounded-lg p-3 bg-gray-50 border border-gray-200 text-xs text-gray-500">
                  当前配置为仅向量检索模式，启用混合检索可提升关键词相关性召回效果。
                </div>
              </div>
            </div>

            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <div class="flex items-center justify-between mb-2">
                <h4 class="text-sm font-semibold text-gray-700">连接参数 <span class="text-xs font-normal text-gray-400">（JSON 数组，定义该数据库所需的连接字段）</span></h4>
                <div class="flex gap-1.5">
                  <button type="button" @click="formatParams" class="px-2 py-0.5 text-xs rounded border border-gray-200 bg-white text-gray-600 hover:bg-blue-50 hover:border-blue-300 hover:text-blue-700 transition-colors">格式化</button>
                  <button type="button" @click="validateParams" class="px-2 py-0.5 text-xs rounded border border-gray-200 bg-white text-gray-600 hover:bg-green-50 hover:border-green-300 hover:text-green-700 transition-colors">验证</button>
                  <button type="button" @click="form.parametersStr = '[]'" class="px-2 py-0.5 text-xs rounded border border-gray-200 bg-white text-gray-600 hover:bg-gray-100 transition-colors">清空</button>
                </div>
              </div>
              <p v-if="paramsError" class="mb-2 text-xs text-red-500">{{ paramsError }}</p>
              <p v-else-if="paramsValid" class="mb-2 text-xs text-green-600">✓ JSON 格式正确</p>
              <textarea
                v-model="form.parametersStr"
                rows="10"
                spellcheck="false"
                class="w-full px-3 py-2.5 border rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs font-mono bg-white transition-all resize-y"
                :class="paramsError ? 'border-red-400' : 'border-gray-300'"
                placeholder='[]'
                @input="paramsError = ''; paramsValid = false"
              ></textarea>
              <p class="mt-2 text-xs text-gray-400">
                每个元素格式：<code class="font-mono">{"name": "api_key", "type": "string", "label": "API Key", "default": "", "required": true}</code>
              </p>
            </div>

            <div class="flex justify-end gap-3 pt-4 border-t border-gray-200">
              <button @click="closeDrawer" type="button" class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9">取消</button>
              <button type="submit" :disabled="saving" class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all disabled:opacity-50 disabled:cursor-not-allowed h-9">
                {{ saving ? '保存中...' : '保存' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <div v-if="showDelete" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-xl w-full max-md mx-auto p-6" @click.stop>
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
import { ref, computed, onMounted } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import { useToast } from '@/composables/useToast'
import {
  getVectorDatabases,
  createVectorDatabase,
  updateVectorDatabase,
  enableVectorDatabase,
  disableVectorDatabase,
  type VectorDatabase
} from '@/services/configuration/vectorDatabaseApi'

const toast = useToast()
const loading = ref(true)
const items = ref<VectorDatabase[]>([])
const showDrawer = ref(false)
const editing = ref<VectorDatabase | null>(null)
const saving = ref(false)
const showDelete = ref(false)
const deleteTarget = ref<VectorDatabase | null>(null)
const deleting = ref(false)

const defaultForm = () => ({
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

/** 根据当前 provider + hybrid_support 选择返回对应提示 */
const hybridHint = computed(() => {
  const p = form.value.provider.toLowerCase()
  if (p.includes('zilliz') || p.includes('milvus')) {
    return {
      cls: 'bg-emerald-50 border border-emerald-200 text-emerald-700',
      title: '✓ Milvus 原生混合检索',
      detail: '需要 Milvus 2.5+ 且 Collection 在 doc_studio 入库时已创建 SPARSE_FLOAT_VECTOR 稀疏向量字段。BM25 由 Milvus 内置分词器处理，无需额外模型。',
    }
  } else if (p.includes('alibaba') || p.includes('dashvector')) {
    return {
      cls: 'bg-emerald-50 border border-emerald-200 text-emerald-700',
      title: '✓ DashVector 混合检索',
      detail: '需要 Collection 创建时 metric=dotproduct，且 doc_studio 入库时已使用 hash 词槽映射写入 sparse_vector 字段。',
    }
  } else if (p.includes('chroma')) {
    return {
      cls: 'bg-amber-50 border border-amber-200 text-amber-700',
      title: '⚠ Chroma 混合检索（实验性）',
      detail: '需要 chromadb 0.6+ 并在 Collection schema 中配置 SparseVectorIndexConfig。API 较新，生产稳定性待验证，建议谨慎启用。',
    }
  } else {
    return {
      cls: 'bg-blue-50 border border-blue-200 text-blue-700',
      title: '混合检索已启用',
      detail: '请确认该向量数据库已支持稀疏向量字段，且入库时已同步写入 BM25 稀疏向量。',
    }
  }
})
const paramsError = ref('')
const paramsValid = ref(false)

const formatParams = () => {
  try {
    const parsed = JSON.parse(form.value.parametersStr || '[]')
    form.value.parametersStr = JSON.stringify(parsed, null, 2)
    paramsError.value = ''
    paramsValid.value = true
  } catch (e: any) {
    paramsError.value = `格式化失败：${e.message}`
    paramsValid.value = false
  }
}

const validateParams = () => {
  try {
    const parsed = JSON.parse(form.value.parametersStr || '[]')
    if (!Array.isArray(parsed)) { paramsError.value = '必须是 JSON 数组'; paramsValid.value = false; return }
    paramsError.value = ''
    paramsValid.value = true
  } catch (e: any) {
    paramsError.value = `JSON 解析错误：${e.message}`
    paramsValid.value = false
  }
}

const load = async () => {
  loading.value = true
  try { 
    const res = await getVectorDatabases(1, 100); 
    // 健壮性处理：支持 res.data, res.data.items, 或直接 res 包含 items
    if (res.data && Array.isArray(res.data.items)) {
      items.value = res.data.items;
    } else if (Array.isArray(res.data)) {
      items.value = res.data;
    } else {
      items.value = [];
    }
  }
  catch (e) { 
    console.error('Vector load failed:', e);
    toast.error('加载失败'); 
  }
  finally { loading.value = false }
}

const openCreate = () => { editing.value = null; form.value = defaultForm(); showDrawer.value = true }
const openEdit = (item: VectorDatabase) => {
  editing.value = item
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
  showDrawer.value = true
}
const closeDrawer = () => { showDrawer.value = false; editing.value = null }

const handleToggle = async (item: VectorDatabase) => {
  try { 
    if (item.enable) { await disableVectorDatabase(item.provider, item.vector_db_name) }
    else { await enableVectorDatabase(item.provider, item.vector_db_name) }
    await load() 
  }
  catch { toast.error('操作失败') }
}

const handleSave = async () => {
  if (!form.value.provider || !form.value.vector_db_name) { toast.error('请填写必填字段'); return }
  saving.value = true
  try {
    let params = []
    try { params = JSON.parse(form.value.parametersStr) } catch { toast.error('参数 JSON 格式不正确'); saving.value = false; return }
    
    const payload: any = { ...form.value, parameters: params }
    delete payload.parametersStr
    
    if (editing.value) { 
      await updateVectorDatabase(editing.value.provider, editing.value.vector_db_name, payload) 
    }
    else { 
      await createVectorDatabase(payload) 
    }
    toast.success(editing.value ? '已更新' : '已创建'); closeDrawer(); await load()
  } catch (e: any) { toast.error(e?.response?.data?.detail || '保存失败') }
  finally { saving.value = false }
}

const confirmDelete = (item: VectorDatabase) => { deleteTarget.value = item; showDelete.value = true }
const handleDelete = async () => {
  toast.warning('后端暂未提供删除向量数据库 API')
  showDelete.value = false
}

onMounted(load)
</script>
