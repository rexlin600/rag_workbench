<template>
  <Transition name="fade">
    <div v-if="open" class="drawer-mask" @click="emit('close')">
      <div class="drawer drawer-wide" @click.stop>
        <div class="drawer-head">
          <div class="drawer-badge"><ClipboardList :size="18" /></div>
          <div style="flex:1">
            <div class="t-section" style="margin:0">评测运行详情</div>
            <div class="t-caption" style="margin-top:2px">{{ run?.name || `运行 #${run?.id}` }}</div>
          </div>
          <button
            v-if="run?.status === 'failed'"
            class="btn btn-sm"
            :disabled="retrying"
            @click="emit('retry', run)"
          >
            {{ retrying ? '重试中' : '重试' }}
          </button>
          <button class="btn btn-ghost btn-sm" @click="emit('close')"><X :size="16" /></button>
        </div>

        <div class="drawer-body">
          <!-- Run summary -->
          <div v-if="run" class="run-summary">
            <div class="summary-row">
              <span class="t-eyebrow">状态</span>
              <span :class="['status-chip', `is-${run.status}`]">{{ statusLabel(run.status) }}</span>
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">进度</span>
              <span class="t-body">{{ run.scored_items }} / {{ run.total_items }}</span>
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">忠实度</span>
              <MetricScoreCell :value="run.avg_faithfulness" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">答案相关性</span>
              <MetricScoreCell :value="run.avg_answer_relevancy" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">上下文精确率</span>
              <MetricScoreCell :value="run.avg_context_precision" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">上下文召回率</span>
              <MetricScoreCell :value="run.avg_context_recall" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">RAGAS 综合分</span>
              <MetricScoreCell :value="run.avg_ragas_score" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">P95 延迟</span>
              <span class="t-body" :class="latencyClass">
                {{ run.p95_latency_ms != null ? (run.p95_latency_ms / 1000).toFixed(2) + ' s' : '—' }}
              </span>
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">引用覆盖率</span>
              <span class="t-body" :class="coverageClass">
                {{ run.citation_coverage != null ? (run.citation_coverage * 100).toFixed(1) + ' %' : '—' }}
              </span>
            </div>
          </div>

          <!-- 发起参数（创建时归档：知识库 / 抽样 / Judge / 检索快照） -->
          <div v-if="run" class="items-header" style="margin-top:12px">
            <span class="t-eyebrow">发起参数</span>
          </div>
          <div v-if="run" class="param-table">
            <template v-for="row in launchParamRows" :key="row.label">
              <span class="p-label">{{ row.label }}</span>
              <span class="p-value" :class="{ wide: row.wide }">{{ row.value }}</span>
            </template>
          </div>

          <!-- Items table -->
          <div class="items-header">
            <span class="t-eyebrow">逐题结果</span>
          </div>

          <div v-if="loading && !items.length" class="empty-hint">加载中...</div>
          <div v-else-if="!items.length" class="empty-hint">
            {{ isRunActive ? '评测进行中，已完成的题目会陆续出现…' : '暂无数据' }}
          </div>
          <div v-else class="items-list">
            <div v-for="item in items" :key="item.id" class="item-card">
              <div class="item-header" @click="toggleItem(item.id)">
                <div class="item-meta">
                  <span :class="['badge-status', itemStatus(item).cls]">{{ itemStatus(item).label }}</span>
                </div>
                <span class="item-question">{{ item.question }}</span>
                <div class="item-scores">
                  <MetricScoreCell :value="item.faithfulness" />
                  <MetricScoreCell :value="item.answer_relevancy" />
                  <MetricScoreCell :value="item.context_precision" />
                  <MetricScoreCell :value="item.context_recall" />
                  <MetricScoreCell :value="item.ragas_score" />
                </div>
                <ChevronDown :size="14" :class="['chevron', expandedItems.has(item.id) ? 'is-open' : '']" />
              </div>
              <div v-if="expandedItems.has(item.id)" class="item-body">
                <!-- 指标行 -->
                <div class="item-metrics">
                  <div class="item-metric-row"><span>忠实度</span><MetricScoreCell :value="item.faithfulness" /></div>
                  <div class="item-metric-row"><span>答案相关性</span><MetricScoreCell :value="item.answer_relevancy" /></div>
                  <div class="item-metric-row"><span>上下文精确率</span><MetricScoreCell :value="item.context_precision" /></div>
                  <div class="item-metric-row"><span>上下文召回率</span><MetricScoreCell :value="item.context_recall" /></div>
                  <div class="item-metric-row"><span>RAGAS 综合分</span><MetricScoreCell :value="item.ragas_score" /></div>
                  <div class="item-metric-row">
                    <span>QA 耗时</span>
                    <span class="t-body">{{ item.qa_latency_ms != null ? (item.qa_latency_ms / 1000).toFixed(2) + ' s' : '—' }}</span>
                  </div>
                  <div class="item-metric-row">
                    <span>引用</span>
                    <span class="t-body">
                      <template v-if="item.citation_markers != null">
                        {{ item.citation_markers }} 个标记
                        <span :style="{ color: item.citation_valid ? '#16a34a' : '#dc2626', marginLeft: '4px' }">
                          {{ item.citation_valid ? '有效' : '无有效引用' }}
                        </span>
                      </template>
                      <template v-else>—</template>
                    </span>
                  </div>
                </div>
                <!-- 问题 -->
                <div class="item-field">
                  <span class="t-eyebrow">问题</span>
                  <div class="item-text">{{ item.question }}</div>
                </div>
                <!-- 参考答案（纯文本） -->
                <div class="item-field">
                  <span class="t-eyebrow">参考答案</span>
                  <div class="item-text">{{ item.ground_truth }}</div>
                </div>
                <!-- 生成答案（Markdown 渲染） -->
                <div class="item-field">
                  <span class="t-eyebrow">生成答案</span>
                  <div v-if="item.generated_answer"
                    class="item-text prose-answer"
                    v-html="renderMd(item.generated_answer)" />
                  <div v-else class="item-text" style="color:#9ca3af">（未生成）</div>
                </div>
                <!-- 检索上下文 -->
                <div v-if="item.retrieved_contexts?.length" class="item-field">
                  <span class="t-eyebrow">检索上下文（{{ item.retrieved_contexts.length }}）</span>
                  <div class="ctx-list">
                    <div v-for="(ctx, i) in item.retrieved_contexts" :key="i" class="ctx-card">
                      <span class="ctx-idx">#{{ i + 1 }}</span>
                      <div class="item-text">{{ ctx }}</div>
                    </div>
                  </div>
                </div>
                <!-- 错误信息 -->
                <div v-if="item.error_message" class="item-field">
                  <span class="t-eyebrow" style="color:#dc2626">错误原因</span>
                  <div class="item-text" style="color:#dc2626;font-size: var(--text-base)">{{ item.error_message }}</div>
                </div>
              </div>
            </div>
          </div>

          <!-- Pagination -->
          <div v-if="total > pageSize" class="pagination">
            <button class="btn btn-ghost btn-sm" :disabled="page <= 1" @click="page--; loadItems()">上一页</button>
            <span class="t-caption">{{ page }} / {{ Math.ceil(total / pageSize) }}</span>
            <button class="btn btn-ghost btn-sm" :disabled="page * pageSize >= total" @click="page++; loadItems()">下一页</button>
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import { ref, watch, computed, onBeforeUnmount } from 'vue'
import { marked } from 'marked'
import { X, ClipboardList, ChevronDown } from 'lucide-vue-next'

