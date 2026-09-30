<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="评测任务" subtitle="启动 RAG 系统多维度指标评测，跟踪及分析历史任务进度">
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="loadRuns"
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
            发起评测
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <!-- 模式 Tab：六模式分区（跨模式指标不可直接对比），服务端分页 -->
      <div class="flex items-center gap-1 mb-3 flex-wrap">
        <button
          v-for="t in MODE_TABS"
          :key="t.value"
          class="px-3.5 py-1.5 rounded-t-lg text-sm font-medium border border-b-0 transition-colors"
          :class="activeTab === t.value
            ? 'bg-white text-indigo-700 border-indigo-200 shadow-sm'
            : 'bg-gray-50 text-gray-500 border-transparent hover:text-gray-700 hover:bg-gray-100'"
          @click="switchTab(t.value)"
        >
          {{ t.label }}
          <span class="ml-1.5 inline-flex items-center px-1.5 py-0.5 rounded-full text-[10px] font-semibold"
            :class="activeTab === t.value ? 'bg-indigo-100 text-indigo-700' : 'bg-gray-200 text-gray-500'">
            {{ modeCounts[t.value] ?? 0 }}
          </span>
        </button>
      </div>
      <div class="bg-white border border-gray-200 rounded-lg rounded-tl-none p-3 mb-3 text-xs text-gray-400">
        不同检索模式的指标不可直接对比（证据形态不同），趋势对照请按 Tab 分组；历史未标注运行已按混合检索归档。
      </div>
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
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">数据集</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">任务名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">模式</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">进度</th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">忠实度</span>
                  <span class="block text-xs text-gray-400 leading-tight">Faithfulness</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">答案相关性</span>
                  <span class="block text-xs text-gray-400 leading-tight">Answer Relevancy</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">上下文精确率</span>
                  <span class="block text-xs text-gray-400 leading-tight">Ctx Precision</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">上下文召回率</span>
                  <span class="block text-xs text-gray-400 leading-tight">Ctx Recall</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">RAGAS 综合分</span>
                  <span class="block text-xs text-gray-400 leading-tight">RAGAS Score</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">Token 用量</span>
                  <span class="block text-xs text-gray-400 leading-tight">单位：K</span>
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">完成时间</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm min-w-[200px]">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-for="run in runs" :key="run.id" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                <td class="h-12 px-4 align-middle text-sm text-gray-600 max-w-[140px] truncate" :title="setName(run.eval_set_id)">
                  {{ setName(run.eval_set_id) }}
                </td>
                <td class="h-12 px-4 align-middle text-sm max-w-[180px] truncate" :title="run.name || `运行 #${run.id}`">
                  {{ run.name || `运行 #${run.id}` }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span v-if="runMode(run)" class="inline-flex px-2 py-0.5 rounded-full text-xs font-semibold border" :class="runModeClass(runMode(run))">{{ runMode(run) }}</span>
                  <span v-else class="text-xs text-gray-300" title="G1a 前的旧运行，未归档模式（实际为编排默认）">—</span>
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
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_ragas_score" /></td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">
                  {{ (run.eval_tokens_used / 1000).toFixed(1) }}K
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
                      v-if="run.status === 'failed'"
                      @click="openRetry(run)"
                      :disabled="retryingId === run.id"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-amber-600 hover:text-amber-900 hover:underline disabled:opacity-50"
                    >
                      {{ retryingId === run.id ? '重试中' : '重试' }}
                    </button>
                    <button
                      @click="openDelete(run)"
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
        <!-- 分页 -->
        <div class="flex items-center justify-between px-4 py-2.5 border-t border-gray-100">
          <span class="text-xs text-gray-400">共 {{ total }} 条 · 第 {{ page }} / {{ totalPages || 1 }} 页 · 每页 {{ pageSize }} 条</span>
          <span class="flex gap-1">
            <button class="min-w-[28px] h-7 inline-flex items-center justify-center border border-gray-200 rounded-md bg-white text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed" :disabled="page <= 1" @click="page--; loadPage()">‹</button>
            <button
              v-for="p in pageButtons"
              :key="p"
              class="min-w-[28px] h-7 inline-flex items-center justify-center border rounded-md text-sm"
              :class="p === page ? 'bg-indigo-600 border-indigo-600 text-white' : 'bg-white border-gray-200 text-gray-500 hover:bg-gray-50'"
              @click="page = p; loadPage()"
            >
              {{ p }}
            </button>
            <button class="min-w-[28px] h-7 inline-flex items-center justify-center border border-gray-200 rounded-md bg-white text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed" :disabled="page >= totalPages" @click="page++; loadPage()">›</button>
          </span>
        </div>
      </div>
    </div>

    <!-- Detail drawer -->
    <EvalRunDetailDrawer
      :open="detailOpen"
      :run="selectedRun"
      :llm-list="llmList"
      :retrying="selectedRun ? retryingId === selectedRun.id : false"
      @close="detailOpen = false"
      @retry="openRetry"
    />

    <Dialog
      v-model:visible="retryOpen"
      title="确认重试"
      width="max-w-md"
      close-on-click-outside
    >
      <p class="text-sm text-gray-700">
        将清空「{{ retryTarget?.name || `#${retryTarget?.id}` }}」的本题结果，并按原题目重新执行。
      </p>
      <p v-if="retryError" class="mt-3 text-sm text-red-600">{{ retryError }}</p>
      <template #footer>
        <button
          type="button"
          class="px-5 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors disabled:opacity-50"
          :disabled="retryingId !== null"
          @click="retryOpen = false"
        >
          取消
        </button>
        <button
          type="button"
          class="px-6 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors"
          :disabled="retryingId !== null"
          @click="confirmRetry"
        >
          {{ retryingId !== null ? '重试中...' : '确认重试' }}
        </button>
      </template>
    </Dialog>

    <DeleteConfirmDialog
      v-model:visible="deleteOpen"
      :title="deleteTarget?.name || ''"
      :message="`确定要删除评测任务「${deleteTarget?.name || `#${deleteTarget?.id}`}」吗？`"
      :loading="deleting"
      :error="deleteError"
      @confirm="confirmDelete"
    />

    <!-- Create run modal -->
    <Teleport to="body">
      <div
        v-if="createOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="createOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-5xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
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
          <div class="px-6 py-5 overflow-y-auto space-y-4">

            <!-- Row 1: 运行名称 | 评测数据集 | 评估 LLM -->
            <div class="grid grid-cols-3 gap-4">
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">运行名称<span class="ml-1 text-gray-400 font-normal text-xs">（可选）</span></label>
                <input v-model="createForm.name"
                  class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white hover:border-gray-400"
                  placeholder="留空自动生成" />
              </div>
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">评测数据集 <span class="text-red-500">*</span></label>
                <select v-model="createForm.eval_set_id"
                  class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400">
                  <option :value="0" disabled>请选择数据集</option>
                  <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}（{{ s.item_count }} 题）</option>
                </select>
              </div>
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">
                  评测 LLM <span class="text-red-500">*</span>
                  <span class="ml-1 font-normal text-gray-400 text-xs">由问答编排统一配置</span>
                </label>
                <div
                  class="w-full px-3 py-2 border rounded-lg text-sm flex items-center justify-between gap-2"
                  :class="evalLlmConfigured
                    ? 'border-gray-200 bg-gray-50 text-gray-700'
                    : 'border-red-200 bg-red-50 text-red-600'"
                >
                  <span class="truncate">{{ evalLlmConfigured ? evalLlmLabel : '未配置' }}</span>
                  <span class="text-[11px] text-gray-400 shrink-0">只读</span>
                </div>
                <p v-if="!evalLlmConfigured" class="text-xs text-red-500">
                  尚未配置评测 LLM，请前往「问答编排 → 工具配置 → 评测 LLM」设置后再发起评测
                </p>
              </div>
            </div>

            <!-- Row 2: 知识库（3 列） -->
            <div class="flex flex-col gap-2.5 px-4 py-3.5 border border-gray-200 rounded-xl bg-gray-50/50">
              <p class="text-sm font-medium text-gray-700">知识库 <span class="text-red-500">*</span></p>
              <div class="grid grid-cols-3 gap-3">
                <div class="flex flex-col gap-1">
                  <label class="text-xs text-gray-500">向量数据库</label>
                  <select v-model="runVectorDbId"
                    class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400">
                    <option :value="0" disabled>请选择向量数据库</option>
                    <option v-for="db in vectorDbs" :key="db.id" :value="db.id">
                      {{ db.vector_db_display_name || db.vector_db_name }} ({{ db.provider }})
                    </option>
                  </select>
                </div>
                <div class="flex flex-col gap-1">
                  <label class="text-xs text-gray-500">知识库集合</label>
                  <select v-model="runCollectionName"
                    :disabled="loadingRunCollections || !runVectorDbId"
                    class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400 disabled:opacity-50">
                    <option value="" disabled>{{ loadingRunCollections ? '加载中...' : '请选择集合' }}</option>
                    <option v-for="col in runCollections" :key="col.name" :value="col.name">
                      {{ col.name }}{{ col.description ? ` (${col.description})` : '' }}
                    </option>
                  </select>
                </div>
                <div class="flex flex-col gap-1">
                  <label class="text-xs text-gray-500">Embedding 模型<span class="text-gray-400 ml-1">（自动匹配）</span></label>
                  <select v-model="runEmbeddingId"
                    class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400">
                    <option :value="0" disabled>请选择 Embedding</option>
                    <option v-for="emb in embList" :key="emb.id" :value="emb.id">
                      {{ emb.model_display_name || emb.model_name }}（{{ emb.provider }}）
                    </option>
                  </select>
                </div>
              </div>
            </div>

            <!-- Row 3: 抽样方式 + 抽样条数（自然宽度并排） -->
            <div class="flex items-start gap-6">
              <!-- 抽样方式 -->
              <div class="flex flex-col gap-1.5 shrink-0">
                <label class="text-sm font-medium text-gray-700">抽样方式</label>
                <div class="flex gap-2">
                  <button type="button"
                    :class="['px-4 py-2 text-sm font-medium rounded-lg border transition-colors whitespace-nowrap',
                      'bg-gray-900 text-white border-gray-900']">
                    随机抽样
                  </button>
                </div>
              </div>
              <!-- 分隔线 -->
              <div class="w-px bg-gray-200 mt-7 self-stretch"></div>
              <!-- 抽样条数 -->
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">抽样条数</label>
                <div class="flex gap-2">
                  <button v-for="n in SAMPLE_SIZES" :key="n" type="button" @click="createForm.sample_size = n"
                    :class="['w-12 py-2 text-sm font-medium rounded-lg border transition-colors',
                      createForm.sample_size === n
                        ? 'bg-gray-900 text-white border-gray-900'
                        : 'bg-white text-gray-700 border-gray-300 hover:border-gray-400']">
                    {{ n }}
                  </button>
                </div>
                <p class="text-xs text-gray-400">实际不超过数据集总量</p>
              </div>
            </div>

            <!-- 评测 Pipeline 说明 -->
            <div class="px-4 py-3 bg-blue-50 border border-blue-100 rounded-xl text-xs text-blue-700 space-y-1.5">
              <div class="flex items-center gap-1.5 font-semibold text-blue-800">
                <svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                </svg>
                评测 Pipeline 说明（轻量模式）
              </div>
              <div class="flex flex-wrap gap-x-4 gap-y-1">
                <div class="flex items-center gap-1">
                  <span class="w-1.5 h-1.5 rounded-full bg-green-500 shrink-0"></span>
                  <span class="text-green-700 font-medium">执行：</span>
                  <span>向量检索 · 精排 · LLM 生成答案</span>
                </div>
                <div class="flex items-center gap-1">
                  <span class="w-1.5 h-1.5 rounded-full bg-gray-400 shrink-0"></span>
                  <span class="text-gray-500 font-medium">跳过：</span>
                  <span class="text-gray-500">规划检索 · 查询扩展 · 生成自检</span>
                </div>
              </div>
              <p class="text-blue-600 leading-relaxed">跳过的节点在评测中意义有限，减少每题约 2–4 次 LLM 调用，提升吞吐并降低限流风险。</p>
            </div>

            <div v-if="createError" class="p-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg">
              {{ createError }}
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-3 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="createOpen = false"
              class="px-5 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              取消
            </button>
            <button
              @click="doCreate"
              :disabled="creating"
              class="px-6 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {{ creating ? '提交中...' : '发起' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import Dialog from '@/components/ui/Dialog.vue'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import { X, Plus, RefreshCw } from 'lucide-vue-next'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import EvalRunDetailDrawer from '@/components/eval/EvalRunDetailDrawer.vue'
