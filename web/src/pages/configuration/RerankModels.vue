<template>
  <div class="flex flex-col h-full">
    <PageHead title="Rerank 模型管理" subtitle="二次精排，提升 top-k 召回质量">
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
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="6" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="rerankModels.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="6" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in rerankModels"
                :key="item.id"
                class="border-b border-gray-100 hover:bg-gray-50/50 transition-colors"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getProviderColorClass(item.provider)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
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
                    :class="item.is_enabled ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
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
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
          <h3 class="text-xl font-semibold text-gray-900">
            {{ isEditMode ? '编辑 Rerank 模型' : '新增 Rerank 模型' }}
          </h3>
          <button @click="closeDialog" type="button" class="text-gray-400 hover:text-gray-600 p-1 hover:bg-gray-100 rounded-lg">
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单内容区域 -->
        <div class="flex-1 overflow-y-auto px-6 py-6 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSubmit" class="space-y-6">

            <!-- 区块 A: 基础信息 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="grid grid-cols-2 gap-4">

                <!-- 供应商 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    供应商<span class="text-red-500 ml-1">*</span>
                  </label>
                  <select
                    v-if="!isEditMode"
                    v-model="selectedProviderKey"
                    @change="handleProviderPresetChange"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400"
                  >
                    <option value="">自定义 / 其他</option>
                    <option v-for="key in RERANK_PROVIDER_KEYS" :key="key" :value="key">
                      {{ RERANK_PROVIDER_EXAMPLES[key].display_name }}
                    </option>
                  </select>
                  <input
                    v-if="!isEditMode && !selectedProviderKey"
                    v-model="formData.provider"
                    type="text"
                    required
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400 mt-2"
                    placeholder="例如: jina"
                  />
                  <input
                    v-if="isEditMode"
                    v-model="formData.provider"
                    type="text"
                    disabled
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-gray-50 shadow-inner cursor-not-allowed"
                  />
                  <p v-if="isEditMode" class="text-xs text-gray-500 mt-1">供应商创建后不可修改</p>
                  <p v-if="!isEditMode && selectedProviderKey" class="text-xs text-gray-500 mt-1 font-mono">
                    {{ formData.provider }}
                  </p>
                </div>

                <!-- 模型名称 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    模型名称<span class="text-red-500 ml-1">*</span>
                  </label>
                  <input
                    v-model="formData.model_name"
                    type="text"
                    :disabled="isEditMode"
                    required
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm font-mono bg-white shadow-sm hover:border-gray-400 disabled:bg-gray-50 disabled:cursor-not-allowed"
                    :placeholder="currentPreset.model_example || '例如: jina-reranker-v2-base-multilingual'"
                  />
                  <p v-if="isEditMode" class="text-xs text-gray-500 mt-1">模型名称创建后不可修改</p>
                </div>

                <!-- 供应商显示名称 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    供应商显示名称<span class="text-red-500 ml-1">*</span>
                  </label>
                  <input
                    v-model="formData.provider_display_name"
                    type="text"
                    required
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400"
                    :placeholder="currentPreset.display_name || '例如: Jina AI'"
                  />
                </div>

                <!-- 模型显示名称 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    模型显示名称<span class="text-red-500 ml-1">*</span>
                  </label>
                  <input
                    v-model="formData.model_display_name"
                    type="text"
                    required
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400"
                    placeholder="例如: Jina Reranker v2"
                  />
                </div>

                <!-- 模型类型 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">模型类型</label>
                  <div class="flex items-center gap-4 h-10">
                    <label class="flex items-center gap-2 cursor-pointer">
                      <input v-model="formData.is_local" type="radio" :value="false" class="w-4 h-4 text-blue-600 focus:ring-blue-500" />
                      <span class="text-sm text-gray-700">云端模型</span>
                    </label>
                    <label class="flex items-center gap-2 cursor-pointer">
                      <input v-model="formData.is_local" type="radio" :value="true" class="w-4 h-4 text-blue-600 focus:ring-blue-500" />
                      <span class="text-sm text-gray-700">本地模型</span>
                    </label>
                  </div>
                </div>

                <!-- 认证方式 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">认证方式</label>
                  <select
                    v-model="formData.auth_type"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-sm bg-white shadow-sm hover:border-gray-400"
                  >
                    <option value="bearer">Bearer Token</option>
                    <option value="api_key">API Key</option>
                    <option value="none">无认证</option>
                  </select>
                </div>
              </div>

              <!-- 描述 -->
              <div class="mt-4">
                <label class="block text-sm font-medium text-gray-700 mb-2">描述</label>
                <textarea
                  v-model="formData.description"
                  rows="2"
                  class="w-full px-4 py-2.5 border border-gray-300 rounded-xl text-sm resize-none bg-white shadow-sm hover:border-gray-400"
                  placeholder="模型描述信息"
                ></textarea>
              </div>
            </div>

            <!-- 区块 B: 连接配置 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">连接配置</h4>
              <div class="grid grid-cols-1 gap-4">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    API 基础地址 (base_url)
                  </label>
                  <input
                    v-model="formData.base_url"
                    type="text"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl text-xs font-mono bg-white shadow-sm hover:border-gray-400"
                    :placeholder="currentPreset.base_url_default || '例如: https://api.jina.ai/v1'"
                  />
                  <p class="text-xs text-gray-500 mt-1">
                    本地模型填写本地服务地址；云端模型填写厂商 API 地址。API Key 等认证信息请通过环境变量配置，无需填写于此。
                  </p>
                </div>
              </div>
            </div>

            <!-- 区块 C: 参数配置 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <!-- 工具栏 -->
              <div class="flex items-center justify-between gap-2 flex-wrap mb-3">
                <div class="text-sm font-semibold text-gray-700">参数配置</div>
                <div class="flex items-center gap-2">
                  <!-- 填入示例下拉 -->
                  <div class="relative" v-click-outside="() => (showExampleMenu = false)">
                    <button
                      type="button"
                      class="px-3 py-1.5 text-xs font-medium text-white bg-blue-600 rounded hover:bg-blue-700 transition-colors"
                      @click="showExampleMenu = !showExampleMenu"
                    >
                      填入示例 ▾
                    </button>
                    <div
                      v-if="showExampleMenu"
                      class="absolute right-0 mt-1 min-w-[12rem] bg-white border border-gray-200 rounded-md shadow-lg z-50 py-1"
                    >
                      <button
                        v-for="key in RERANK_PROVIDER_KEYS"
                        :key="key"
                        type="button"
                        class="block w-full text-left px-3 py-2 text-xs hover:bg-gray-100"
                        @click="applyParameterExample(key)"
                      >
                        {{ RERANK_PROVIDER_EXAMPLES[key].display_name }}
                      </button>
                    </div>
                  </div>
                  <!-- 清空 -->
                  <button
                    type="button"
                    class="px-3 py-1.5 text-xs font-medium text-gray-700 bg-gray-100 rounded hover:bg-gray-200 transition-colors"
                    @click="clearParameters"
                  >
                    清空
                  </button>
                  <!-- 查看文档 -->
                  <a
                    v-if="currentDocsUrl"
                    :href="currentDocsUrl"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="px-3 py-1.5 text-xs font-medium text-gray-700 border border-gray-300 rounded hover:bg-gray-50 transition-colors"
                  >
                    查看文档 ↗
                  </a>
                </div>
              </div>

              <!-- 常见字段提示 -->
              <div v-if="showKnownFields && currentKnownFields.length" class="mb-3 p-3 bg-blue-50 border border-blue-200 rounded-lg text-xs">
                <div class="flex items-center justify-between mb-1.5">
                  <span class="font-medium text-blue-800">常见参数字段</span>
                  <button type="button" class="text-blue-600 hover:underline" @click="showKnownFields = false">收起</button>
                </div>
                <div v-for="f in currentKnownFields" :key="f.key" class="flex gap-2 py-0.5">
                  <code class="font-mono text-blue-700 min-w-[120px]">{{ f.key }}</code>
                  <span class="text-gray-500 min-w-[80px]">{{ f.type }}</span>
                  <span class="text-gray-600">— {{ f.description }}</span>
                </div>
              </div>
              <button
                v-if="!showKnownFields && currentKnownFields.length"
                type="button"
                class="text-xs text-blue-600 hover:underline mb-2"
                @click="showKnownFields = true"
              >
                展开该供应商常见字段说明
              </button>

              <div class="rounded-xl border border-gray-200 bg-white shadow-sm overflow-hidden">
                <JsonEditor
                  v-model="parametersJson"
                  label=""
                  hint="JSON 数组格式，每项需包含 name（参数名）和 value（参数值）字段"
                  :height="'240px'"
                  @error="handleJsonError"
                />
              </div>
              <p v-if="jsonError" class="mt-2 text-xs text-red-600">
                ⚠ 参数 JSON 格式错误，请修正后再保存
              </p>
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
              <button type="submit" :disabled="submitting || jsonError !== null" :title="jsonError ? '参数 JSON 格式错误，请先修正' : ''" class="rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md hover:from-blue-700 hover:to-blue-800 disabled:opacity-50 h-9">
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
  createRerankModel,
  disableRerankModel,
  enableRerankModel,
  getRerankModels,
  updateRerankModel,
  type RerankModel,
  type RerankModelCreate,
  type RerankModelUpdate,
  type PaginationResponse,
} from '@/services/configuration/rerankModelApi'
import PageHead from '@/components/ui/PageHead.vue'
import JsonEditor from '@/components/ui/JsonEditor.vue'
import { useToast } from '@/composables/useToast'
import { getProviderColorClass } from '@/utils/colorUtils'
import { Plus, X } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref } from 'vue'
import {
  RERANK_PROVIDER_EXAMPLES,
  RERANK_PROVIDER_KEYS,
  getRerankProviderExample,
} from '@/constants/rerankProviderExamples'

