<template>
  <div class="flex flex-col h-full">
    <PageHead title="LLM 模型管理" subtitle="GPT / DeepSeek / 通义 / 智谱 / 豆包 — 一键切换">
      <template #meta>
        <button
          @click="openCreateDialog"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors"
        >
          <Plus class="h-4 w-4" />
          新增模型
        </button>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <!-- 筛选条件 -->
      <div class="mb-4 flex items-center gap-3">
        <label class="text-sm font-medium text-gray-700">供应商筛选：</label>
        <select
          v-model="selectedProvider"
          @change="handleProviderChange"
          class="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 w-60"
        >
          <option value="">全部供应商</option>
          <option v-for="item in availableProviders" :key="item.provider" :value="item.provider">
            {{ item.displayName }}
          </option>
        </select>
        <button
          v-if="selectedProvider"
          @click="clearFilter"
          class="inline-flex items-center gap-1 px-3 py-2 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
        >
          <X class="h-4 w-4" />
          清除筛选
        </button>
      </div>

      <!-- 表格 -->
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">供应商</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">模型名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">描述信息</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">上下文窗口</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">能力</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="loading">
                <td colspan="8" class="text-center py-8 text-gray-500">加载中...</td>
              </tr>
              <tr v-else-if="!llmConfigs.length">
                <td colspan="8" class="text-center py-8 text-gray-500">暂无数据</td>
              </tr>
              <tr v-for="item in llmConfigs" :key="item.id" class="border-b border-gray-100 hover:bg-gray-50/50 transition-colors">
                <td class="h-12 px-4 align-middle text-sm">
                  <span :class="getProviderColorClass(item.provider)" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium">
                    {{ item.provider_display_name }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="font-mono text-xs">{{ item.model_name }}</div>
                  <div class="text-gray-500">{{ item.model_display_name }}</div>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600 max-w-xs truncate" :title="item.description || ''">
                  {{ item.description || '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">{{ formatContextWindow(item.context_window) }}</td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span :class="getModelTypeColorClass(item.model_type)" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium">
                    {{ getModelTypeLabel(item.model_type) }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex flex-wrap gap-1">
                    <span v-if="item.supports_reasoning" class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-indigo-100 text-indigo-800">
                      思考
                    </span>
                    <span v-if="item.supports_vision" class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-purple-100 text-purple-800">
                      视觉
                    </span>
                    <span v-if="item.supports_function" class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-100 text-blue-800">
                      函数
                    </span>
                    <span v-if="item.supports_streaming" class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-green-100 text-green-800">
                      流式
                    </span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span :class="item.is_enabled ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium">
                    {{ item.is_enabled ? '启用' : '禁用' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button @click="openEditDialog(item)" class="text-blue-600 hover:text-blue-900 hover:underline h-9 px-3 text-sm font-medium">
                      编辑
                    </button>
                    <button v-if="item.is_enabled" @click="handleDisable(item)" class="text-orange-600 hover:text-orange-900 hover:underline h-9 px-3 text-sm font-medium">
                      禁用
                    </button>
                    <button v-else @click="handleEnable(item)" class="text-green-600 hover:text-green-900 hover:underline h-9 px-3 text-sm font-medium">
                      启用
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 分页 -->
      <div v-if="pagination && pagination.total_pages > 0" class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4">
        <div class="text-sm text-gray-700">
          显示第 {{ (pagination.page - 1) * pagination.page_size + 1 }} 到
          {{ Math.min(pagination.page * pagination.page_size, pagination.total) }}
          条，共 {{ pagination.total }} 条
        </div>
        <div class="flex items-center gap-2">
          <button @click="changePage(pagination.page - 1)" :disabled="pagination.page <= 1" class="rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium hover:bg-gray-50 disabled:opacity-50">上一页</button>
          <span class="text-sm text-gray-700 px-2">第 {{ pagination.page }} / {{ pagination.total_pages }} 页</span>
          <button @click="changePage(pagination.page + 1)" :disabled="pagination.page >= pagination.total_pages" class="rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium hover:bg-gray-50 disabled:opacity-50">下一页</button>
        </div>
      </div>
    </div>

    <!-- 新增/编辑对话框 -->
    <div v-if="showDialog" class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-4xl mx-auto flex flex-col max-h-[95vh] overflow-hidden" @click.stop>
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
          <h3 class="text-xl font-semibold text-gray-900">
            {{ isEditMode ? '编辑LLM模型' : '新增LLM模型' }}
          </h3>
          <button @click="closeDialog" type="button" class="text-gray-400 hover:text-gray-600 p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="flex-1 overflow-y-auto px-6 py-6 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSubmit" class="space-y-6">
            <!-- 区块 A: 基础信息 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="grid grid-cols-2 gap-4">
                <!-- 供应商下拉 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    供应商<span class="text-red-500 ml-1">*</span>
                  </label>
                  <select
                    v-model="formData.provider"
                    @change="handleProviderSelectChange"
                    :disabled="isEditMode"
                    required
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400 disabled:bg-gray-50 disabled:cursor-not-allowed"
                  >
                    <option value="">请选择...</option>
                    <option v-for="key in providerKeys" :key="key" :value="key">
                      {{ PROVIDER_EXAMPLES[key].display_name }}
                    </option>
                  </select>
                  <p v-if="isEditMode" class="text-xs text-gray-500 mt-1">供应商创建后不可修改</p>
                </div>

                <!-- 模型名称 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    模型名称<span class="text-red-500 ml-1">*</span>
                  </label>
                  <input v-model="formData.model_name" type="text" :disabled="isEditMode" required class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm font-mono bg-white shadow-sm hover:border-gray-400 disabled:bg-gray-50 disabled:cursor-not-allowed" placeholder="例如: gpt-4o" />
                </div>

                <!-- 供应商显示名称 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    供应商显示名称<span class="text-red-500 ml-1">*</span>
                  </label>
                  <input v-model="formData.provider_display_name" type="text" required class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400" placeholder="例如: OpenAI" />
                </div>

                <!-- 模型显示名称 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    模型显示名称<span class="text-red-500 ml-1">*</span>
                  </label>
                  <input v-model="formData.model_display_name" type="text" required class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400" placeholder="例如: GPT-4o" />
                </div>

                <!-- 模型类型 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    模型类型<span class="text-red-500 ml-1">*</span>
                  </label>
                  <select v-model="formData.model_type" required class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm">
                    <option value="chat">对话模型 (Chat)</option>
                    <option value="completion">补全模型 (Completion)</option>
                    <option value="image">图像模型 (Image)</option>
                  </select>
                </div>

                <!-- 认证方式 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    认证方式<span class="text-red-500 ml-1">*</span>
                  </label>
                  <select v-model="formData.auth_type" required class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm">
                    <option value="bearer">Bearer Token</option>
                    <option value="api_key">API Key</option>
                    <option value="oauth">OAuth 2.0</option>
                  </select>
                </div>
              </div>

              <div class="mt-4">
                <label class="block text-sm font-medium text-gray-700 mb-2">描述</label>
                <textarea v-model="formData.description" rows="2" class="w-full px-4 py-2.5 border border-gray-300 rounded-xl text-sm resize-none bg-white shadow-sm hover:border-gray-400" placeholder="模型描述信息" />
              </div>
            </div>

            <!-- 区块 B: 连接配置 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">连接配置</h4>
              <div class="grid grid-cols-2 gap-4">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    API 基础地址 (base_url)
                  </label>
                  <input v-model="formData.base_url" type="text" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-xs font-mono bg-white shadow-sm" placeholder="例如: https://api.openai.com/v1" />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    API Key 环境变量名
                  </label>
                  <input v-model="formData.api_key_env" type="text" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-xs font-mono bg-white shadow-sm" placeholder="例如: OPENAI_API_KEY" />
                  <p v-if="formData.api_key_env && !envVarSet" class="text-xs text-red-500 mt-1">
                    ⚠ 该环境变量似未设置（前端无法直接检测，提交后请用"测试连接"验证）
                  </p>
                </div>
              </div>

              <div class="grid grid-cols-2 gap-4 mt-4">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">API 版本（可选）</label>
                  <input v-model="formData.api_version" type="text" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm" placeholder="例如: 2024-01-01-preview" />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">区域/机房（可选）</label>
                  <input v-model="formData.region" type="text" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm" placeholder="例如: cn-beijing" />
                </div>
              </div>
            </div>

            <!-- 区块 C: 能力 + Token 限制 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">能力与限制</h4>
              <div class="flex flex-wrap gap-6 mb-4">
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="formData.supports_reasoning" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                  <span class="text-sm text-gray-700">支持思考过程</span>
                </label>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="formData.supports_streaming" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                  <span class="text-sm text-gray-700">支持流式输出</span>
                </label>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="formData.supports_vision" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                  <span class="text-sm text-gray-700">支持视觉能力</span>
                </label>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input v-model="formData.supports_function" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                  <span class="text-sm text-gray-700">支持 Function Calling</span>
                </label>
              </div>
              <div class="grid grid-cols-3 gap-4">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">最大输入 Tokens</label>
                  <input v-model.number="formData.max_input_tokens" type="number" min="1" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm" placeholder="例如: 128000" />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">最大输出 Tokens</label>
                  <input v-model.number="formData.max_output_tokens" type="number" min="1" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm" placeholder="例如: 4096" />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">上下文窗口</label>
                  <input v-model.number="formData.context_window" type="number" min="1" class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm" placeholder="例如: 128000" />
                </div>
              </div>
            </div>

            <!-- 区块 D: 参数配置（嵌入 LLMParametersEditor） -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <LLMParametersEditor
                :provider-key="formData.provider"
                v-model="parametersValue"
                :show-extra-headers="true"
                @parse-error="paramsParseError = $event"
              />
              <p v-if="paramsParseError" class="mt-2 text-xs text-red-600">
                ⚠ 参数 JSON 格式错误，请修正后再保存
              </p>
            </div>

            <!-- 区块 E: 测试连接（仅编辑模式） -->
            <div v-if="isEditMode && currentConfigId" class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <div class="flex items-center justify-between">
                <h4 class="text-sm font-semibold text-gray-700">测试连接</h4>
                <button
                  type="button"
                  @click="handleTestConnection"
                  :disabled="testing"
                  class="px-3 py-1.5 text-xs font-medium text-white bg-emerald-600 rounded hover:bg-emerald-700 disabled:opacity-50"
                >
                  {{ testing ? '测试中...' : '发起测试' }}
                </button>
              </div>
              <div v-if="testResult" class="mt-3 p-3 rounded text-xs" :class="testResult.ok ? 'bg-emerald-50 border border-emerald-200' : 'bg-red-50 border border-red-200'">
                <div class="font-semibold mb-1" :class="testResult.ok ? 'text-emerald-800' : 'text-red-800'">
                  {{ testResult.ok ? '✓ 连接成功' : '✗ 连接失败' }}
                  <span v-if="testResult.latency_ms !== null" class="font-normal text-gray-600 ml-2">耗时 {{ testResult.latency_ms }}ms</span>
                </div>
                <div v-if="testResult.sample_response" class="text-gray-700 font-mono whitespace-pre-wrap">{{ testResult.sample_response }}</div>
                <div v-if="testResult.error" class="text-red-700">{{ testResult.error }}</div>
              </div>
            </div>

            <!-- 启用状态（仅创建时） -->
            <div v-if="!isEditMode">
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="formData.is_enabled" type="checkbox" class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500" />
                <span class="text-sm font-medium text-gray-700">启用此模型</span>
              </label>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-3 pt-4 border-t border-gray-200">
              <button @click="closeDialog" type="button" class="rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm hover:bg-gray-50 h-9">取消</button>
              <button type="submit" :disabled="submitting || paramsParseError" :title="paramsParseError ? '参数 JSON 格式错误，请先修正' : ''" class="rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md hover:from-blue-700 hover:to-blue-800 disabled:opacity-50 h-9">
                {{ submitting ? '保存中...' : '保存' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  createLLMConfig,
  disableLLMConfig,
  enableLLMConfig,
  getLLMConfigs,
  testLLMConfig,
  updateLLMConfig,
  type LLMConfig,
  type LLMConfigCreate,
  type LLMConfigTestResponse,
  type LLMConfigUpdate,
  type PaginationResponse,
} from '@/services/configuration/llmConfigApi'
import PageHead from '@/components/ui/PageHead.vue'
import LLMParametersEditor from '@/components/llm/LLMParametersEditor.vue'
import { useToast } from '@/composables/useToast'
import { getProviderColorClass } from '@/utils/colorUtils'
import { Plus, X } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref } from 'vue'
import { PROVIDER_EXAMPLES, PROVIDER_KEYS, getProviderExample } from '@/constants/providerExamples'

const toast = useToast()

// ── 列表 / 分页 ─────────────────────────────────────────────────────────
const llmConfigs = ref<LLMConfig[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)
const selectedProvider = ref<string>('')
const availableProviders = ref<Array<{ provider: string; displayName: string }>>([])

// ── 对话框 ─────────────────────────────────────────────────────────────
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
const currentProvider = ref('')
const currentModelName = ref('')
const currentConfigId = ref<number | null>(null)
const providerKeys = PROVIDER_KEYS

const formData = reactive<LLMConfigCreate & { id?: number }>({
  provider: '',
  provider_display_name: '',
  model_name: '',
  model_display_name: '',
  model_type: 'chat',
  description: null,
  base_url: null,
  api_key_env: null,
  api_version: null,
  region: null,
  auth_type: 'bearer',
  supports_reasoning: false,
  supports_streaming: true,
  supports_vision: false,
  supports_function: false,
  context_window: null,
  max_input_tokens: null,
  max_output_tokens: null,
  default_parameters: {},
  provider_extra: {},
  extra_headers: null,
  is_enabled: true,
})

// LLMParametersEditor 的 v-model 值
const parametersValue = computed({
  get: () => ({
    default_parameters: formData.default_parameters || {},
    provider_extra: formData.provider_extra || {},
    extra_headers: formData.extra_headers ?? null,
  }),
  set: (v) => {
    formData.default_parameters = v.default_parameters || {}
    formData.provider_extra = v.provider_extra || {}
    formData.extra_headers = (v.extra_headers && Object.keys(v.extra_headers).length > 0)
      ? (v.extra_headers as Record<string, string>)
      : null
  },
})

// ── 参数 JSON 解析错误（LLMParametersEditor 反馈） ─────────────────────
const paramsParseError = ref(false)

// ── 测试连接 ───────────────────────────────────────────────────────────
const testing = ref(false)
const testResult = ref<LLMConfigTestResponse | null>(null)

const envVarSet = computed(() => true) // 前端无法检测后端 env；保留占位

// ── 工具函数 ───────────────────────────────────────────────────────────
const getModelTypeLabel = (type: string): string =>
  ({ chat: '对话', completion: '补全', image: '图像' }[type] || type)

const getModelTypeColorClass = (type: string): string =>
  ({
    chat: 'bg-blue-100 text-blue-800',
    completion: 'bg-green-100 text-green-800',
    image: 'bg-purple-100 text-purple-800',
  }[type] || 'bg-gray-100 text-gray-800')

const formatContextWindow = (n: number | null): string => {
  if (!n) return '-'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(0)}M`
  if (n >= 1000) return `${(n / 1000).toFixed(0)}K`
  return n.toString()
}

// ── 加载 ───────────────────────────────────────────────────────────────
async function loadLLMConfigs() {
  loading.value = true
  try {
    const response = await getLLMConfigs(
      currentPage.value,
      pageSize.value,
      selectedProvider.value || undefined
    )
    if (response.success) {
      llmConfigs.value = response.data.items
      pagination.value = response.data.pagination
    }
  } catch {
    toast.error('加载LLM配置失败')
  } finally {
    loading.value = false
  }
}

async function loadAllProviders() {
  try {
    const response = await getLLMConfigs(1, 1000)
    if (response.success) {
      const providersMap = new Map<string, string>()
      response.data.items.forEach((item) => {
        if (item.provider && !providersMap.has(item.provider)) {
          providersMap.set(item.provider, item.provider_display_name)
        }
      })
      availableProviders.value = Array.from(providersMap.entries())
        .map(([provider, displayName]) => ({ provider, displayName }))
        .sort((a, b) => a.displayName.localeCompare(b.displayName, 'zh-CN'))
    }
  } catch {
    // 静默处理
  }
}

function handleProviderChange() {
  currentPage.value = 1
  loadLLMConfigs()
}

function clearFilter() {
  selectedProvider.value = ''
  currentPage.value = 1
  loadLLMConfigs()
}

function changePage(page: number) {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadLLMConfigs()
  }
}

// ── 表单：供应商切换时自动预填 ────────────────────────────────────────
function handleProviderSelectChange() {
  if (isEditMode.value) return
  const example = getProviderExample(formData.provider)
  if (!formData.provider_display_name) formData.provider_display_name = example.display_name
  if (!formData.base_url) formData.base_url = example.base_url_default || null
  if (!formData.api_key_env) formData.api_key_env = example.api_key_env_default || null
  formData.supports_reasoning = example.supports_reasoning_default
}

// ── 对话框 ─────────────────────────────────────────────────────────────
function openCreateDialog() {
  isEditMode.value = false
  Object.assign(formData, {
    provider: '',
    provider_display_name: '',
    model_name: '',
    model_display_name: '',
    model_type: 'chat',
    description: null,
    base_url: null,
    api_key_env: null,
    api_version: null,
    region: null,
    auth_type: 'bearer',
    supports_reasoning: false,
    supports_streaming: true,
    supports_vision: false,
    supports_function: false,
    context_window: null,
    max_input_tokens: null,
    max_output_tokens: null,
    default_parameters: {},
    provider_extra: {},
    extra_headers: null,
    is_enabled: true,
  })
  currentProvider.value = ''
  currentModelName.value = ''
  currentConfigId.value = null
  testResult.value = null
  // 重置 JSON 解析错误标志，避免上次会话残留导致新表单保存按钮被锁
  paramsParseError.value = false
  showDialog.value = true
}

function openEditDialog(item: LLMConfig) {
  isEditMode.value = true
  Object.assign(formData, {
    id: item.id,
    provider: item.provider,
    provider_display_name: item.provider_display_name,
    model_name: item.model_name,
    model_display_name: item.model_display_name,
    model_type: item.model_type,
    description: item.description,
    base_url: item.base_url,
    api_key_env: item.api_key_env,
    api_version: item.api_version,
    region: item.region,
    auth_type: item.auth_type,
    supports_reasoning: item.supports_reasoning,
    supports_streaming: item.supports_streaming,
    supports_vision: item.supports_vision,
    supports_function: item.supports_function,
    context_window: item.context_window,
    max_input_tokens: item.max_input_tokens,
    max_output_tokens: item.max_output_tokens,
    default_parameters: item.default_parameters || {},
    provider_extra: item.provider_extra || {},
    extra_headers: item.extra_headers,
  })
  currentProvider.value = item.provider
  currentModelName.value = item.model_name
  currentConfigId.value = item.id
  testResult.value = null
  // 重置 JSON 解析错误标志（同 openCreateDialog）
  paramsParseError.value = false
  showDialog.value = true
}

function closeDialog() {
  showDialog.value = false
  submitting.value = false
  testing.value = false
  testResult.value = null
}

async function handleTestConnection() {
  if (!currentConfigId.value) return
  testing.value = true
  testResult.value = null
  try {
    const result = await testLLMConfig(currentConfigId.value)
    testResult.value = result
    if (result.ok) toast.success(`测试成功 (${result.latency_ms}ms)`)
    else toast.error(`测试失败: ${result.error || 'unknown'}`)
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '测试失败')
  } finally {
    testing.value = false
  }
}

// ── 提交 ───────────────────────────────────────────────────────────────
async function handleSubmit() {
  submitting.value = true
  try {
    const basePayload = {
      provider_display_name: formData.provider_display_name.trim(),
      model_display_name: formData.model_display_name.trim(),
      model_type: formData.model_type,
      description: formData.description?.trim() || null,
      base_url: formData.base_url?.trim() || null,
      api_key_env: formData.api_key_env?.trim() || null,
      api_version: formData.api_version?.trim() || null,
      region: formData.region?.trim() || null,
      auth_type: formData.auth_type,
      supports_reasoning: !!formData.supports_reasoning,
      supports_streaming: !!formData.supports_streaming,
      supports_vision: !!formData.supports_vision,
      supports_function: !!formData.supports_function,
      context_window: formData.context_window,
      max_input_tokens: formData.max_input_tokens,
      max_output_tokens: formData.max_output_tokens,
      default_parameters: formData.default_parameters || {},
      provider_extra: formData.provider_extra || {},
      extra_headers: formData.extra_headers,
    }

    if (isEditMode.value) {
      const updateData: LLMConfigUpdate = { ...basePayload }
      const response = await updateLLMConfig(
        currentProvider.value,
        currentModelName.value,
        updateData
      )
      if (response.success) {
        toast.success('LLM配置更新成功')
        closeDialog()
        loadLLMConfigs()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      const createData: LLMConfigCreate = {
        provider: formData.provider.trim(),
        model_name: formData.model_name.trim(),
        ...basePayload,
        is_enabled: formData.is_enabled ?? true,
      }
      const response = await createLLMConfig(createData)
      if (response.success) {
        toast.success('LLM配置创建成功')
        closeDialog()
        loadLLMConfigs()
      } else {
        toast.error(response.message || '创建失败')
      }
    }
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '操作失败')
  } finally {
    submitting.value = false
  }
}

async function handleEnable(item: LLMConfig) {
  try {
    const response = await enableLLMConfig(item.provider, item.model_name)
    if (response.success) {
      toast.success('LLM配置已启用')
      loadLLMConfigs()
    }
  } catch {
    toast.error('启用失败')
  }
}

async function handleDisable(item: LLMConfig) {
  try {
    const response = await disableLLMConfig(item.provider, item.model_name)
    if (response.success) {
      toast.success('LLM配置已禁用')
      loadLLMConfigs()
    }
  } catch {
    toast.error('禁用失败')
  }
}

onMounted(() => {
  loadAllProviders()
  loadLLMConfigs()
})
</script>
