<template>
  <div class="flex flex-col h-full">
    <PageHead title="LLM 配置管理" subtitle="管理大语言模型提供商、模型及调用参数">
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
                <th class="h-12 px-3 text-center align-middle font-medium text-gray-400 text-xs w-12">#</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">供应商</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">模型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">上下文</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">能力</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">描述</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="9" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="items.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="9" class="h-24 px-4 text-center align-middle text-sm text-gray-500">暂无数据</td>
              </tr>
              <tr
                v-else
                v-for="(item, index) in items"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50"
              >
                <!-- 排序列：默认显示序号，行 hover 时切换为 ↑↓ 按钮 -->
                <td class="px-3 align-middle w-12 text-center sort-cell">
                  <span class="sort-index text-xs font-mono text-gray-300 select-none">{{ index + 1 }}</span>
                  <div class="sort-arrows hidden flex-col items-center">
                    <button
                      :disabled="index === 0 || reordering"
                      @click.stop="moveItem(index, -1)"
                      class="p-0.5 rounded text-gray-400 hover:text-gray-600 disabled:opacity-20 disabled:cursor-not-allowed transition-colors"
                      title="上移"
                    >
                      <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M5 15l7-7 7 7"/>
                      </svg>
                    </button>
                    <button
                      :disabled="index === items.length - 1 || reordering"
                      @click.stop="moveItem(index, 1)"
                      class="p-0.5 rounded text-gray-400 hover:text-gray-600 disabled:opacity-20 disabled:cursor-not-allowed transition-colors"
                      title="下移"
                    >
                      <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"/>
                      </svg>
                    </button>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="font-medium text-gray-900">{{ item.provider_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono">{{ item.provider }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="font-medium text-gray-900">{{ item.model_display_name }}</div>
                  <div class="text-xs text-gray-400 font-mono">{{ item.model_name }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ item.model_type }}</td>
                <td class="h-12 px-4 align-middle text-sm font-mono text-xs text-gray-600">{{ item.context_window ? item.context_window.toLocaleString() : '-' }}</td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex flex-wrap gap-1">
                    <span v-if="item.supports_reasoning" class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-purple-50 text-purple-700 border border-purple-200">思考</span>
                    <span v-if="item.supports_streaming" class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-blue-50 text-blue-700 border border-blue-200">流式</span>
                    <span v-if="item.supports_function" class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">工具</span>
                    <span v-if="item.supports_vision" class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-orange-50 text-orange-700 border border-orange-200">视觉</span>
                    <span v-if="!item.supports_reasoning && !item.supports_streaming && !item.supports_function && !item.supports_vision" class="text-gray-400 text-xs">-</span>
                  </div>
                </td>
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

    <!-- 新增/编辑对话框：双列横向布局，一屏展示 -->
    <div
      v-if="showDrawer"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div
        class="bg-white rounded-2xl shadow-xl w-full max-w-5xl max-h-[95vh] flex flex-col"
        @click.stop
      >
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
          <h3 class="text-lg font-semibold text-gray-900">{{ editing ? '编辑' : '新增' }} LLM 配置</h3>
          <button @click="closeDrawer" type="button" class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单内容：双列 -->
        <div class="flex-1 overflow-y-auto px-6 py-5 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSave">
            <div class="grid grid-cols-2 gap-5">

              <!-- 左列：基础信息 -->
              <div class="space-y-3">
                <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
                  <div class="space-y-3">
                    <div class="grid grid-cols-2 gap-3">
                      <div>
                        <label class="block text-xs font-medium text-gray-600 mb-1">供应商标识 <span class="text-red-500">*</span></label>
                        <input v-model="form.provider" class="input-sm" placeholder="如 Alibaba" />
                      </div>
                      <div>
                        <label class="block text-xs font-medium text-gray-600 mb-1">供应商显示名称 <span class="text-red-500">*</span></label>
                        <input v-model="form.provider_display_name" class="input-sm" placeholder="如 阿里云" />
                      </div>
                    </div>
                    <div class="grid grid-cols-2 gap-3">
                      <div>
                        <label class="block text-xs font-medium text-gray-600 mb-1">模型名称 <span class="text-red-500">*</span></label>
                        <input v-model="form.model_name" class="input-sm font-mono" placeholder="如 qwen-plus" />
                      </div>
                      <div>
                        <label class="block text-xs font-medium text-gray-600 mb-1">模型显示名称 <span class="text-red-500">*</span></label>
                        <input v-model="form.model_display_name" class="input-sm" placeholder="如 Qwen Plus" />
                      </div>
                    </div>
                    <div>
                      <label class="block text-xs font-medium text-gray-600 mb-1">Base URL</label>
                      <input v-model="form.base_url" class="input-sm" placeholder="API 端点地址" />
                    </div>
                    <div>
                      <label class="block text-xs font-medium text-gray-600 mb-1">API Key 环境变量 <span class="text-gray-400 font-normal">（可选，留空按供应商自动识别）</span></label>
                      <input v-model="form.api_key_env" class="input-sm font-mono" placeholder="如 DASHSCOPE_API_KEY" />
                    </div>
                    <div>
                      <label class="block text-xs font-medium text-gray-600 mb-1">描述</label>
                      <textarea v-model="form.description" rows="2" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs resize-none bg-white transition-all"></textarea>
                    </div>
                  </div>
                </div>
              </div>

              <!-- 右列：模型参数 + JSON 编辑器 -->
              <div class="space-y-3">
                <!-- 模型参数 -->
                <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">模型参数</h4>
                  <div class="space-y-3">
                    <div class="grid grid-cols-3 gap-2">
                      <div>
                        <label class="block text-xs font-medium text-gray-600 mb-1">上下文窗口</label>
                        <input v-model.number="form.context_window" type="number" class="input-sm" />
                      </div>
                      <div>
                        <label class="block text-xs font-medium text-gray-600 mb-1">最大输入 Tokens</label>
                        <input v-model.number="form.max_input_tokens" type="number" class="input-sm" />
                      </div>
                      <div>
                        <label class="block text-xs font-medium text-gray-600 mb-1">最大输出 Tokens</label>
                        <input v-model.number="form.max_output_tokens" type="number" class="input-sm" />
                      </div>
                    </div>
                    <div class="flex flex-wrap gap-x-4 gap-y-1.5">
                      <label class="flex items-center gap-1.5 cursor-pointer">
                        <input v-model="form.supports_streaming" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                        <span class="text-xs text-gray-700">流式输出</span>
                      </label>
                      <label class="flex items-center gap-1.5 cursor-pointer">
                        <input v-model="form.supports_vision" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                        <span class="text-xs text-gray-700">视觉</span>
                      </label>
                      <label class="flex items-center gap-1.5 cursor-pointer">
                        <input v-model="form.supports_function" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                        <span class="text-xs text-gray-700">Function Calling</span>
                      </label>
                      <label class="flex items-center gap-1.5 cursor-pointer">
                        <input v-model="form.supports_reasoning" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                        <span class="text-xs text-gray-700">思考模式</span>
                      </label>
                    </div>
                  </div>
                </div>

                <!-- 调用参数（LLMParametersEditor：含格式化/验证/示例/常见字段） -->
                <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
                  <LLMParametersEditor
                    :providerKey="form.provider"
                    :supportsReasoning="form.supports_reasoning"
                    v-model="form.llm_parameters"
                    @parse-error="hasParseError = $event"
                  />
                </div>
              </div>
            </div>

            <!-- 底部按钮 -->
            <div class="flex justify-end gap-3 pt-4 mt-4 border-t border-gray-200">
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
    <div
      v-if="showDelete"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-auto p-6" @click.stop>
        <h3 class="text-xl font-semibold text-gray-900 mb-4">确认删除</h3>
        <p class="text-gray-600 mb-6">确定要删除 LLM 配置 "{{ deleteTarget?.model_display_name }}" 吗？此操作不可撤销。</p>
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
import LLMParametersEditor from '@/components/llm/LLMParametersEditor.vue'
import { useToast } from '@/composables/useToast'
import { getLLMConfigs, createLLMConfig, updateLLMConfig, toggleLLMConfig, deleteLLMConfig, reorderLLMConfigs, type LLMConfig } from '@/services/configuration/llmConfigApi'

const toast = useToast()
const loading = ref(true)
const items = ref<LLMConfig[]>([])
const showDrawer = ref(false)
const editing = ref<LLMConfig | null>(null)
const saving = ref(false)
const showDelete = ref(false)
const deleteTarget = ref<LLMConfig | null>(null)
const deleting = ref(false)

const defaultForm = () => ({
  provider: '', provider_display_name: '', model_name: '', model_display_name: '',
  model_type: 'chat', description: '', base_url: '', api_key_env: '',
  context_window: null as number | null,
  max_input_tokens: null as number | null,
  max_output_tokens: null as number | null,
  supports_streaming: true, supports_vision: false, supports_function: false, supports_reasoning: false,
  llm_parameters: { default_parameters: {} as Record<string, unknown>, provider_extra: {} as Record<string, unknown> },
})
const form = ref(defaultForm())
const hasParseError = ref(false)

const reordering = ref(false)

const load = async () => {
  loading.value = true
  try {
    const res = await getLLMConfigs()
    items.value = res.data?.items ?? res.data ?? []
  } catch (e: any) { toast.error('加载失败') }
  finally { loading.value = false }
}

const moveItem = async (index: number, direction: -1 | 1) => {
  const target = index + direction
  if (target < 0 || target >= items.value.length) return
  const list = [...items.value]
  ;[list[index], list[target]] = [list[target], list[index]]
  items.value = list
  reordering.value = true
  try {
    await reorderLLMConfigs(list.map((item, i) => ({ id: item.id, sort_order: i })))
  } catch {
    toast.error('排序保存失败')
    await load()
  } finally {
    reordering.value = false
  }
}

const openCreate = () => { editing.value = null; form.value = defaultForm(); hasParseError.value = false; showDrawer.value = true }
const openEdit = (item: LLMConfig) => {
  editing.value = item
  form.value = {
    ...defaultForm(),
    provider: item.provider,
    provider_display_name: item.provider_display_name,
    model_name: item.model_name,
    model_display_name: item.model_display_name,
    model_type: item.model_type,
    description: item.description || '',
    base_url: item.base_url || '',
    api_key_env: item.api_key_env || '',
    context_window: item.context_window,
    max_input_tokens: item.max_input_tokens,
    max_output_tokens: item.max_output_tokens,
    supports_streaming: item.supports_streaming,
    supports_vision: item.supports_vision,
    supports_function: item.supports_function,
    supports_reasoning: item.supports_reasoning ?? false,
    llm_parameters: {
      default_parameters: { ...(item.default_parameters || {}) },
      provider_extra: { ...(item.provider_extra || {}) },
    },
  }
  hasParseError.value = false
  showDrawer.value = true
}
const closeDrawer = () => { showDrawer.value = false; editing.value = null }

const handleSave = async () => {
  if (!form.value.provider || !form.value.model_name || !form.value.model_display_name) { toast.error('请填写必填字段'); return }
  if (hasParseError.value) { toast.error('参数 JSON 格式有误，请检查后再保存'); return }
  saving.value = true
  try {
    const { llm_parameters, ...rest } = form.value
    const payload = { ...rest, default_parameters: llm_parameters.default_parameters, provider_extra: llm_parameters.provider_extra }
    if (editing.value) { await updateLLMConfig(editing.value.id, payload) }
    else { await createLLMConfig(payload) }
    toast.success(editing.value ? '已更新' : '已创建')
    closeDrawer(); await load()
  } catch (e: any) { toast.error(e?.response?.data?.detail || '保存失败') }
  finally { saving.value = false }
}

const handleToggle = async (item: LLMConfig) => {
  try { await toggleLLMConfig(item.id, !item.is_enabled); await load() }
  catch (e: any) { toast.error('操作失败') }
}

const confirmDelete = (item: LLMConfig) => { deleteTarget.value = item; showDelete.value = true }
const handleDelete = async () => {
  if (!deleteTarget.value) return
  deleting.value = true
  try { await deleteLLMConfig(deleteTarget.value.id); showDelete.value = false; deleteTarget.value = null; await load(); toast.success('已删除') }
  catch (e: any) { toast.error('删除失败') }
  finally { deleting.value = false }
}

onMounted(load)
</script>

<style scoped>
.input-sm {
  @apply w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all;
}
.preset-chip {
  @apply px-2 py-0.5 text-xs rounded border border-gray-200 bg-white text-gray-600 hover:bg-blue-50 hover:border-blue-300 hover:text-blue-700 transition-colors cursor-pointer;
}

/* 排序列：平时显示序号，行 hover 时切换为箭头 */
tr:hover .sort-cell .sort-index { display: none; }
tr:hover .sort-cell .sort-arrows { display: flex; }
</style>