const toast = useToast()

// ── 列表 / 分页 ──────────────────────────────────────────────────────────
const rerankModels = ref<RerankModel[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)
const selectedProvider = ref<string>('')
const availableProviders = ref<Array<{ provider: string; displayName: string }>>([])

// ── 对话框 ────────────────────────────────────────────────────────────────
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
const currentProvider = ref('')
const currentModelName = ref('')

// ── 供应商预设 ────────────────────────────────────────────────────────────
const selectedProviderKey = ref('')
const showExampleMenu = ref(false)
const showKnownFields = ref(false)

const currentPreset = computed(() =>
  selectedProviderKey.value
    ? RERANK_PROVIDER_EXAMPLES[selectedProviderKey.value]
    : getRerankProviderExample(formData.provider)
)

const currentDocsUrl = computed(() =>
  selectedProviderKey.value
    ? RERANK_PROVIDER_EXAMPLES[selectedProviderKey.value].docs_url
    : getRerankProviderExample(formData.provider).docs_url
)

const currentKnownFields = computed(() =>
  selectedProviderKey.value
    ? RERANK_PROVIDER_EXAMPLES[selectedProviderKey.value].known_fields
    : getRerankProviderExample(formData.provider).known_fields
)

// ── 表单 ──────────────────────────────────────────────────────────────────
const formData = reactive<RerankModelCreate & { id?: number }>({
  provider: '',
  provider_display_name: '',
  model_name: '',
  model_display_name: '',
  description: null,
  is_local: false,
  base_url: null,
  auth_type: 'bearer',
  parameters: [],
  is_enabled: true,
})

