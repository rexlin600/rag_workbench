<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="评测任务" subtitle="启动 RAG 系统多维度指标评测，跟踪及分析历史任务进度">
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            @click="configOpen = true"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors shadow-sm"
          >
            <Settings class="h-4 w-4" />
            评测配置
          </button>
          <button
            @click="openCreate"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors shadow-sm"
          >
            <Plus class="h-4 w-4" />
            发起评测
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <div v-if="loading" class="bg-white border border-gray-200 rounded-lg p-8 flex items-center justify-center text-gray-500 text-sm shadow-sm">
        <div class="flex items-center justify-center gap-2">
          <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
          <span>加载中...</span>
        </div>
      </div>
      <div v-else-if="!runs.length" class="bg-white border border-gray-200 rounded-lg p-8 text-center text-gray-500 text-sm shadow-sm">
        暂无运行记录，点击右上角「发起评测」开始
      </div>
      <div v-else class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm mb-6">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">数据集</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">进度</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Faithfulness</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Answer Relevancy</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Ctx Precision</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Ctx Recall</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Ans Correctness</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">Token 用量</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">完成时间</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-32">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-for="run in runs" :key="run.id" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                <td class="h-12 px-4 align-middle text-sm font-semibold text-gray-900 max-w-[180px] truncate" :title="run.name || `运行 #${run.id}`">
                  {{ run.name || `运行 #${run.id}` }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600 max-w-[140px] truncate" :title="setName(run.eval_set_id)">
                  {{ setName(run.eval_set_id) }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span :class="getStatusBadgeClass(run.status)" class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border">
                    {{ statusLabel(run.status) }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">
                  {{ run.scored_items }} / {{ run.total_items }}
                </td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_faithfulness" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_answer_relevancy" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_context_precision" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_context_recall" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_answer_correctness" /></td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">
                  {{ run.eval_tokens_used.toLocaleString() }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ run.finished_at ? fmtTime(run.finished_at) : '—' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-left">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openDetail(run)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-blue-600 hover:text-blue-900 hover:underline"
                    >
                      详情
                    </button>
                    <button
                      @click="doDelete(run)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-red-600 hover:text-red-900 hover:underline"
                    >
                      删除
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Detail drawer -->
    <EvalRunDetailDrawer :open="detailOpen" :run="selectedRun" @close="detailOpen = false" />

    <!-- Create run modal -->
    <Teleport to="body">
      <div
        v-if="createOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="createOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <h3 class="text-lg font-semibold text-gray-900">发起评测</h3>
            <button
              @click="createOpen = false"
              class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none"
            >
              <X class="h-5 w-5 text-gray-500" />
            </button>
          </div>

          <!-- 内容区 -->
          <div class="p-6 overflow-y-auto space-y-4">
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">评测数据集</label>
              <select
                v-model="createForm.eval_set_id"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
              >
                <option :value="0" disabled>请选择数据集</option>
                <option v-for="s in evalSets" :key="s.id" :value="s.id">
                  {{ s.name }}（{{ s.item_count }} 题）
                </option>
              </select>
            </div>
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">运行名称（可选）</label>
              <input
                v-model="createForm.name"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                placeholder="留空自动生成"
              />
            </div>
            <div
              v-if="createError"
              class="p-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg"
            >
              {{ createError }}
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-2 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="createOpen = false"
              class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              取消
            </button>
            <button
              @click="doCreate"
              :disabled="creating"
              class="px-4 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {{ creating ? '提交中...' : '发起' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Config modal -->
    <Teleport to="body">
      <div
        v-if="configOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="configOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <h3 class="text-lg font-semibold text-gray-900">评测配置</h3>
            <button
              @click="configOpen = false"
              class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none"
            >
              <X class="h-5 w-5 text-gray-500" />
            </button>
          </div>

          <!-- 内容区 -->
          <div class="p-6 overflow-y-auto space-y-4">
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">Judge LLM</label>
              <select
                v-model="configForm.llm_config_id"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
              >
                <option :value="0" disabled>请选择 LLM</option>
                <option v-for="llm in llmList" :key="llm.id" :value="llm.id">
                  {{ llm.model_display_name || llm.model_name }}
                </option>
              </select>
            </div>

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">Embedding 模型（用于 Answer Relevancy）</label>
              <select
                v-model="configForm.embedding_config_id"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
              >
                <option :value="null">不使用</option>
                <option v-for="emb in embList" :key="emb.id" :value="emb.id">
                  {{ emb.model_display_name || emb.model_name }}
                </option>
              </select>
            </div>

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">Embedding 维度</label>
              <input
                v-model.number="configForm.embedding_dimension"
                type="number"
                min="64"
                max="4096"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
              />
            </div>

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">知识库连接参数（JSON）</label>
              <textarea
                v-model="collectionConfigJson"
                rows="4"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm font-mono transition-all hover:border-gray-400"
                placeholder='{"provider":"milvus","vector_db_name":"default","collection_name":"docs","embedding_provider":"alibaba","embedding_model":"text-embedding-v3","dimension":1024}'
              />
              <span class="text-xs text-gray-500">
                评测时调用 QA 所需的知识库参数，须与知识问答页面保持一致
              </span>
            </div>

            <div
              v-if="configError"
              class="p-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg"
            >
              {{ configError }}
            </div>
            <div
              v-else-if="configSuccess"
              class="p-3 text-sm text-green-600 bg-green-50 border border-green-100 rounded-lg"
            >
              {{ configSuccess }}
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-2 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="configOpen = false"
              class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              关闭
            </button>
            <button
              @click="saveConfig"
              :disabled="savingConfig"
              class="px-4 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {{ savingConfig ? '保存中...' : '保存' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import { X, Settings, Plus } from 'lucide-vue-next'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import EvalRunDetailDrawer from '@/components/eval/EvalRunDetailDrawer.vue'
import {
  listEvalRuns, createEvalRun, deleteEvalRun, getEvalRun,
  listEvalSets, getEvalConfig, upsertEvalConfig,
} from '@/services/eval/evalApi'
import type { EvalRunRead, EvalSetRead } from '@/services/eval/evalApi'
import { fmtTime, statusLabel } from '@/utils/evalUtils'
import { getLLMConfigs } from '@/services/configuration/llmConfigApi'
import { getEmbeddingModels } from '@/services/configuration/embeddingModelApi'
import type { LLMConfig } from '@/services/configuration/llmConfigApi'
import type { EmbeddingModel } from '@/services/configuration/embeddingModelApi'

const loading = ref(false)
const runs = ref<EvalRunRead[]>([])
const evalSets = ref<EvalSetRead[]>([])
const detailOpen = ref(false)
const selectedRun = ref<EvalRunRead | null>(null)
let pollTimer: ReturnType<typeof setInterval> | null = null

const setName = (setId: number) => {
  const s = evalSets.value.find(x => x.id === setId)
  return s ? s.name : `#${setId}`
}

// ─── Load & Poll ──────────────────────────────────────────────────────────
const loadRuns = async () => {
  loading.value = true
  try { runs.value = await listEvalRuns() } finally { loading.value = false }
  schedulePolling()
}

const schedulePolling = () => {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
  if (runs.value.some(r => r.status === 'running' || r.status === 'pending')) {
    pollTimer = setInterval(pollRunning, 3000)
  }
}

const pollRunning = async () => {
  const active = runs.value.filter(r => r.status === 'running' || r.status === 'pending')
  if (!active.length) { clearInterval(pollTimer!); pollTimer = null; return }
  try {
    const results = await Promise.allSettled(active.map(r => getEvalRun(r.id)))
    results.forEach((result, i) => {
      if (result.status === 'rejected') {
        // 404 means the run was deleted while pending/running — remove it from the list
        runs.value = runs.value.filter(r => r.id !== active[i].id)
        if (selectedRun.value?.id === active[i].id) selectedRun.value = null
        return
      }
      const u = result.value
      const idx = runs.value.findIndex(r => r.id === u.id)
      if (idx !== -1) runs.value[idx] = u
      if (selectedRun.value?.id === u.id) selectedRun.value = u
    })
  } catch {
    // network error — skip this tick
  }
  if (!runs.value.some(r => r.status === 'running' || r.status === 'pending')) {
    clearInterval(pollTimer!); pollTimer = null
  }
}

// ─── Run actions ──────────────────────────────────────────────────────────
const openDetail = (run: EvalRunRead) => { selectedRun.value = run; detailOpen.value = true }

const doDelete = async (run: EvalRunRead) => {
  if (!confirm(`确认删除运行「${run.name || `#${run.id}`}」？`)) return
  await deleteEvalRun(run.id)
  runs.value = runs.value.filter(r => r.id !== run.id)
}

// ─── Create run modal ─────────────────────────────────────────────────────
const createOpen = ref(false)
const creating = ref(false)
const createError = ref('')
const createForm = ref({ eval_set_id: 0, name: '' })

const openCreate = () => { createForm.value = { eval_set_id: 0, name: '' }; createError.value = ''; createOpen.value = true }

const doCreate = async () => {
  createError.value = ''
  if (!createForm.value.eval_set_id) { createError.value = '请选择数据集'; return }
  creating.value = true
  try {
    const run = await createEvalRun({
      eval_set_id: createForm.value.eval_set_id,
      name: createForm.value.name || null,
    })
    runs.value.unshift(run)
    createOpen.value = false
    schedulePolling()
  } catch (e: any) {
    createError.value = e?.response?.data?.detail || '创建失败'
  } finally {
    creating.value = false
  }
}

// ─── Config modal ─────────────────────────────────────────────────────────
const configOpen = ref(false)
const savingConfig = ref(false)
const configError = ref('')
const configSuccess = ref('')
const llmList = ref<LLMConfig[]>([])
const embList = ref<EmbeddingModel[]>([])
const collectionConfigJson = ref('')
const configForm = ref({ llm_config_id: 0, embedding_config_id: null as number | null, embedding_dimension: 1024 })

const saveConfig = async () => {
  configError.value = ''
  configSuccess.value = ''
  if (!configForm.value.llm_config_id) { configError.value = '请选择 Judge LLM'; return }
  let collection_config: Record<string, unknown> | null = null
  if (collectionConfigJson.value.trim()) {
    try {
      collection_config = JSON.parse(collectionConfigJson.value)
    } catch {
      configError.value = '知识库参数 JSON 格式错误'
      return
    }
  }
  savingConfig.value = true
  try {
    await upsertEvalConfig({ ...configForm.value, collection_config })
    configSuccess.value = '保存成功'
  } catch (e: any) {
    configError.value = e?.response?.data?.detail || '保存失败'
  } finally {
    savingConfig.value = false
  }
}

const getStatusBadgeClass = (status: string) => {
  switch (status) {
    case 'pending': return 'bg-gray-100 text-gray-800 border-gray-200'
    case 'running': return 'bg-blue-50 text-blue-700 border-blue-100 animate-pulse'
    case 'done': return 'bg-green-50 text-green-700 border-green-100'
    case 'failed': return 'bg-red-50 text-red-700 border-red-100'
    default: return 'bg-gray-50 text-gray-700 border-gray-100'
  }
}

onMounted(async () => {
  const [sets, llmResp, embResp, evalCfg] = await Promise.all([
    listEvalSets(),
    getLLMConfigs(1, 200),
    getEmbeddingModels(1, 200),
    getEvalConfig(),
  ])
  evalSets.value = sets
  llmList.value = llmResp.data.items
  embList.value = embResp.data.items
  if (evalCfg) {
    configForm.value = {
      llm_config_id: evalCfg.llm_config_id,
      embedding_config_id: evalCfg.embedding_config_id,
      embedding_dimension: evalCfg.embedding_dimension,
    }
    collectionConfigJson.value = evalCfg.collection_config
      ? JSON.stringify(evalCfg.collection_config, null, 2)
      : ''
  }
  loadRuns()
})

onBeforeUnmount(() => { if (pollTimer) clearInterval(pollTimer) })
</script>

<style scoped>
/* 移除多余的旧原生 css 样式，使 tailwind 能顺利进行样式渲染 */
</style>