marked.setOptions({ breaks: true, gfm: true })

const renderMd = (text: string | null | undefined): string => {
  if (!text) return ''
  return marked.parse(text) as string
}
import MetricScoreCell from './MetricScoreCell.vue'
import { listEvalRunItems } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalRunItemRead } from '@/services/eval/evalApi'
import type { LLMConfig } from '@/services/ai-config/llmConfigApi'
import type { PromptTemplate } from '@/services/ai-config/promptTemplateApi'
import { statusLabel } from '@/utils/evalUtils'

const props = defineProps<{
  open: boolean
  run: EvalRunRead | null
  llmList?: LLMConfig[]
  templateList?: PromptTemplate[]
  retrying?: boolean
}>()

const llmName = (id: number | null | undefined): string => {
  if (!id || !props.llmList?.length) return id ? `#${id}` : '—'
  const m = props.llmList.find(l => l.id === id)
  return m ? (m.model_display_name || m.model_name) : `#${id}`
}

const templateName = (id: number | null | undefined): string => {
  if (!id) return '—'
  const t = props.templateList?.find(x => x.id === id)
  return t ? `${t.template_name}（#${id}）` : `#${id}`
}

// Judge 参数展示：扁平化一层（provider_extra.enable_thinking=…），跳过空值，
// 更深层对象用紧凑 JSON，避免出现 [object Object] / 原始 null
const formatJudgeParams = (params: Record<string, unknown>): string => {
  const parts: string[] = []
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === '') continue
    if (typeof v === 'object') {
      for (const [k2, v2] of Object.entries(v as Record<string, unknown>)) {
        if (v2 === null || v2 === undefined || v2 === '') continue
        parts.push(`${k}.${k2}=${typeof v2 === 'object' ? JSON.stringify(v2) : String(v2)}`)
      }
    } else {
      parts.push(`${k}=${String(v)}`)
    }
  }
  return parts.join(' · ')
}