const parametersJson = ref('[]')
const jsonError = ref<string | null>(null)

// ── 供应商预设切换 ─────────────────────────────────────────────────────────
function handleProviderPresetChange() {
  if (!selectedProviderKey.value) return
  const preset = RERANK_PROVIDER_EXAMPLES[selectedProviderKey.value]
  const hasExisting = formData.provider && formData.provider !== selectedProviderKey.value
  if (hasExisting && !confirm(`切换到 ${preset.display_name} 将覆盖当前已填写的供应商信息，确认切换？`)) {
    // 恢复到旧 provider 对应的合法 preset key（自定义供应商则为空字符串）
    selectedProviderKey.value =
      Object.keys(RERANK_PROVIDER_EXAMPLES).find(
        (k) => k.toLowerCase() === (formData.provider || '').toLowerCase()
      ) || ''
    return
  }
  formData.provider = selectedProviderKey.value
  if (!formData.provider_display_name || hasExisting) formData.provider_display_name = preset.display_name
  if (!formData.base_url || hasExisting) formData.base_url = preset.base_url_default || null
  formData.is_local = preset.is_local_default
  formData.auth_type = preset.auth_type_default
  showKnownFields.value = false
}

function applyParameterExample(key: string) {
  const preset = RERANK_PROVIDER_EXAMPLES[key]
  if (!preset) return
  const hasContent = parametersJson.value.trim() !== '[]' && parametersJson.value.trim() !== ''
  // 使用 selectedProviderKey 或 formData.provider 确认当前是否已设置供应商（含自定义供应商）
  const currentProvider = selectedProviderKey.value || formData.provider
  // 创建模式：供应商切换时提示
  const providerWillChange = !isEditMode.value && !!currentProvider && currentProvider !== key
  // 编辑模式：选择了不同供应商的示例时提醒参数可能不兼容（供应商本身不可变）
  const isEditCrossProvider =
    isEditMode.value &&
    !!formData.provider &&
    key.toLowerCase() !== formData.provider.toLowerCase()
  const parts: string[] = []
  if (hasContent) parts.push('已填写的参数将被覆盖')
  if (providerWillChange)
    parts.push(
      `供应商将从 ${RERANK_PROVIDER_EXAMPLES[selectedProviderKey.value]?.display_name ?? currentProvider} 切换为 ${preset.display_name}`,
    )
  if (isEditCrossProvider)
    parts.push(
      `当前供应商为 ${formData.provider}，所选示例来自 ${preset.display_name}，参数格式可能不兼容（供应商不可修改）`,
    )
  if (parts.length && !confirm(`${parts.join('，')}，确认继续？`)) {
    showExampleMenu.value = false
    return
  }
  parametersJson.value = JSON.stringify(preset.parameters_example, null, 2)
  // 编辑模式下仅更新参数，供应商字段创建后不可变
  if (!isEditMode.value) {
    selectedProviderKey.value = key
    formData.provider = key
    formData.provider_display_name = preset.display_name
    formData.base_url = preset.base_url_default || null
    formData.auth_type = preset.auth_type_default
    formData.is_local = preset.is_local_default
  }
  showExampleMenu.value = false
  jsonError.value = null
}