import {
  listEvalRunsPaged, createEvalRun, deleteEvalRun, retryEvalRun, getEvalRun,
  listEvalSets,
} from '@/services/eval/evalApi'
import type { EvalRunRead, EvalSetRead } from '@/services/eval/evalApi'
import { fmtTime, statusLabel } from '@/utils/evalUtils'
import { getLLMConfigs } from '@/services/ai-config/llmConfigApi'
import { getEmbeddingModels } from '@/services/ai-config/embeddingModelApi'
import type { LLMConfig } from '@/services/ai-config/llmConfigApi'
import type { EmbeddingModel } from '@/services/ai-config/embeddingModelApi'
import { getVectorDatabases } from '@/services/ai-config/vectorDatabaseApi'
import type { VectorDatabase } from '@/services/ai-config/vectorDatabaseApi'
import { listCollections } from '@/services/pipeline/collectionApi'
import type { CollectionInfo } from '@/services/pipeline/collectionApi'
import { getQAConfigDefaults } from '@/services/qa-config/chatConfigApi'

const loading = ref(false)
const runs = ref<EvalRunRead[]>([])

// ── 检索模式维度（跨模式对比防误读：不同模式不可直接比指标）─────────
const runMode = (run: { collection_config?: { retrieval_mode?: string | null } | null }) =>
  (run.collection_config?.retrieval_mode || '').trim()