// ── 发起参数表：创建时归档的完整运行参数（紧凑 label/value 两对一行） ──
const MODE_LABELS: Record<string, string> = {
  vector: '向量检索', hybrid: '混合检索', local: '图局部检索',
  global: '图全局检索', graph: '图谱检索', mix: '综合检索',
}
const SAMPLE_METHOD_LABELS: Record<string, string> = { random: '随机抽样' }

const fmtVal = (v: unknown): string => (v === null || v === undefined || v === '' ? '—' : String(v))
const fmtBool = (v: unknown): string => (v === true ? '开' : v === false ? '关' : '—')

interface ParamRow { label: string; value: string; wide?: boolean }

const launchParamRows = computed<ParamRow[]>(() => {
  const run = props.run
  if (!run) return []
  const rows: ParamRow[] = []
  const cc: any = run.collection_config || {}

  const mode = (cc.retrieval_mode || '').trim()
  rows.push({
    label: '检索模式',
    value: mode ? `${MODE_LABELS[mode] || mode}（${mode}）` : '—',
  })
  const sc: any = run.sample_config || {}
  rows.push({
    label: '抽样',
    value: sc.method ? `${SAMPLE_METHOD_LABELS[sc.method] || sc.method} ${fmtVal(sc.size)} 条` : '—',
  })
  rows.push({
    label: '知识库集合',
    value: cc.collection_name
      ? `${cc.collection_name}（${cc.provider} · ${cc.vector_db_name}）`
      : '—',
    wide: true,
  })
  rows.push({
    label: 'Embedding',
    value: cc.embedding_model
      ? `${cc.embedding_model}（${cc.embedding_provider} · dim=${fmtVal(cc.dimension)}）`
      : '—',
    wide: true,
  })
  rows.push({ label: '评估 LLM', value: llmName(run.llm_config_id), wide: true })
  const judgeParams = run.judge_llm_parameters
  const judgeParamsText = judgeParams && typeof judgeParams === 'object'
    ? formatJudgeParams(judgeParams as Record<string, unknown>)
    : ''
  if (judgeParamsText) {
    rows.push({ label: 'Judge 参数', value: judgeParamsText, wide: true })
  }
  if (run.judge_prompt_template_id) {
    rows.push({ label: '评测提示词模板', value: templateName(run.judge_prompt_template_id), wide: true })
  }

  // 检索参数快照（执行期按此覆盖实时编排；NULL = 旧 run 跟随编排）
  const snap: any = run.retrieval_snapshot
  if (!snap || typeof snap !== 'object' || !Object.keys(snap).length) {
    rows.push({ label: '检索参数', value: '跟随问答编排（创建时未快照）', wide: true })
    return rows
  }
  const rerankOn = snap.enable_rerank === true
  const parentOn = snap.enable_parent_context === true
  rows.push({ label: '召回窗口', value: fmtVal(snap.retrieve_n) })
  rows.push({ label: '进模型条数', value: fmtVal(snap.top_k) })
  if (snap.similarity_threshold !== null && snap.similarity_threshold !== undefined) {
    rows.push({ label: '相似度阈值', value: fmtVal(snap.similarity_threshold) })
  }
  rows.push({
    label: '精排',
    value: rerankOn && snap.rerank_model_id
      ? `开 · 模型 #${snap.rerank_model_id}`
      : fmtBool(snap.enable_rerank),
  })
  if (rerankOn) {
    rows.push({ label: '精排保留数', value: fmtVal(snap.rerank_top_n) })
    if (snap.rerank_threshold !== null && snap.rerank_threshold !== undefined) {
      rows.push({ label: '精排阈值', value: fmtVal(snap.rerank_threshold) })
    }
  }
  rows.push({ label: '稀疏锚点数', value: fmtVal(snap.sparse_quota_terms) })
  rows.push({ label: '锚点保底条数', value: fmtVal(snap.sparse_quota_top_k) })
  rows.push({ label: '图展开跳数', value: fmtVal(snap.graph_max_hops) })
  rows.push({ label: '图证据块上限', value: fmtVal(snap.graph_result_limit) })
  rows.push({ label: '父子块注入', value: fmtBool(snap.enable_parent_context) })
  if (parentOn) {
    rows.push({ label: '父块注入模式', value: snap.parent_inject_mode === 'full' ? '全文' : '窗口' })
    if (snap.parent_window_tokens !== null && snap.parent_window_tokens !== undefined) {
      rows.push({ label: '父块窗口', value: `${snap.parent_window_tokens} tokens` })
    }
    if (snap.parent_max_tokens !== null && snap.parent_max_tokens !== undefined) {
      rows.push({ label: '父块全文上限', value: `${snap.parent_max_tokens} tokens` })
    }
  }
  return rows
})
const emit = defineEmits<{ close: []; retry: [run: EvalRunRead] }>()

