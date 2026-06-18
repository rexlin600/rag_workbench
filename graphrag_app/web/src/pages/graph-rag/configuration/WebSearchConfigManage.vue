<template>
  <div class="flex flex-col h-full">
    <PageHead title="Web Search 配置管理" subtitle="管理 Web Search 搜索引擎提供商及 API 参数">
      <template #meta>
        <button
          @click="openCreate"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors"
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
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">配置名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">API Key 环境变量</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Base URL</th>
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
                  <div class="font-medium text-gray-900">{{ item.config_name }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="font-mono text-xs text-gray-600">{{ item.api_key_env || '-' }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 max-w-[160px]">
                  <div class="truncate text-xs font-mono">{{ item.base_url || '-' }}</div>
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
          <h3 class="text-lg font-semibold text-gray-900">{{ editing ? '编辑' : '新增' }} Web Search 配置</h3>
          <button @click="closeDrawer" type="button" class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单内容 -->
        <div class="flex-1 overflow-y-auto px-6 py-5 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSave" class="space-y-4">
            <!-- 基础信息 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="space-y-3">
                <!-- 供应商选择 -->
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">供应商 <span class="text-red-500">*</span></label>
                  <select
                    v-model="form.provider"
                    @change="onProviderChange"
                    class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all"
                  >
                    <option value="" disabled>请选择供应商</option>
                    <optgroup label="国际">
                      <option value="Tavily">Tavily Search</option>
                      <option value="SerpAPI">SerpAPI</option>
                      <option value="Bing">Microsoft Bing Search</option>
                    </optgroup>
                    <optgroup label="国内">
                      <option value="Zhipu">智谱联网搜索</option>
                      <option value="Bailian">阿里云百炼 (IQS)</option>
                    </optgroup>
                  </select>
                  <!-- 各供应商参数说明 -->
                  <p v-if="providerHint" class="text-xs text-gray-400 mt-1">{{ providerHint }}</p>
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">供应商显示名称 <span class="text-red-500">*</span></label>
                  <input v-model="form.provider_display_name" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" placeholder="如 Tavily / 智谱联网搜索" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">配置名称 <span class="text-red-500">*</span></label>
                  <input v-model="form.config_name" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" placeholder="如 默认配置 / 生产环境" />
                </div>
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">API Key 环境变量 <span class="text-red-500">*</span></label>
                    <input v-model="form.api_key_env" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all font-mono" :placeholder="providerPreset?.keyEnv || 'API_KEY 环境变量名'" />
                  </div>
                  <div>
                    <label class="block text-xs font-medium text-gray-600 mb-1">Base URL <span class="text-gray-400">（可选）</span></label>
                    <input v-model="form.base_url" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs bg-white transition-all" placeholder="自定义端点，留空使用默认" />
                  </div>
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600 mb-1">描述</label>
                  <textarea v-model="form.description" rows="2" class="w-full px-2.5 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-xs resize-none bg-white transition-all"></textarea>
                </div>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="form.is_enabled" type="checkbox" class="w-3.5 h-3.5 text-blue-600 border-gray-300 rounded" />
                  <span class="text-xs text-gray-700">启用此配置</span>
                </label>
              </div>
            </div>

            <!-- 扩展参数（JSON） -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-1">扩展参数 <span class="text-gray-400 font-normal text-xs">（可选，JSON 格式）</span></h4>
              <p class="text-xs text-gray-400 mb-3">传递给搜索引擎的额外参数，如搜索深度、语言、地区等</p>
              <textarea
                v-model="parametersText"
                rows="4"
                :class="parametersError ? 'border-red-400 focus:ring-red-400' : 'border-gray-300 focus:ring-blue-500'"
                class="w-full px-2.5 py-2 border rounded-lg focus:ring-2 focus:border-blue-400 text-xs font-mono resize-none bg-white transition-all"
                :placeholder="providerPreset?.parametersHint || '{ }'"
                placeholder='{ "search_depth": "advanced", "include_domains": [] }'
              ></textarea>
              <p v-if="parametersError" class="text-xs text-red-500 mt-1">{{ parametersError }}</p>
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
        <p class="text-gray-600 mb-6">确定要删除 Web Search 配置 "{{ deleteTarget?.config_name }}" 吗？此操作不可撤销。</p>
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
import { ref, watch, computed, onMounted } from 'vue'
import { Plus, X } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import { useToast } from '@/composables/useToast'
import api from '@/services/axios'
import type { WebSearchConfigItem } from '@/services/configuration/qaConfigApi'

interface ProviderPreset {
  displayName: string
  keyEnv: string
  hint: string
  parametersHint: string
}

const PROVIDER_PRESETS: Record<string, ProviderPreset> = {
  Tavily: {
    displayName: 'Tavily Search',
    keyEnv: 'TAVILY_API_KEY',
    hint: '端点：api.tavily.com/search，适合英文内容检索',
    parametersHint: '{ "search_depth": "basic", "include_domains": [], "exclude_domains": [] }',
  },
  SerpAPI: {
    displayName: 'SerpAPI',
    keyEnv: 'SERPAPI_API_KEY',
    hint: '端点：serpapi.com/search，支持 Google/Bing/百度等多引擎',
    parametersHint: '{ "engine": "google", "gl": "cn", "hl": "zh-cn" }',
  },
  Bing: {
    displayName: 'Microsoft Bing Search',
    keyEnv: 'BING_SEARCH_API_KEY',
    hint: '端点：api.bing.microsoft.com/v7.0/search，Azure 认知服务订阅密钥',
    parametersHint: '{ "mkt": "zh-CN" }',
  },
  Zhipu: {
    displayName: '智谱联网搜索',
    keyEnv: 'ZHIPU_API_KEY',
    hint: '端点：open.bigmodel.cn/api/paas/v4/web_search，智谱 AI 开放平台 API Key',
    parametersHint: '{ "search_engine": "search_std", "content_size": "medium", "search_recency_filter": "noLimit" }',
  },
  Bailian: {
    displayName: '阿里云百炼 (IQS)',
    keyEnv: 'BAILIAN_IQS_API_KEY',
    hint: '端点：cloud-iqs.aliyuncs.com/search/genericSearch，阿里云 IQS 通小 API Key',
    parametersHint: '{ "timeRange": "NoLimit" }',
  },
}

const toast = useToast()
const loading = ref(true)
const items = ref<WebSearchConfigItem[]>([])
const showDrawer = ref(false)
const editing = ref<WebSearchConfigItem | null>(null)
const saving = ref(false)
const showDelete = ref(false)
const deleteTarget = ref<WebSearchConfigItem | null>(null)
const deleting = ref(false)
const parametersText = ref('{}')
const parametersError = ref('')

const defaultForm = () => ({
  provider: '',
  provider_display_name: '',
  config_name: '',
  api_key_env: '',
  base_url: '',
  description: '',
  is_enabled: true,
})
const form = ref(defaultForm())

const providerPreset = computed<ProviderPreset | undefined>(() =>
  PROVIDER_PRESETS[form.value.provider]
)

const providerHint = computed<string>(() =>
  providerPreset.value?.hint ?? ''
)

const onProviderChange = () => {
  const preset = PROVIDER_PRESETS[form.value.provider]
  if (!preset) return
  // 仅在新建时自动填充（编辑时保留原值）
  if (!editing.value) {
    if (!form.value.provider_display_name) {
      form.value.provider_display_name = preset.displayName
    }
    if (!form.value.api_key_env) {
      form.value.api_key_env = preset.keyEnv
    }
  }
}

watch(parametersText, (val) => {
  try {
    JSON.parse(val)
    parametersError.value = ''
  } catch {
    parametersError.value = 'JSON 格式错误'
  }
})

const load = async () => {
  loading.value = true
  try {
    const res = await api.get<{ data: WebSearchConfigItem[] }>('/api/v1/web-search-configs')
    items.value = res?.data ?? []
  } catch {
    toast.error('加载失败')
  } finally {
    loading.value = false
  }
}

const openCreate = () => {
  editing.value = null
  form.value = defaultForm()
  parametersText.value = '{}'
  parametersError.value = ''
  showDrawer.value = true
}

const openEdit = (item: WebSearchConfigItem) => {
  editing.value = item
  form.value = {
    provider: item.provider,
    provider_display_name: item.provider_display_name,
    config_name: item.config_name,
    api_key_env: item.api_key_env,
    base_url: item.base_url || '',
    description: item.description || '',
    is_enabled: item.is_enabled,
  }
  parametersText.value = item.parameters ? JSON.stringify(item.parameters, null, 2) : '{}'
  parametersError.value = ''
  showDrawer.value = true
}

const closeDrawer = () => {
  showDrawer.value = false
  editing.value = null
}

const handleToggle = async (item: WebSearchConfigItem) => {
  try {
    await api.put(`/api/v1/web-search-configs/${item.id}`, { is_enabled: !item.is_enabled })
    await load()
  } catch {
    toast.error('操作失败')
  }
}

const handleSave = async () => {
  if (!form.value.provider || !form.value.config_name || !form.value.api_key_env) {
    toast.error('请填写必填字段')
    return
  }
  if (parametersError.value) {
    toast.error('扩展参数 JSON 格式错误，请修正后再保存')
    return
  }

  let parameters: Record<string, unknown> = {}
  try {
    parameters = JSON.parse(parametersText.value || '{}')
  } catch {
    toast.error('扩展参数 JSON 格式错误')
    return
  }

  saving.value = true
  try {
    const payload = {
      ...form.value,
      base_url: form.value.base_url || null,
      description: form.value.description || null,
      parameters,
    }
    if (editing.value) {
      await api.put(`/api/v1/web-search-configs/${editing.value.id}`, payload)
    } else {
      await api.post('/api/v1/web-search-configs', payload)
    }
    toast.success(editing.value ? '已更新' : '已创建')
    closeDrawer()
    await load()
  } catch (e: any) {
    toast.error(e?.response?.data?.detail || e?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

const confirmDelete = (item: WebSearchConfigItem) => {
  deleteTarget.value = item
  showDelete.value = true
}

const handleDelete = async () => {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await api.delete(`/api/v1/web-search-configs/${deleteTarget.value.id}`)
    showDelete.value = false
    deleteTarget.value = null
    await load()
    toast.success('已删除')
  } catch {
    toast.error('删除失败')
  } finally {
    deleting.value = false
  }
}

onMounted(load)
</script>
