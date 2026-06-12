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
              <span class="t-eyebrow">平均忠实度</span>
              <MetricScoreCell :value="run.avg_faithfulness" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">平均答案相关性</span>
              <MetricScoreCell :value="run.avg_answer_relevancy" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">平均上下文精度</span>
              <MetricScoreCell :value="run.avg_context_precision" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">平均上下文召回</span>
              <MetricScoreCell :value="run.avg_context_recall" />
            </div>
            <div class="summary-row">
              <span class="t-eyebrow">平均答案正确性</span>
              <MetricScoreCell :value="run.avg_answer_correctness" />
            </div>
          </div>

          <!-- Items table -->
          <div class="t-eyebrow" style="margin-top:20px;margin-bottom:8px">逐题结果</div>
          <div v-if="loading" class="empty-hint">加载中...</div>
          <div v-else-if="!items.length" class="empty-hint">暂无数据</div>
          <div v-else class="items-list">
            <div v-for="item in items" :key="item.id" class="item-card">
              <div class="item-header" @click="toggleItem(item.id)">
                <div class="item-meta">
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
                <!-- 5 指标得分 -->
                <div class="item-metrics">
                  <div class="item-metric-row"><span>Faithfulness</span><MetricScoreCell :value="item.faithfulness" /></div>
                  <div class="item-metric-row"><span>Answer Relevancy</span><MetricScoreCell :value="item.answer_relevancy" /></div>
                  <div class="item-metric-row"><span>Context Precision</span><MetricScoreCell :value="item.context_precision" /></div>
                  <div class="item-metric-row"><span>Context Recall</span><MetricScoreCell :value="item.context_recall" /></div>
                  <div class="item-metric-row"><span>Answer Correctness</span><MetricScoreCell :value="item.answer_correctness" /></div>
                </div>
                <div class="item-field">
                  <span class="t-eyebrow">参考答案</span>
                  <div class="item-text">{{ item.ground_truth }}</div>
                </div>
                <div class="item-field">
                  <span class="t-eyebrow">生成答案</span>
                  <div class="item-text">{{ item.generated_answer || '（无）' }}</div>
                </div>
                <div v-if="item.error_message" class="item-field">
                  <span class="t-eyebrow" style="color:#dc2626">错误</span>
                  <div class="item-text" style="color:#dc2626">{{ item.error_message }}</div>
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
import { ref, watch } from 'vue'
import { X, ClipboardList, ChevronDown } from 'lucide-vue-next'
import MetricScoreCell from './MetricScoreCell.vue'
import { listEvalRunItems } from '@/services/eval/evalApi'
import type { EvalRunRead, EvalRunItemRead } from '@/services/eval/evalApi'

const props = defineProps<{ open: boolean; run: EvalRunRead | null }>()
const emit = defineEmits<{ close: [] }>()

const items = ref<EvalRunItemRead[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const expandedItems = ref<Set<number>>(new Set())

const statusLabel = (s: string) => ({ pending: '等待中', running: '运行中', done: '已完成', failed: '失败' }[s] ?? s)

const toggleItem = (id: number) => {
  if (expandedItems.value.has(id)) expandedItems.value.delete(id)
  else expandedItems.value.add(id)
}

const loadItems = async () => {
  if (!props.run) return
  loading.value = true
  try {
    const resp = await listEvalRunItems(props.run.id, { page: page.value, page_size: pageSize })
    items.value = resp.items
    total.value = resp.total
  } finally {
    loading.value = false
  }
}

watch(() => props.open, (v) => {
  if (v) { page.value = 1; expandedItems.value.clear(); loadItems() }
})
</script>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity 0.15s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

.drawer-wide { width: min(760px, 95vw); }

.run-summary { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 12px; padding: 12px; background: var(--c-surface-2, #f8f9fa); border-radius: 8px; }
.summary-row { display: flex; flex-direction: column; gap: 4px; }
.status-chip { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.is-pending { background: #f3f4f6; color: #6b7280; }
.is-running { background: #dbeafe; color: #1d4ed8; }
.is-done    { background: #dcfce7; color: #16a34a; }
.is-failed  { background: #fee2e2; color: #dc2626; }

.items-list { display: flex; flex-direction: column; gap: 8px; }
.item-card  { border: 1px solid var(--c-border, #e5e7eb); border-radius: 8px; overflow: hidden; }
.item-header { display: flex; align-items: center; gap: 8px; padding: 10px 12px; cursor: pointer; user-select: none; }
.item-header:hover { background: var(--c-surface-2, #f8f9fa); }
.item-meta   { display: flex; gap: 4px; flex-shrink: 0; }
.item-question { flex: 1; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.badge-category { display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 500; background: #f3f4f6; color: #374151; }
.badge-diff     { display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 600; }
.diff-简单 { background: #dcfce7; color: #15803d; }
.diff-中等 { background: #fef9c3; color: #a16207; }
.diff-困难 { background: #fee2e2; color: #dc2626; }
.item-scores { display: flex; gap: 4px; }
.chevron { transition: transform 0.2s; }
.chevron.is-open { transform: rotate(180deg); }
.item-body  { padding: 12px; border-top: 1px solid var(--c-border, #e5e7eb); display: flex; flex-direction: column; gap: 10px; }
.item-metrics { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; padding: 10px; background: var(--c-surface-2, #f8f9fa); border-radius: 6px; }
.item-metric-row { display: flex; flex-direction: column; gap: 4px; align-items: center; font-size: 11px; color: var(--c-text-2, #6b7280); font-weight: 500; }
.item-field { display: flex; flex-direction: column; gap: 4px; }
.item-text  { font-size: 13px; line-height: 1.6; white-space: pre-wrap; word-break: break-all; }

.pagination { display: flex; align-items: center; justify-content: center; gap: 12px; margin-top: 16px; }
.empty-hint { text-align: center; padding: 24px; color: #9ca3af; font-size: 13px; }
</style>