const items = ref<EvalRunItemRead[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 50
const loading = ref(false)
const expandedItems = ref<Set<number>>(new Set())
let itemPollTimer: ReturnType<typeof setInterval> | null = null

const isRunActive = computed(() => {
  const s = props.run?.status
  return s === 'running' || s === 'pending'
})

// 基线门槛：P95 ≤ 6s、引用覆盖率 ≥ 80%（CHANGELOG）
const latencyClass = computed(() => {
  const v = props.run?.p95_latency_ms
  if (v == null) return ''
  return v <= 6000 ? 'text-green-600' : 'text-red-600'
})
const coverageClass = computed(() => {
  const v = props.run?.citation_coverage
  if (v == null) return ''
  return v >= 0.8 ? 'text-green-600' : 'text-red-600'
})

const ITEM_METRIC_KEYS: Array<keyof EvalRunItemRead> = [
  'faithfulness', 'answer_relevancy', 'context_precision', 'context_recall',
]

const itemStatus = (item: EvalRunItemRead): { label: string; cls: string } => {
  const states: Record<EvalRunItemRead['status'], { label: string; cls: string }> = {
    pending_answer: { label: '待回答', cls: 'is-pending' },
    pending_score: { label: '待评分', cls: 'is-pending' },
    scored: { label: '已评分', cls: 'is-scored' },
    error: { label: '异常', cls: 'is-failed' },
    timeout: { label: '超时', cls: 'is-timeout' },
  }
  // 兼容尚未完成迁移的历史行，不能让展示层把错误误标为待评分。
  if (item.error_message) return item.status === 'timeout' ? states.timeout : states.error
  return states[item.status] || (ITEM_METRIC_KEYS.some(k => item[k] != null) ? states.scored : states.pending_answer)
}

const toggleItem = (id: number) => {
  if (expandedItems.value.has(id)) expandedItems.value.delete(id)
  else expandedItems.value.add(id)
}

const loadItems = async (silent = false) => {
  if (!props.run) return
  if (!silent) loading.value = true
  try {
    const resp = await listEvalRunItems(props.run.id, { page: page.value, page_size: pageSize })
    items.value = resp.items
    total.value = resp.total
  } catch {
    // 运行中轮询失败时保留当前列表
  } finally {
    if (!silent) loading.value = false
  }
}

const stopItemPoll = () => {
  if (itemPollTimer) {
    clearInterval(itemPollTimer)
    itemPollTimer = null
  }
}

const startItemPoll = () => {
  stopItemPoll()
  if (!props.open || !isRunActive.value) return
  itemPollTimer = setInterval(() => {
    loadItems(true)
  }, 2000)
}

watch(() => props.open, (v) => {
  if (v) {
    page.value = 1
    expandedItems.value.clear()
    loadItems().then(() => startItemPoll())
  } else {
    stopItemPoll()
  }
})

watch(isRunActive, (active) => {
  if (props.open && active) startItemPoll()
  else stopItemPoll()
})

watch(() => props.run?.scored_items, () => {
  if (props.open) loadItems(true)
})

onBeforeUnmount(stopItemPoll)
</script>

<style scoped>
@import '@/assets/eval-shared.css';

.fade-enter-active, .fade-leave-active { transition: opacity 0.15s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

.drawer-wide { width: min(780px, 95vw); }

.run-summary { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 12px; padding: 12px; background: var(--c-surface-2, #f8f9fa); border-radius: 8px; }
.summary-row { display: flex; flex-direction: column; gap: 4px; }

/* 发起参数表：label/value 两对一行，wide 行独占整行；紧凑行高与字号 */
.param-table {
  display: grid;
  grid-template-columns: max-content 1fr max-content 1fr;
  border: 1px solid var(--c-border, #e5e7eb);
  border-radius: 8px;
  overflow: hidden;
  font-size: var(--text-xs);
  background: #fff;
}
.param-table > :nth-child(-n+2) { border-top: none; }
.p-label {
  padding: 5px 10px;
  color: var(--c-text-2, #6b7280);
  background: var(--c-surface-2, #f8f9fa);
  border-top: 1px solid var(--c-border, #e5e7eb);
  font-weight: 500;
  white-space: nowrap;
}
.p-value {
  padding: 5px 10px;
  border-top: 1px solid var(--c-border, #e5e7eb);
  word-break: break-all;
  color: var(--c-text-1, #111827);
}
.p-value.wide { grid-column: span 3; }

.items-header { display: flex; align-items: baseline; gap: 8px; margin-top: 16px; margin-bottom: 8px; }

.items-list { display: flex; flex-direction: column; gap: 8px; }
.item-card  { border: 1px solid var(--c-border, #e5e7eb); border-radius: 8px; overflow: hidden; }
.item-header { display: flex; align-items: center; gap: 8px; padding: 10px 12px; cursor: pointer; user-select: none; }
.item-header:hover { background: var(--c-surface-2, #f8f9fa); }
.item-meta   { display: flex; gap: 4px; flex-shrink: 0; }
.item-question { flex: 1; font-size: var(--text-base); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.item-scores { display: flex; gap: 4px; }
.chevron { transition: transform 0.2s; }
.chevron.is-open { transform: rotate(180deg); }
.item-body  { padding: 12px; border-top: 1px solid var(--c-border, #e5e7eb); display: flex; flex-direction: column; gap: 10px; }
.item-metrics { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; padding: 10px; background: var(--c-surface-2, #f8f9fa); border-radius: 6px; }
.item-metric-row { display: flex; flex-direction: column; gap: 4px; align-items: center; font-size: var(--text-xs); color: var(--c-text-2, #6b7280); font-weight: 500; }
.item-field { display: flex; flex-direction: column; gap: 4px; }
.item-text  { font-size: var(--text-base); line-height: 1.6; white-space: pre-wrap; word-break: break-word; }

/* Markdown 渲染区域 */
.prose-answer { white-space: normal; }
.prose-answer :deep(h1),
.prose-answer :deep(h2),
.prose-answer :deep(h3) { font-size: var(--text-md); font-weight: 600; margin: 10px 0 4px; color: #111827; }
.prose-answer :deep(p)  { margin: 0 0 6px; }
.prose-answer :deep(ul),
.prose-answer :deep(ol) { padding-left: 18px; margin: 4px 0 8px; }
.prose-answer :deep(li) { margin: 2px 0; }
.prose-answer :deep(strong) { font-weight: 600; color: #111827; }
.prose-answer :deep(code)   { background: #f3f4f6; border-radius: 3px; padding: 1px 4px; font-size: var(--text-base); }
.prose-answer :deep(blockquote) { border-left: 3px solid #d1d5db; padding-left: 10px; color: #6b7280; margin: 6px 0; }

.pagination { display: flex; align-items: center; justify-content: center; gap: 12px; margin-top: 16px; }
.empty-hint { text-align: center; padding: 24px; color: #9ca3af; font-size: var(--text-base); }

.badge-status {
  padding: 1px 7px; border-radius: 999px; font-size: var(--text-xs); font-weight: 600; flex-shrink: 0;
}
.badge-status.is-pending { background: #eff6ff; color: #2563eb; }
.badge-status.is-scored { background: #ecfdf5; color: #059669; }
.badge-status.is-failed { background: #fef2f2; color: #dc2626; }
.badge-status.is-timeout { background: #fff7ed; color: #c2410c; }

.ctx-list { display: flex; flex-direction: column; gap: 8px; max-height: 320px; overflow-y: auto; }
.ctx-card {
  padding: 8px 10px; background: var(--c-surface-2, #f8f9fa); border-radius: 6px;
  display: flex; flex-direction: column; gap: 4px;
}
.ctx-idx { font-size: var(--text-xs); color: #9ca3af; font-weight: 600; }
</style>