function clearParameters() {
  if (parametersJson.value.trim() === '[]' || parametersJson.value.trim() === '') return
  if (!confirm('确认清空所有参数？此操作不可撤销。')) return
  parametersJson.value = '[]'
  jsonError.value = null
}

// ── JSON 解析 ──────────────────────────────────────────────────────────────
function parseParameters(): any[] | null {
  const v = parametersJson.value.trim()
  if (!v) return []
  try {
    const parsed = JSON.parse(v)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return null
  }
}

function formatParameters(params: any): string {
  if (!params || (Array.isArray(params) && params.length === 0)) return '[]'
  try {
    return JSON.stringify(params, null, 2)
  } catch {
    return '[]'
  }
}

function handleJsonError(error: string | null) {
  jsonError.value = error
}

// ── 加载 ───────────────────────────────────────────────────────────────────
async function loadRerankModels() {
  loading.value = true
  try {
    const response = await getRerankModels(
      currentPage.value,
      pageSize.value,
      selectedProvider.value || undefined
    )
    if (response.success) {
      rerankModels.value = response.data.items
      pagination.value = response.data.pagination
    }
  } catch {
    toast.error('加载 Rerank 模型失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

async function loadAllProviders() {
  try {
    const response = await getRerankModels(1, 1000)
    if (response.success) {
      const map = new Map<string, string>()
      response.data.items.forEach((item) => {
        if (item.provider && !map.has(item.provider)) map.set(item.provider, item.provider_display_name)
      })
      availableProviders.value = Array.from(map.entries())
        .map(([provider, displayName]) => ({ provider, displayName }))
        .sort((a, b) => a.displayName.localeCompare(b.displayName, 'zh-CN'))
    }
  } catch {
    // 静默处理
  }
}

function handleProviderChange() {
  currentPage.value = 1
  loadRerankModels()
}

function clearFilter() {
  selectedProvider.value = ''
  currentPage.value = 1
  loadRerankModels()
}

function changePage(page: number) {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadRerankModels()
  }
}

// ── 对话框 ────────────────────────────────────────────────────────────────
function openCreateDialog() {
  isEditMode.value = false
  Object.assign(formData, {
    provider: '',
    provider_display_name: '',
    model_name: '',
    model_display_name: '',
    description: null,
    is_local: false,
    base_url: null,
    auth_type: 'bearer',
    parameters: [],
    is_enabled: true,
  })
  parametersJson.value = '[]'
  jsonError.value = null
  selectedProviderKey.value = ''
  showExampleMenu.value = false
  showKnownFields.value = false
  currentProvider.value = ''
  currentModelName.value = ''
  showDialog.value = true
}

function openEditDialog(item: RerankModel) {
  isEditMode.value = true
  Object.assign(formData, {
    id: item.id,
    provider: item.provider,
    provider_display_name: item.provider_display_name,
    model_name: item.model_name,
    model_display_name: item.model_display_name,
    description: item.description || null,
    is_local: item.is_local,
    base_url: item.base_url || null,
    auth_type: item.auth_type,
    parameters: item.parameters || [],
  })
  parametersJson.value = formatParameters(item.parameters)
  jsonError.value = null
  selectedProviderKey.value = Object.keys(RERANK_PROVIDER_EXAMPLES).find(
    (k) => k.toLowerCase() === item.provider.toLowerCase()
  ) || ''
  showExampleMenu.value = false
  showKnownFields.value = false
  currentProvider.value = item.provider
  currentModelName.value = item.model_name
  showDialog.value = true
}

function closeDialog() {
  showDialog.value = false
  submitting.value = false
  showExampleMenu.value = false
  jsonError.value = null
}

// ── 提交 ───────────────────────────────────────────────────────────────────
async function handleSubmit() {
  submitting.value = true
  try {
    const parameters = parseParameters()
    if (parameters === null) {
      toast.warning('参数配置格式不正确，请输入有效的 JSON 格式')
      submitting.value = false
      return
    }
    if (jsonError.value) {
      toast.warning('请先修复 JSON 格式错误')
      submitting.value = false
      return
    }

    if (isEditMode.value) {
      const updateData: RerankModelUpdate = {
        provider_display_name: formData.provider_display_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        description: formData.description?.trim() || null,
        is_local: formData.is_local,
        base_url: formData.base_url?.trim() || null,
        auth_type: formData.auth_type,
        parameters,
      }
      const response = await updateRerankModel(currentProvider.value, currentModelName.value, updateData)
      if (response.success) {
        toast.success('Rerank 模型更新成功')
        closeDialog()
        loadRerankModels()
        loadAllProviders()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      const providerValue = selectedProviderKey.value || formData.provider
      const createData: RerankModelCreate = {
        provider: providerValue.trim(),
        provider_display_name: formData.provider_display_name.trim(),
        model_name: formData.model_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        description: formData.description?.trim() || null,
        is_local: formData.is_local ?? false,
        base_url: formData.base_url?.trim() || null,
        auth_type: formData.auth_type || 'bearer',
        parameters,
        is_enabled: formData.is_enabled ?? true,
      }
      const response = await createRerankModel(createData)
      if (response.success) {
        toast.success('Rerank 模型创建成功')
        closeDialog()
        loadRerankModels()
        loadAllProviders()
      } else {
        toast.error(response.message || '创建失败')
      }
    }
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '操作失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

// ── 启用 / 禁用 ───────────────────────────────────────────────────────────
async function handleEnable(item: RerankModel) {
  try {
    const response = await enableRerankModel(item.provider, item.model_name)
    if (response.success) {
      toast.success('Rerank 模型已启用')
      loadRerankModels()
    } else {
      toast.error(response.message || '启用失败')
    }
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '启用失败')
  }
}

async function handleDisable(item: RerankModel) {
  try {
    const response = await disableRerankModel(item.provider, item.model_name)
    if (response.success) {
      toast.success('Rerank 模型已禁用')
      loadRerankModels()
    } else {
      toast.error(response.message || '禁用失败')
    }
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '禁用失败')
  }
}

onMounted(() => {
  loadAllProviders()
  loadRerankModels()
})

// 局部 click-outside 指令（全局类型扩展须置于此处以避免重复声明）
declare global {
  interface HTMLElement {
    _handleClick?: (event: MouseEvent) => void
  }
}

const vClickOutside = {
  mounted(el: HTMLElement, binding: { value: () => void }) {
    el._handleClick = (event: MouseEvent) => {
      if (!el.contains(event.target as Node)) binding.value()
    }
    document.addEventListener('click', el._handleClick)
  },
  unmounted(el: HTMLElement) {
    if (el._handleClick) document.removeEventListener('click', el._handleClick)
  },
}

</script>
