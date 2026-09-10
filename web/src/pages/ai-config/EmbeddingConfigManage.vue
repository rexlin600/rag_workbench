<template>
  <div class="flex flex-col h-full">
    <PageHead title="嵌入模型" subtitle="管理嵌入模型提供商、维度及调用参数">
      <template #meta>
        <button
          @click="openCreate"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors"
        >
          <Plus class="h-4 w-4" />
          新增模型
        </button>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full min-w-[1280px] table-fixed border-collapse">
            <colgroup>
              <col style="width: 11%" />
              <col style="width: 15%" />
              <col style="width: 7%" />
              <col style="width: 36%" />
              <col style="width: 15%" />
              <col style="width: 6%" />
              <col style="width: 10%" />
            </colgroup>
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">供应商</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">模型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">维度</th>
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
                  <div class="font-medium text-gray-900 truncate">{{ item.provider_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono truncate">{{ item.provider }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="font-medium text-gray-900 truncate">{{ item.model_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono truncate">{{ item.model_name }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_local ? 'bg-blue-100 text-blue-800' : 'bg-purple-100 text-purple-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium whitespace-nowrap"
                  >
                    {{ item.is_local ? '本地' : '云端' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle">
                  <div class="flex flex-nowrap gap-1">
                    <span
                      v-for="d in (item.dimensions || [])"
                      :key="d"
                      class="inline-flex shrink-0 items-center px-1.5 py-0.5 rounded text-xs font-mono bg-indigo-50 text-indigo-700 border border-indigo-200"
                    >
                      {{ d }}
                    </span>
                    <span v-if="!item.dimensions?.length" class="text-xs text-gray-400">-</span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  <div class="truncate" :title="item.description || ''">{{ item.description || '-' }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_enabled ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium whitespace-nowrap"
                  >
                    {{ item.is_enabled ? '启用' : '禁用' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex items-center gap-2 whitespace-nowrap">
                    <button @click="openEdit(item)" class="text-blue-600 hover:text-blue-900 hover:underline text-sm font-medium">编辑</button>
                    <button @click="confirmDelete(item)" class="text-red-600 hover:text-red-900 hover:underline text-sm font-medium">删除</button>
                    <button v-if="item.is_enabled" @click="handleToggle(item)" class="text-orange-600 hover:text-orange-900 hover:underline text-sm font-medium">禁用</button>
                    <button v-else @click="handleToggle(item)" class="text-green-600 hover:text-green-900 hover:underline text-sm font-medium">启用</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 新增/编辑对话框 -->
    <div v-if="showDrawer" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-xl max-h-[90vh] flex flex-col" @click.stop>
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
          <h3 class="text-lg font-semibold text-gray-900">{{ editing ? '编辑' : '新增' }}嵌入模型</h3>
          <button @click="closeDrawer" type="button" class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单 -->
        <div class="flex-1 overflow-y-auto px-6 py-5 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSave" class="space-y-4">
            <!-- 基础信息 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="space-y-3">
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="label-sm">供应商标识 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider" class="input-sm" placeholder="如 Alibaba" />
                  </div>
                  <div>
                    <label class="label-sm">供应商显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider_display_name" class="input-sm" placeholder="如 阿里云" />
                  </div>
                </div>
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="label-sm">模型名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.model_name" class="input-sm font-mono" placeholder="如 text-embedding-v4" />
                  </div>
                  <div>
                    <label class="label-sm">模型显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.model_display_name" class="input-sm" placeholder="如 text-embedding-v4" />
                  </div>
                </div>
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="label-sm">Base URL</label>
                    <input v-model="form.base_url" class="input-sm" placeholder="API 端点" />
                  </div>
                  <div>
                    <label class="label-sm">API Key 环境变量 <span class="text-gray-400 font-normal">（可选）</span></label>
                    <input v-model="form.api_key_env" class="input-sm font-mono" placeholder="留空按供应商自动识别" />
                  </div>
                </div>
                <div>
                  <label class="label-sm">描述</label>
                  <textarea v-model="form.description" rows="2" class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white transition-all"></textarea>
                </div>
              </div>
            </div>

            <!-- 模型参数 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">模型参数</h4>
              <div class="space-y-3">

                <!-- 维度 Tag-Input -->
                <div>
                  <div class="flex items-center justify-between mb-1">
                    <label class="label-sm">支持的向量维度</label>
                    <div class="flex gap-1">
                      <button type="button" @click="addPresetDims([1024, 2048, 1536, 768, 512, 256, 128, 64])" class="preset-chip">Qwen3 全系</button>
                      <button type="button" @click="addPresetDims([1024, 768, 512, 256, 128, 64])" class="preset-chip">text-v3</button>
                      <button type="button" @click="addPresetDims([1024])" class="preset-chip">BGE</button>
                      <button type="button" @click="form.dimensions = []" class="preset-chip">清空</button>
                    </div>
                  </div>
                  <!-- Tag 容器：点击内部空白也能聚焦输入框 -->
                  <div
                    class="flex flex-wrap gap-1.5 items-center min-h-[42px] px-2.5 py-2 border border-gray-300 rounded-lg bg-white focus-within:ring-2 focus-within:ring-blue-500 focus-within:border-blue-400 cursor-text transition-all"
                    @click="focusDimInput"
                  >
                    <span
                      v-for="(d, idx) in form.dimensions"
                      :key="idx"
                      class="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 text-xs font-mono border border-indigo-200 select-none"
                    >
                      {{ d }}
                      <button
                        type="button"
                        @click.stop="removeDim(idx)"
                        class="text-indigo-400 hover:text-red-500 leading-none font-bold transition-colors"
                      >×</button>
                    </span>
                    <input
                      ref="dimInputRef"
                      v-model="dimInput"
                      @keydown.enter.prevent="addDim"
                      @keydown.space.prevent="addDim"
                      @keydown="onDimKeydown"
                      @blur="addDim"
                      @paste.prevent="onDimPaste"
                      type="text"
                      inputmode="numeric"
                      placeholder="输入维度，Enter 添加"
                      class="flex-1 min-w-[120px] outline-none text-xs font-mono bg-transparent placeholder-gray-400"
                    />
                  </div>
                  <p class="mt-1 text-xs text-gray-400">输入数字后按 Enter / 空格 / 逗号添加；支持粘贴逗号分隔的多个值</p>
                </div>

                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="label-sm">最大输入长度（Tokens）</label>
                    <input v-model.number="form.max_input_length" type="number" class="input-sm" placeholder="如 8192" />
                  </div>
                  <div class="flex items-end pb-1">
                    <label class="flex items-center gap-2 cursor-pointer">
                      <input v-model="form.is_local" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                      <span class="text-sm text-gray-700">本地模型</span>
                    </label>
                  </div>
                </div>

              </div>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-3 pt-3 border-t border-gray-200">
              <button @click="closeDrawer" type="button" class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9">取消</button>
              <button type="submit" :disabled="saving" class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all disabled:opacity-50 disabled:cursor-not-allowed h-9">
                {{ saving ? '保存中...' : '保存' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- 删除确认 -->
    <div v-if="showDelete" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-auto p-6" @click.stop>
        <h3 class="text-xl font-semibold text-gray-900 mb-4">确认删除</h3>
        <p class="text-gray-600 mb-6">确定要删除嵌入模型 "{{ deleteTarget?.model_display_name }}" 吗？此操作不可撤销。</p>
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
import { ref, onMounted } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import { useToast } from '@/composables/useToast'
import { getEmbeddingModels, createEmbeddingModel, updateEmbeddingModel, deleteEmbeddingModel, type EmbeddingModel } from '@/services/ai-config/embeddingModelApi'

const toast = useToast()
const loading = ref(true)
const items = ref<EmbeddingModel[]>([])
const showDrawer = ref(false)
const editing = ref<EmbeddingModel | null>(null)
const saving = ref(false)
const showDelete = ref(false)
const deleteTarget = ref<EmbeddingModel | null>(null)
const deleting = ref(false)

// 维度 tag-input 状态
const dimInput = ref('')
const dimInputRef = ref<HTMLInputElement | null>(null)

const defaultForm = () => ({
  provider: '', provider_display_name: '', model_name: '', model_display_name: '',
  description: '', base_url: '', api_key_env: '',
  dimensions: [] as number[],
  max_input_length: null as number | null,
  is_local: false,
})
const form = ref(defaultForm())

const load = async () => {
  loading.value = true
  try { const res = await getEmbeddingModels(); items.value = res.data?.items ?? [] }
  catch { toast.error('加载失败') }
  finally { loading.value = false }
}

const openCreate = () => {
  editing.value = null
  form.value = defaultForm()
  dimInput.value = ''
  showDrawer.value = true
}
const openEdit = (item: EmbeddingModel) => {
  editing.value = item
  form.value = {
    ...defaultForm(),
    provider: item.provider,
    provider_display_name: item.provider_display_name,
    model_name: item.model_name,
    model_display_name: item.model_display_name,
    description: item.description || '',
    base_url: item.base_url || '',
    api_key_env: item.api_key_env || '',
    dimensions: [...(item.dimensions || [])],
    max_input_length: item.max_input_length,
    is_local: item.is_local,
  }
  dimInput.value = ''
  showDrawer.value = true
}
const closeDrawer = () => { showDrawer.value = false; editing.value = null }

// ---- 维度 tag-input 逻辑 ----
const focusDimInput = () => dimInputRef.value?.focus()

const parseDimValue = (raw: string): number | null => {
  const n = parseInt(raw.trim(), 10)
  return (!isNaN(n) && n > 0) ? n : null
}

const addDim = () => {
  const n = parseDimValue(dimInput.value)
  if (n !== null && !form.value.dimensions.includes(n)) {
    form.value.dimensions.push(n)
    form.value.dimensions.sort((a, b) => b - a)
  }
  dimInput.value = ''
}

const removeDim = (idx: number) => {
  form.value.dimensions.splice(idx, 1)
}

const onDimKeydown = (e: KeyboardEvent) => {
  if (e.key === ',' || e.key === ' ') {
    e.preventDefault()
    addDim()
  }
  // Backspace on empty input removes last tag
  if (e.key === 'Backspace' && dimInput.value === '' && form.value.dimensions.length > 0) {
    form.value.dimensions.pop()
  }
}

const onDimPaste = (e: ClipboardEvent) => {
  const text = e.clipboardData?.getData('text') || ''
  const nums = text.split(/[,，\s]+/).map(s => parseDimValue(s)).filter((n): n is number => n !== null)
  for (const n of nums) {
    if (!form.value.dimensions.includes(n)) form.value.dimensions.push(n)
  }
  form.value.dimensions.sort((a, b) => b - a)
  dimInput.value = ''
}

const addPresetDims = (presets: number[]) => {
  form.value.dimensions = [...new Set([...form.value.dimensions, ...presets])].sort((a, b) => b - a)
}

// ---- CRUD ----
const handleToggle = async (item: EmbeddingModel) => {
  try { await updateEmbeddingModel(item.id, { is_enabled: !item.is_enabled } as any); await load() }
  catch { toast.error('操作失败') }
}

const handleSave = async () => {
  if (!form.value.provider || !form.value.model_name) { toast.error('请填写必填字段'); return }
  // flush uncommitted dim input
  addDim()
  if (form.value.dimensions.length === 0) { toast.error('请至少添加一个维度'); return }
  saving.value = true
  try {
    const payload: any = { ...form.value }
    if (editing.value) { await updateEmbeddingModel(editing.value.id, payload) }
    else { await createEmbeddingModel(payload) }
    toast.success(editing.value ? '已更新' : '已创建')
    closeDrawer()
    await load()
  } catch (e: any) { toast.error(e?.response?.data?.detail || '保存失败') }
  finally { saving.value = false }
}

const confirmDelete = (item: EmbeddingModel) => { deleteTarget.value = item; showDelete.value = true }
const handleDelete = async () => {
  if (!deleteTarget.value) return
  deleting.value = true
  try { await deleteEmbeddingModel(deleteTarget.value.id); showDelete.value = false; deleteTarget.value = null; await load(); toast.success('已删除') }
  catch { toast.error('删除失败') }
  finally { deleting.value = false }
}

onMounted(load)
</script>

<style scoped>
.label-sm {
  @apply block text-xs font-medium text-gray-600 mb-1;
}
.input-sm {
  @apply w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all;
}
.preset-chip {
  @apply px-2 py-0.5 text-xs rounded border border-gray-200 bg-white text-gray-600 hover:bg-indigo-50 hover:border-indigo-300 hover:text-indigo-700 transition-colors cursor-pointer;
}
</style>
