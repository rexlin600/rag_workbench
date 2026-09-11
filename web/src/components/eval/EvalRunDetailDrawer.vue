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
              <span class="t-eyebrow">Faithfulness</span>
              <MetricScoreCell :value="run.avg_faithfulness" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">Ans Relevancy</span>
              <MetricScoreCell :value="run.avg_answer_relevancy" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">Ctx Precision</span>
              <MetricScoreCell :value="run.avg_context_precision" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">Ctx Recall</span>
              <MetricScoreCell :value="run.avg_context_recall" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">Ans Correctness</span>
              <MetricScoreCell :value="run.avg_answer_correctness" />
            </div>
          </div>

          <!-- 任务配置摘要 -->
          <div v-if="run && (run.llm_config_id || run.collection_config)" class="run-summary" style="margin-top:12px">
            <div v-if="run.llm_config_id" class="summary-row" style="grid-column:1/-1">
              <span class="t-eyebrow">评估 LLM</span>
              <span class="t-body">{{ llmName(run.llm_config_id) }}</span>
            </div>
            <template v-if="run.collection_config">
              <div class="summary-row" style="grid-column:1/-1">
                <span class="t-eyebrow">知识库集合</span>
                <span class="t-body">{{ run.collection_config.collection_name }}
                  <span class="t-caption" style="color:#9ca3af;margin-left:6px">
                    {{ run.collection_config.vector_db_name }} · {{ run.collection_config.provider }}
                  </span>
                </span>
              </div>
              <div class="summary-row" style="grid-column:1/-1">
                <span class="t-eyebrow">Embedding 模型</span>
                <span class="t-body">{{ run.collection_config.embedding_model }}
                  <span class="t-caption" style="color:#9ca3af;margin-left:6px">
                    {{ run.collection_config.embedding_provider }} · dim={{ run.collection_config.dimension }}
                  </span>
                </span>
              </div>
            </template>
          </div>

          <!-- Filters -->
          <div v-if="categories.length || difficulties.length" class="filter-bar">
            <template v-if="categories.length">
              <button
                v-for="c in categories" :key="c"
                :class="['filter-chip', filterCategory === c ? 'is-active' : '']"
                @click="toggleFilter('category', c)"
              >{{ c }}</button>
            </template>
            <span v-if="categories.length && difficulties.length" class="filter-sep" />
            <template v-if="difficulties.length">
              <button
                v-for="d in difficulties" :key="d"
                :class="['filter-chip diff-chip', filterDifficulty === d ? 'is-active' : '', `diff-${d}`]"
                @click="toggleFilter('difficulty', d)"
              >{{ d }}</button>
            </template>
            <button v-if="filterCategory || filterDifficulty" class="filter-chip clear-chip" @click="clearFilters">
              × 清除
            </button>
          </div>

          <!-- Items table -->
          <div class="items-header">
            <span class="t-eyebrow">逐题结果</span>
            <span v-if="filterCategory || filterDifficulty" class="t-caption" style="color:var(--c-text-2,#6b7280)">
              {{ total }} 题匹配
            </span>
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
                  <span v-if="item.category" class="badge-category">{{ item.category }}</span>
                  <span v-if="item.difficulty" :class="['badge-diff', `diff-${item.difficulty}`]">{{ item.difficulty }}</span>
                </div>
                <span class="item-question">{{ item.question }}</span>
                <div class="item-scores">
                  <MetricScoreCell :value="item.faithfulness" />
                  <MetricScoreCell :value="item.answer_relevancy" />
                  <MetricScoreCell :value="item.context_precision" />
                  <MetricScoreCell :value="item.context_recall" />
                  <MetricScoreCell :value="item.answer_correctness" />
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
                  <div class="item-metric-row"><span>答案正确性</span><MetricScoreCell :value="item.answer_correctness" /></div>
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
import { listEvalRunItems, getEvalRunFilterOptions } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalRunItemRead } from '@/services/eval/evalApi'
import type { LLMConfig } from '@/services/ai-config/llmConfigApi'
import { statusLabel } from '@/utils/evalUtils'

