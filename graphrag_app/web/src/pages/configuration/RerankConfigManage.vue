<template>
  <div class="flex flex-col h-full">
    <PageHead title="Rerank 配置管理" subtitle="管理重排序模型提供商及评分参数">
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
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">供应商</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">模型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">分数方向</th>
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
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ item.score_direction }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 max-w-[200px]">
                  <div class="truncate">{{ item.description || '-' }}</div>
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
                      @click="confirmDelete(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      删除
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
        class="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col"
        @click.stop
      >
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
          <h3 class="text-lg font-semibold text-gray-900">{{ editing ? '编辑' : '新增' }} Rerank 配置</h3>
          <button @click="closeDrawer" type="button" class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单内容 -->
        <div class="flex-1 overflow-y-auto px-6 py-5 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSave" class="space-y-4">
            <!-- 基础信息：双列 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="space-y-3">
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">供应商标识 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" />
                  </div>
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">供应商显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.provider_display_name" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" />
                  </div>
                </div>
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">模型名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.model_name" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all font-mono" />
                  </div>
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">模型显示名称 <span class="text-red-500">*</span></label>
                    <input v-model="form.model_display_name" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" />
                  </div>
                </div>
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">Base URL</label>
                    <input v-model="form.base_url" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" placeholder="推理端点" />
                  </div>
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">API Key 环境变量 <span class="text-gray-400">（可选）</span></label>
                    <input v-model="form.api_key_env" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all font-mono" placeholder="留空按供应商自动识别" />
                  </div>
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">描述</label>
                  <textarea v-model="form.description" rows="2" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs resize-none bg-white transition-all"></textarea>
                </div>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="form.is_local" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                  <span class="text-xs text-gray-700">本地模型</span>
                </label>
              </div>
            </div>

            <!-- 评分参数 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">评分参数</h4>
              <div class="grid grid-cols-3 gap-3">
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">分数方向</label>
                  <select v-model="form.score_direction" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all">
                    <option value="higher_better">越大越好</option>
                    <option value="lower_better">越小越好</option>
                  </select>
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">分数最小值</label>
                  <input v-model.number="form.score_min" type="number" step="0.1" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">分数最大值</label>
                  <input v-model.number="form.score_max" type="number" step="0.1" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" />
                </div>
              </div>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-3 pt-3 border-t border-gray-200">
              <button
                @click="closeDrawer"
                type="button"
                class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="saving"
                class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all disabled:opacity-50 disabled:cursor-not-allowed h-9"
              >
                {{ saving ? '保存中...' : '保存' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- 删除确认 -->
    <div
      v-if="showDelete"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-auto p-6" @click.stop>
        <h3 class="text-xl font-semibold text-gray-900 mb-4">确认删除</h3>
        <p class="text-gray-600 mb-6">确定要删除 Rerank 配置 "{{ deleteTarget?.model_display_name }}" 吗？此操作不可撤销。</p>
        <div class="flex justify-end gap-3">
          <button
            @click="showDelete = false"
            type="button"
            class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9"
          >
            取消
          </button>
          <button
            @click="handleDelete"
            type="button"
            :disabled="deleting"
            class="inline-flex items-center justify-center rounded-xl bg-red-600 px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed h-9"
          >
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
import { getRerankModels, createRerankModel, updateRerankModel, deleteRerankModel, type RerankModel } from '@/services/configuration/rerankModelApi'

const toast = useToast()
const loading = ref(true)
const items = ref<RerankModel[]>([])
const showDrawer = ref(false)
const editing = ref<RerankModel | null>(null)
const saving = ref(false)
const showDelete = ref(false)
const deleteTarget = ref<RerankModel | null>(null)
const deleting = ref(false)

const defaultForm = () => ({ provider: '', provider_display_name: '', model_name: '', model_display_name: '', description: '', base_url: '', api_key_env: '', is_local: false, score_direction: 'higher_better', score_min: 0, score_max: 1 })
const form = ref(defaultForm())

const load = async () => {
  loading.value = true
  try { const res = await getRerankModels(); items.value = res.data?.items ?? [] }
  catch { toast.error('加载失败') }
  finally { loading.value = false }
}

const openCreate = () => { editing.value = null; form.value = defaultForm(); showDrawer.value = true }
const openEdit = (item: RerankModel) => {
  editing.value = item
  form.value = { provider: item.provider, provider_display_name: item.provider_display_name, model_name: item.model_name, model_display_name: item.model_display_name, description: item.description || '', base_url: item.base_url || '', api_key_env: (item as any).api_key_env || '', is_local: item.is_local, score_direction: (item as any).score_direction || 'higher_better', score_min: (item as any).score_min ?? 0, score_max: (item as any).score_max ?? 1 }
  showDrawer.value = true
}
const closeDrawer = () => { showDrawer.value = false; editing.value = null }

const handleToggle = async (item: RerankModel) => {
  try { await updateRerankModel(item.id, { is_enabled: !item.is_enabled } as any); await load() }
  catch { toast.error('操作失败') }
}

const handleSave = async () => {
  if (!form.value.provider || !form.value.model_name) { toast.error('请填写必填字段'); return }
  saving.value = true
  try {
    if (editing.value) { await updateRerankModel(editing.value.id, form.value) }
    else { await createRerankModel(form.value) }
    toast.success(editing.value ? '已更新' : '已创建'); closeDrawer(); await load()
  } catch (e: any) { toast.error(e?.response?.data?.detail || '保存失败') }
  finally { saving.value = false }
}

const confirmDelete = (item: RerankModel) => { deleteTarget.value = item; showDelete.value = true }
const handleDelete = async () => {
  if (!deleteTarget.value) return
  deleting.value = true
  try { await deleteRerankModel(deleteTarget.value.id); showDelete.value = false; deleteTarget.value = null; await load(); toast.success('已删除') }
  catch { toast.error('删除失败') }
  finally { deleting.value = false }
}

onMounted(load)
</script>