const RUN_MODE_CLASSES: Record<string, string> = {
  vector: 'bg-gray-100 text-gray-600 border-gray-200',
  hybrid: 'bg-blue-50 text-blue-700 border-blue-200',
  local: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  global: 'bg-violet-50 text-violet-700 border-violet-200',
  graph: 'bg-teal-50 text-teal-700 border-teal-200',
  mix: 'bg-amber-50 text-amber-700 border-amber-200',
}
const runModeClass = (mode: string) => RUN_MODE_CLASSES[mode] || 'bg-gray-100 text-gray-500 border-gray-200'


const evalSets = ref<EvalSetRead[]>([])
const detailOpen = ref(false)
const selectedRun = ref<EvalRunRead | null>(null)
const llmList = ref<LLMConfig[]>([])
const embList = ref<EmbeddingModel[]>([])
const vectorDbs = ref<VectorDatabase[]>([])
let pollTimer: ReturnType<typeof setInterval> | null = null

const setName = (setId: number) => {
  const s = evalSets.value.find(x => x.id === setId)
  return s ? s.name : `#${setId}`
}

// ─── Load & Poll ──────────────────────────────────────────────────────────
const MODE_TABS = [
  { value: 'vector', label: '向量检索' },
  { value: 'hybrid', label: '混合检索' },
  { value: 'local', label: '图局部检索' },
  { value: 'global', label: '图全局检索' },
  { value: 'graph', label: '图谱检索' },
  { value: 'mix', label: '综合检索' },
] as const
const activeTab = ref<string>('hybrid')
const page = ref(1)
const pageSize = 20
const total = ref(0)
const modeCounts = ref<Record<string, number>>({})
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const pageButtons = computed(() => {
  const out: number[] = []
  const start = Math.max(1, page.value - 2)
  const end = Math.min(totalPages.value, start + 4)
  for (let p = start; p <= end; p++) out.push(p)
  return out
})

