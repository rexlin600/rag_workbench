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
                <div class="item-metrics">
                  <div class="item-metric-row"><span>Faithfulness</span><MetricScoreCell :value="item.faithfulness" /></div>
                  <div class="item-metric-row"><span>Ans Relevancy</span><MetricScoreCell :value="item.answer_relevancy" /></div>
                  <div class="item-metric-row"><span>Ctx Precision</span><MetricScoreCell :value="item.context_precision" /></div>
                  <div class="item-metric-row"><span>Ctx Recall</span><MetricScoreCell :value="item.context_recall" /></div>
                  <div class="item-metric-row"><span>Ans Correctness</span><MetricScoreCell :value="item.answer_correctness" /></div>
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
import { statusLabel } from '@/utils/evalUtils'

const props = defineProps<{ open: boolean; run: EvalRunRead | null }>()
const emit = defineEmits<{ close: [] }>()

const items = ref<EvalRunItemRead[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 50
const loading = ref(false)
const expandedItems = ref<Set<number>>(new Set())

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

// 首次加载时获取所有维度选项（大 page_size 一次拿完）
const loadFilterOptions = async () => {
  if (!props.run) return
  const resp = await listEvalRunItems(props.run.id, { page: 1, page_size: 500 })
  const cats = new Set<string>()
  const diffs = new Set<string>()
  resp.items.forEach(item => {
    if (item.category) cats.add(item.category)
    if (item.difficulty) diffs.add(item.difficulty)
  })
  categories.value = [...cats].sort()
  difficulties.value = [...diffs].sort()
}

const loadItems = async () => {
  if (!props.run) return
  loading.value = true
  try {
    const params: Record<string, any> = { page: page.value, page_size: pageSize }
    if (filterCategory.value) params.category = filterCategory.value
    if (filterDifficulty.value) params.difficulty = filterDifficulty.value
    const resp = await listEvalRunItems(props.run.id, params)
    items.value = resp.items
    total.value = resp.total
  } finally {
    loading.value = false
  }
}

watch(() => props.open, (v) => {
  if (v) {
    page.value = 1
    filterCategory.value = ''
    filterDifficulty.value = ''
    expandedItems.value.clear()
    Promise.all([loadFilterOptions(), loadItems()])
  }
})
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
  padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 500; cursor: pointer;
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
.item-question { flex: 1; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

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