const props = defineProps<{
  open: boolean
  run: EvalRunRead | null
  llmList?: LLMConfig[]
  retrying?: boolean
}>()

const llmName = (id: number | null | undefined): string => {
  if (!id || !props.llmList?.length) return id ? `#${id}` : '—'
  const m = props.llmList.find(l => l.id === id)
  return m ? (m.model_display_name || m.model_name) : `#${id}`
}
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

const ITEM_METRIC_KEYS: Array<keyof EvalRunItemRead> = [
  'faithfulness', 'answer_relevancy', 'context_precision', 'context_recall', 'answer_correctness',
]

const itemStatus = (item: EvalRunItemRead): { label: string; cls: string } => {
  if (item.error_message) return { label: '异常', cls: 'is-failed' }
  if (ITEM_METRIC_KEYS.some(k => item[k] != null)) return { label: '已评分', cls: 'is-scored' }
  return { label: '待评分', cls: 'is-pending' }
}

// 过滤器
const filterCategory = ref<string>('')
const filterDifficulty = ref<string>('')
const categories = ref<string[]>([])
const difficulties = ref<string[]>([])

const toggleItem = (id: number) => {
  if (expandedItems.value.has(id)) expandedItems.value.delete(id)
  else expandedItems.value.add(id)
}

const toggleFilter = (type: 'category' | 'difficulty', val: string) => {
  if (type === 'category') {
    filterCategory.value = filterCategory.value === val ? '' : val
  } else {
    filterDifficulty.value = filterDifficulty.value === val ? '' : val
  }
  page.value = 1
  loadItems()
}

const clearFilters = () => {
  filterCategory.value = ''
  filterDifficulty.value = ''
  page.value = 1
  loadItems()
}

const loadFilterOptions = async () => {
  if (!props.run) return
  const opts = await getEvalRunFilterOptions(props.run.id)
  categories.value = opts.categories
  difficulties.value = opts.difficulties
}

const loadItems = async (silent = false) => {
  if (!props.run) return
  if (!silent) loading.value = true
  try {
    const params: Record<string, any> = { page: page.value, page_size: pageSize }
    if (filterCategory.value) params.category = filterCategory.value
    if (filterDifficulty.value) params.difficulty = filterDifficulty.value
    const resp = await listEvalRunItems(props.run.id, params)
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
    loadFilterOptions()
  }, 2000)
}

watch(() => props.open, (v) => {
  if (v) {
    page.value = 1
    filterCategory.value = ''
    filterDifficulty.value = ''
    expandedItems.value.clear()
    Promise.all([loadFilterOptions(), loadItems()]).then(() => startItemPoll())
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

/* 过滤器 */
.filter-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 14px; }
.filter-sep { width: 1px; height: 18px; background: var(--c-border, #e5e7eb); margin: 0 2px; }
.filter-chip {
  padding: 3px 10px; border-radius: 999px; font-size: var(--text-base); font-weight: 500; cursor: pointer;
  border: 1px solid var(--c-border, #e5e7eb); background: transparent; color: var(--c-text-2, #6b7280);
  transition: all 0.1s;
}
.filter-chip:hover { border-color: #6366f1; color: #6366f1; }
.filter-chip.is-active { background: #6366f1; border-color: #6366f1; color: #fff; }
.filter-chip.diff-chip.diff-easy.is-active { background: #10b981; border-color: #10b981; }
.filter-chip.diff-chip.diff-medium.is-active { background: #f59e0b; border-color: #f59e0b; }
.filter-chip.diff-chip.diff-hard.is-active { background: #ef4444; border-color: #ef4444; }
.clear-chip { color: #9ca3af; border-style: dashed; }
.clear-chip:hover { border-color: #ef4444; color: #ef4444; }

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

.ctx-list { display: flex; flex-direction: column; gap: 8px; max-height: 320px; overflow-y: auto; }
.ctx-card {
  padding: 8px 10px; background: var(--c-surface-2, #f8f9fa); border-radius: 6px;
  display: flex; flex-direction: column; gap: 4px;
}
.ctx-idx { font-size: var(--text-xs); color: #9ca3af; font-weight: 600; }
</style>