function switchTab(mode: string) {
  if (activeTab.value === mode) return
  activeTab.value = mode
  page.value = 1
  loadPage()
}

const loadPage = async () => {
  loading.value = true
  try {
    const data = await listEvalRunsPaged({
      page: page.value,
      page_size: pageSize,
      retrieval_mode: activeTab.value,
    })
    runs.value = data.items
    total.value = data.total
    modeCounts.value = data.mode_counts ?? {}
  } finally {
    loading.value = false
  }
  schedulePolling()
}

const loadRuns = async () => {
  page.value = 1
  await loadPage()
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

const retryingId = ref<number | null>(null)
const retryOpen = ref(false)
const retryTarget = ref<EvalRunRead | null>(null)
const retryError = ref('')

const openRetry = (run: EvalRunRead) => {
  retryTarget.value = run
  retryError.value = ''
  retryOpen.value = true
}

const confirmRetry = async () => {
  const run = retryTarget.value
  if (!run) return
  retryError.value = ''
  retryingId.value = run.id
  try {
    const updated = await retryEvalRun(run.id)
    const idx = runs.value.findIndex(r => r.id === updated.id)
    if (idx !== -1) runs.value[idx] = updated
    if (selectedRun.value?.id === updated.id) selectedRun.value = updated
    retryOpen.value = false
    schedulePolling()
  } catch (e: any) {
    retryError.value = e?.response?.data?.detail || '重试失败'
  } finally {
    retryingId.value = null
  }
}

const deleteOpen = ref(false)
const deleteTarget = ref<EvalRunRead | null>(null)
const deleting = ref(false)
const deleteError = ref('')

const openDelete = (run: EvalRunRead) => {
  deleteTarget.value = run
  deleteError.value = ''
  deleteOpen.value = true
}

const confirmDelete = async () => {
  const run = deleteTarget.value
  if (!run) return
  deleteError.value = ''
  deleting.value = true
  try {
    await deleteEvalRun(run.id)
    runs.value = runs.value.filter(r => r.id !== run.id)
    if (selectedRun.value?.id === run.id) {
      selectedRun.value = null
      detailOpen.value = false
    }
    deleteOpen.value = false
    deleteTarget.value = null
  } catch (e: any) {
    deleteError.value = e?.response?.data?.detail || '删除失败'
  } finally {
    deleting.value = false
  }
}

// ─── Create run modal ─────────────────────────────────────────────────────
const createOpen = ref(false)
const creating = ref(false)
const createError = ref('')
const createForm = ref({
  name: '',
  eval_set_id: 0,
  sample_method: 'random' as const,
  sample_size: 10,
})

// 评测 LLM：来自问答编排/工具配置，发起页只读展示
const evalLlmId = ref<number | null>(null)
const evalLlmConfigured = computed(() => !!evalLlmId.value)
const evalLlmLabel = computed(() => {
  if (!evalLlmId.value) return ''
  const llm = llmList.value.find(l => l.id === evalLlmId.value)
  if (!llm) return `LLM #${evalLlmId.value}`
  const provider = llm.provider_display_name || llm.provider || ''
  const model = llm.model_display_name || llm.model_name || ''
  return provider ? `${provider} - ${model}` : model
})

// 发起评测弹窗内独立的知识库选择状态
const runVectorDbId = ref<number | ''>(0)
const runCollectionName = ref('')
const runCollections = ref<CollectionInfo[]>([])
const loadingRunCollections = ref(false)

const loadRunCollections = async (dbId: number | '') => {
  runCollectionName.value = ''
  runCollections.value = []
  if (!dbId) return
  const db = vectorDbs.value.find(d => d.id === dbId)
  if (!db) return
  loadingRunCollections.value = true
  try {
    const res = await listCollections(db.provider, db.vector_db_name, 1, 100)
    if (res.success && res.data) runCollections.value = res.data.items || []
  } catch { /* ignore */ } finally {
    loadingRunCollections.value = false
  }
}

// Embedding 模型选择（可选，按集合 dimension 自动匹配）
const runEmbeddingId = ref<number>(0)

// 选中集合后，按 dimension 自动匹配 Embedding 模型
const autoMatchEmbedding = (collectionName: string) => {
  const col = runCollections.value.find(c => c.name === collectionName)
  const dim = col?.dimension

  if (dim) {
    const matched = embList.value.find(e => e.dimensions?.includes(dim))
    if (matched) { runEmbeddingId.value = matched.id; return }
  }

  runEmbeddingId.value = embList.value[0]?.id || 0
}

const SAMPLE_SIZES = [1, 5, 10, 25, 50, 100, 200]

const openCreate = () => {
  createForm.value = {
    name: '',
    eval_set_id: evalSets.value[0]?.id ?? 0,
    sample_method: 'random',
    sample_size: 10,
  }
  runVectorDbId.value = 0
  runCollectionName.value = ''
  runCollections.value = []
  runEmbeddingId.value = embList.value[0]?.id || 0
  createError.value = ''
  createOpen.value = true
}

watch(runVectorDbId, (id) => loadRunCollections(id))
watch(runCollectionName, (name) => { if (name) autoMatchEmbedding(name) })

const doCreate = async () => {
  createError.value = ''
  if (!createForm.value.eval_set_id) { createError.value = '请选择评测数据集'; return }
  if (!runVectorDbId.value) { createError.value = '请选择向量数据库'; return }
  if (!runCollectionName.value) { createError.value = '请选择知识库集合'; return }
  if (!runEmbeddingId.value) { createError.value = '请选择 Embedding 模型'; return }
  if (!evalLlmConfigured.value) { createError.value = '尚未配置评测 LLM，请前往「问答编排 → 工具配置 → 评测 LLM」设置'; return }

  const db = vectorDbs.value.find(d => d.id === runVectorDbId.value)!
  const col = runCollections.value.find(c => c.name === runCollectionName.value)!
  const emb = embList.value.find(e => e.id === runEmbeddingId.value)!
  const dimension = col?.dimension || emb?.dimensions?.[0] || 1024

  creating.value = true
  try {
    const run = await createEvalRun({
      eval_set_id: createForm.value.eval_set_id,
      name: createForm.value.name || null,
      collection_config: {
        provider: db.provider,
        vector_db_name: db.vector_db_name,
        collection_name: col.name,
        embedding_provider: emb.provider,
        embedding_model: emb.model_name,
        dimension,
      },
      sample_method: createForm.value.sample_method,
      sample_size: createForm.value.sample_size,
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
  const [sets, llmResp, embResp, dbResp, qaCfgResp] = await Promise.all([
    listEvalSets(),
    getLLMConfigs(1, 200),
    getEmbeddingModels(1, 200),
    getVectorDatabases(1, 100),
    getQAConfigDefaults().catch(() => null),
  ])
  evalSets.value = sets
  llmList.value = llmResp.data.items
  embList.value = embResp.data.items
  vectorDbs.value = dbResp.data.items.filter((db: any) => db.enable)
  // 评测 LLM 只读引用：问答编排 → 工具配置 → 评测 LLM
  const evalCfg = (qaCfgResp as any)?.data?.fast_llm_config?.eval
  evalLlmId.value = typeof evalCfg?.llm_config_id === 'number' ? evalCfg.llm_config_id : null
  loadRuns()
})

onBeforeUnmount(() => { if (pollTimer) clearInterval(pollTimer) })
</script>

<style scoped>
/* 移除多余的旧原生 css 样式，使 tailwind 能顺利进行样式渲染 */
</style>
