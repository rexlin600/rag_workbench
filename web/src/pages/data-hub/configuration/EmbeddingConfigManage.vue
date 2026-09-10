<template>
  <div class="flex flex-col h-full">
    <PageHead title="Embedding 配置" subtitle="管理嵌入模型提供商、维度及输入限制">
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
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">模型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">部署类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">维度</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">最大输入</th>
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
                  <div class="font-medium text-gray-900">{{ item.model_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono">{{ item.model_name }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_local ? 'bg-blue-100 text-blue-800' : 'bg-purple-100 text-purple-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.is_local ? '本地' : '云端' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600 font-mono">
                  {{ (item.dimensions && item.dimensions.length) ? item.dimensions.join(', ') : '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600 font-mono">
                  {{ item.max_input_length ?? '-' }}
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
                      @click="openEdit(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      编辑
                    </button>
                    <button
                      v-if="item.is_enabled"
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
        class="bg-white rounded-2xl shadow-xl w-full max-w-lg max-h-[85vh] overflow-y-auto"
        @click.stop
      >
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
          <h3 class="text-lg font-semibold text-gray-900">{{ editing ? '编辑' : '新增' }} 嵌入模型配置</h3>
          <button @click="closeDrawer" type="button" class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="px-6 py-6 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSave" class="space-y-4">
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="space-y-4">
                <div class="grid grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">供应商标识 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider" :disabled="!!editing" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all font-mono disabled:bg-gray-100 disabled:text-gray-500" />
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">供应商显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider_display_name" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all" />
                  </div>
                </div>
                <div class="grid grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">模型名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.model_name" :disabled="!!editing" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all font-mono disabled:bg-gray-100 disabled:text-gray-500" />
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">模型显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.model_display_name" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all" />
                  </div>
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">描述</label>
                  <textarea v-model="form.description" rows="2" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white transition-all"></textarea>
                </div>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="form.is_local" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                  <span class="text-sm text-gray-700">本地模型</span>
                </label>
              </div>
            </div>

            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">模型参数</h4>
              <div class="space-y-4">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">向量维度 <span class="text-red-500">*</span></label>
                  <input v-model="form.dimensionsStr" placeholder="例如：1024 或 512, 1024, 1536" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm font-mono bg-white transition-all" />
                  <p class="mt-1 text-xs text-gray-400">支持多个维度，使用英文逗号分隔</p>
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">最大输入长度</label>
                  <input v-model.number="form.max_input_length" type="number" min="0" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm font-mono bg-white transition-all" />
                </div>
              </div>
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
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import { useToast } from '@/composables/useToast'
import {
  getEmbeddingModels,
  createEmbeddingModel,
  updateEmbeddingModel,
  enableEmbeddingModel,
  disableEmbeddingModel,
  type EmbeddingModel,
} from '@/services/ai-config/embeddingModelApi'
import { createLogger } from '@/utils/logger'

const logger = createLogger('EmbeddingConfigManage')

const toast = useToast()
const loading = ref(true)
const items = ref<EmbeddingModel[]>([])
const showDrawer = ref(false)
const editing = ref<EmbeddingModel | null>(null)
const saving = ref(false)

const defaultForm = () => ({
  provider: '',
  provider_display_name: '',
  model_name: '',
  model_display_name: '',
  description: '',
  dimensionsStr: '',
  max_input_length: null as number | null,
  is_local: false,
})
const form = ref(defaultForm())

const load = async () => {
  loading.value = true
  try {
    const res = await getEmbeddingModels(1, 100)
    if (res.data && Array.isArray(res.data.items)) {
      items.value = res.data.items
    } else if (Array.isArray((res as any).data)) {
      items.value = (res as any).data
    } else {
      items.value = []
    }
  } catch (e) {
    logger.error('Embedding load failed:', e)
    toast.error('加载失败')
  } finally {
    loading.value = false
  }
}

const openCreate = () => { editing.value = null; form.value = defaultForm(); showDrawer.value = true }
const openEdit = (item: EmbeddingModel) => {
  editing.value = item
  form.value = {
    ...defaultForm(),
    provider: item.provider,
    provider_display_name: item.provider_display_name,
    model_name: item.model_name,
    model_display_name: item.model_display_name,
    description: item.description || '',
    dimensionsStr: (item.dimensions || []).join(', '),
    max_input_length: item.max_input_length ?? null,
    is_local: item.is_local,
  }
  showDrawer.value = true
}
const closeDrawer = () => { showDrawer.value = false; editing.value = null }

const handleToggle = async (item: EmbeddingModel) => {
  try {
    if (item.is_enabled) { await disableEmbeddingModel(item.provider, item.model_name) }
    else { await enableEmbeddingModel(item.provider, item.model_name) }
    await load()
  } catch {
    toast.error('操作失败')
  }
}

const parseDimensions = (raw: string): number[] | null => {
  const parts = raw.split(',').map((s) => s.trim()).filter((s) => s.length > 0)
  const nums: number[] = []
  for (const p of parts) {
    const n = Number(p)
    if (!Number.isInteger(n) || n <= 0) return null
    nums.push(n)
  }
  return nums
}

const handleSave = async () => {
  if (!form.value.provider || !form.value.model_name || !form.value.provider_display_name || !form.value.model_display_name) {
    toast.error('请填写必填字段'); return
  }
  const dims = parseDimensions(form.value.dimensionsStr)
  if (dims === null || dims.length === 0) {
    toast.error('向量维度需为正整数，多个用逗号分隔'); return
  }
  saving.value = true
  try {
    const payload: any = {
      provider: form.value.provider,
      provider_display_name: form.value.provider_display_name,
      model_name: form.value.model_name,
      model_display_name: form.value.model_display_name,
      description: form.value.description || null,
      dimensions: dims,
      max_input_length: form.value.max_input_length ?? null,
      is_local: form.value.is_local,
    }
    if (editing.value) {
      // provider/model_name 为业务主键，更新时不作为可变字段提交
      delete payload.provider
      delete payload.model_name
      await updateEmbeddingModel(editing.value.provider, editing.value.model_name, payload)
    } else {
      await createEmbeddingModel(payload)
    }
    toast.success(editing.value ? '已更新' : '已创建'); closeDrawer(); await load()
  } catch (e: any) {
    toast.error(e?.response?.data?.detail || e?.response?.data?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
