<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="检索质量看板" subtitle="分析 RAG 检索召回的准确性，跟踪历史会话中检索的文档匹配程度及相关度评分">
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6 space-y-4">
      <!-- Filters -->
      <div class="flex items-center gap-3 flex-wrap">
        <select
          v-model="filter.grading_label"
          @change="load(1)"
          class="px-3 py-1.5 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-blue-400"
        >
          <option value="">全部评级</option>
          <option value="relevant">相关</option>
          <option value="partially_relevant">部分相关</option>
          <option value="irrelevant">不相关</option>
        </select>
        <input
          v-model.number="filter.session_id"
          @change="load(1)"
          type="number"
          placeholder="按会话 ID 筛选"
          class="px-3 py-1.5 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-blue-400 w-44 shadow-sm"
        />
        <button
          @click="clearFilter"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors shadow-sm"
        >
          清除筛选
        </button>
        <div class="ml-auto text-sm text-gray-500 font-medium">共 {{ total }} 条问答对</div>
      </div>

      <!-- Stats bar -->
      <div class="grid grid-cols-3 gap-4">
        <div class="bg-green-50/60 border border-green-100 rounded-xl p-4 text-center shadow-sm">
          <div class="text-2xl font-bold text-green-700">{{ stats.relevant }}</div>
          <div class="text-xs font-semibold text-green-600 mt-1">相关文档 (当前页)</div>
        </div>
        <div class="bg-amber-50/60 border border-amber-100 rounded-xl p-4 text-center shadow-sm">
          <div class="text-2xl font-bold text-amber-700">{{ stats.partially_relevant }}</div>
          <div class="text-xs font-semibold text-amber-600 mt-1">部分相关文档 (当前页)</div>
        </div>
        <div class="bg-red-50/60 border border-red-100 rounded-xl p-4 text-center shadow-sm">
          <div class="text-2xl font-bold text-red-700">{{ stats.irrelevant }}</div>
          <div class="text-xs font-semibold text-red-600 mt-1">不相关文档 (当前页)</div>
        </div>
      </div>

      <!-- Grouped Table -->
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-24">会话 ID</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-48">会话标题</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-24">问题 ID</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">用户问题</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-36">检索文档数</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-64">相关度分布</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-28">平均评分</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-32">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="loading">
                <td colspan="8" class="h-24 text-center text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="items.length === 0">
                <td colspan="8" class="h-24 text-center text-sm text-gray-400">
                  暂无检索记录，请先开启文档评级（QA 配置 → 检索配置 → 文档评级）
                </td>
              </tr>
              <tr
                v-else
                v-for="turn in items"
                :key="turn.message_id"
                class="border-b border-gray-100 hover:bg-gray-50/50 transition-colors"
              >
                <td class="px-4 py-3.5 align-middle text-xs font-mono text-gray-500">
                  #{{ turn.session_id }}
                </td>
                <td class="px-4 py-3.5 align-top text-xs text-gray-800 whitespace-nowrap">
                  <div class="text-xs font-semibold text-gray-800 max-w-[170px] truncate" :title="turn.session_title">
                    {{ turn.session_title }}
                  </div>
                </td>
                <td class="px-4 py-3.5 align-middle text-xs font-mono text-gray-500">
                  #{{ turn.message_id }}
                </td>
                <td class="px-4 py-3.5 align-top text-sm text-gray-800">
                  <div class="line-clamp-2 leading-relaxed" :title="turn.question">
                    {{ turn.question || '-' }}
                  </div>
                </td>
                <td class="px-4 py-3.5 align-middle text-sm text-gray-600 font-semibold font-mono">
                  {{ turn.doc_count }} 个文档
                </td>
                <td class="px-4 py-3.5 align-middle whitespace-nowrap">
                  <div class="flex gap-1.5 flex-wrap">
                    <span
                      v-if="turn.stats.relevant > 0"
                      class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-green-50 text-green-700 border border-green-200"
                    >
                      相关: {{ turn.stats.relevant }}
                    </span>
                    <span
                      v-if="turn.stats.partially_relevant > 0"
                      class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-yellow-50 text-yellow-700 border border-yellow-200"
                    >
                      部分: {{ turn.stats.partially_relevant }}
                    </span>
                    <span
                      v-if="turn.stats.irrelevant > 0"
                      class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-red-50 text-red-700 border border-red-200"
                    >
                      不相关: {{ turn.stats.irrelevant }}
                    </span>
                  </div>
                </td>
                <td class="px-4 py-3.5 align-middle text-sm font-mono text-gray-900 font-bold">
                  {{ turn.avg_score.toFixed(2) }}
                </td>
                <td class="px-4 py-3.5 align-middle text-left text-sm">
                  <button
                    @click="viewDetails(turn)"
                    class="text-blue-600 hover:text-blue-900 hover:underline font-semibold"
                  >
                    查看检索详情
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 分页 (样式与提示词模板管理页面对齐) -->
      <div
        v-if="total > 0"
        class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4"
      >
        <div class="text-sm text-gray-700">
          显示第 {{ (filter.page - 1) * filter.size + 1 }} 到
          {{ Math.min(filter.page * filter.size, total) }}
          条，共 {{ total }} 条
        </div>
        <div class="flex items-center gap-2">
          <button
            @click="load(filter.page - 1)"
            :disabled="filter.page <= 1"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ filter.page }} / {{ Math.ceil(total / filter.size) }} 页
          </span>
          <button
            @click="load(filter.page + 1)"
            :disabled="filter.page >= Math.ceil(total / filter.size)"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 检索详情对话框 -->
    <Teleport to="body">
      <div
        v-if="showDetails && selectedTurn"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="showDetails = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-6xl max-h-[90vh] flex flex-col overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <div>
              <h3 class="text-lg font-semibold text-gray-900">
                检索详情 — 会话 #{{ selectedTurn.session_id }} ({{ selectedTurn.session_title }})
              </h3>
            </div>
            <button
              @click="showDetails = false"
              type="button"
              class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none"
            >
              <X class="h-5 w-5 text-gray-500" />
            </button>
          </div>

          <!-- 详情内容区 -->
          <div class="flex-1 overflow-y-auto p-6 space-y-5 bg-gray-50/30">
            <!-- 提问内容卡片 -->
            <div class="bg-white border border-gray-200 rounded-xl p-4 shadow-sm">
              <span class="text-xs font-semibold text-gray-400 uppercase tracking-wider block mb-1">用户问题</span>
              <div class="text-sm font-semibold text-gray-900 leading-relaxed">{{ selectedTurn.question || '（未知问题）' }}</div>
            </div>

            <!-- 文档列表卡片 -->
            <div class="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
              <div class="px-4 py-3 bg-gray-50/50 border-b border-gray-200">
                <h4 class="text-sm font-semibold text-gray-700">检索到的关联文档 ({{ details.length }} 个)</h4>
              </div>

              <div class="overflow-x-auto">
                <table class="w-full border-collapse">
                  <thead>
                    <tr class="border-b border-gray-200 bg-gray-50/20">
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-48">文档</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">内容片段</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-20">相似度</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-24">评级</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-20">评分</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-64">评估理由</th>
                    </tr>
                  </thead>
                  <tbody class="[&_tr:last-child]:border-0">
                    <tr v-if="loadingDetails">
                      <td colspan="6" class="h-24 text-center text-sm text-gray-500">
                        <div class="flex items-center justify-center gap-2">
                          <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                          <span>加载中...</span>
                        </div>
                      </td>
                    </tr>
                    <tr v-else-if="details.length === 0">
                      <td colspan="6" class="h-24 text-center text-sm text-gray-400">暂无文档检索详情</td>
                    </tr>
                    <tr
                      v-else
                      v-for="doc in details"
                      :key="doc.id"
                      class="border-b border-gray-100 hover:bg-gray-50/30 transition-colors text-xs text-gray-700"
                    >
                      <td class="px-4 py-3 align-top font-semibold max-w-[12rem] truncate" :title="doc.title || doc.doc_id">
                        {{ doc.title || doc.doc_id || '-' }}
                      </td>
                      <td class="px-4 py-3 align-top max-w-[20rem]">
                        <div
                          :class="expandedContents.has(doc.id) ? 'whitespace-pre-wrap' : 'line-clamp-4 whitespace-pre-wrap'"
                          class="leading-relaxed"
                        >{{ doc.raw_content }}</div>
                        <button
                          v-if="doc.raw_content && doc.raw_content.length > 120"
                          @click="toggleContentExpand(doc.id)"
                          class="text-blue-600 hover:text-blue-900 mt-1 text-[11px] font-semibold focus:outline-none block"
                        >
                          {{ expandedContents.has(doc.id) ? '收起' : '展开全文' }}
                        </button>
                      </td>
                      <td class="px-4 py-3 align-middle font-mono font-medium">
                        {{ doc.score != null ? doc.score.toFixed(3) : '-' }}
                      </td>
                      <td class="px-4 py-3 align-middle">
                        <span
                          :class="gradingClass(doc.grading_label)"
                          class="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold border"
                        >
                          {{ gradingLabel(doc.grading_label) }}
                        </span>
                      </td>
                      <td class="px-4 py-3 align-middle font-mono font-semibold">
                        {{ doc.grading_score != null ? doc.grading_score.toFixed(2) : '-' }}
                      </td>
                      <td class="px-4 py-3 align-top max-w-[16rem]">
                        <div
                          :class="expandedReasons.has(doc.id) ? 'text-gray-600' : 'line-clamp-4 text-gray-500'"
                          class="leading-relaxed"
                        >{{ doc.grading_reasoning || '-' }}</div>
                        <button
                          v-if="doc.grading_reasoning && doc.grading_reasoning.length > 80"
                          @click="toggleReasonExpand(doc.id)"
                          class="text-blue-600 hover:text-blue-900 mt-1 text-[11px] font-semibold focus:outline-none block"
                        >
                          {{ expandedReasons.has(doc.id) ? '收起' : '展开全文' }}
                        </button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="px-6 py-4 border-t border-gray-200 bg-gray-50/50 flex justify-end shrink-0">
            <button
              @click="showDetails = false"
              type="button"
              class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors shadow-sm"
            >
              关闭
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { X } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import api from '@/services/axios'

const loading = ref(false)
const items = ref<any[]>([])
const total = ref(0)
const stats = reactive({ relevant: 0, partially_relevant: 0, irrelevant: 0 })

const selectedTurn = ref<any | null>(null)
const showDetails = ref(false)
const loadingDetails = ref(false)
const details = ref<any[]>([])

const expandedContents = ref<Set<number>>(new Set())
const expandedReasons = ref<Set<number>>(new Set())

const toggleContentExpand = (id: number) => {
  const next = new Set(expandedContents.value)
  if (next.has(id)) {
    next.delete(id)
  } else {
    next.add(id)
  }
  expandedContents.value = next
}

const toggleReasonExpand = (id: number) => {
  const next = new Set(expandedReasons.value)
  if (next.has(id)) {
    next.delete(id)
  } else {
    next.add(id)
  }
  expandedReasons.value = next
}

const filter = reactive({
  grading_label: '',
  session_id: null as number | null,
  page: 1,
  size: 20,
})

const load = async (page = 1) => {
  filter.page = page
  loading.value = true
  try {
    const params: Record<string, any> = { page: filter.page, size: filter.size }
    if (filter.grading_label) params.grading_label = filter.grading_label
    if (filter.session_id) params.session_id = filter.session_id
    const data = await api.get('/api/v1/chat/retrieval-quality', { params })
    items.value = data.items || []
    total.value = data.total || 0
    computeStats()
  } catch (e) {
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

const viewDetails = async (turn: any) => {
  selectedTurn.value = turn
  showDetails.value = true
  loadingDetails.value = true
  details.value = []
  expandedContents.value = new Set()
  expandedReasons.value = new Set()
  try {
    const data = await api.get(`/api/v1/chat/sessions/${turn.session_id}/messages/${turn.message_id}/retrieval-details`)
    details.value = data || []
  } catch {
    details.value = []
  } finally {
    loadingDetails.value = false
  }
}

const computeStats = () => {
  stats.relevant = items.value.reduce((acc, item) => acc + (item.stats?.relevant || 0), 0)
  stats.partially_relevant = items.value.reduce((acc, item) => acc + (item.stats?.partially_relevant || 0), 0)
  stats.irrelevant = items.value.reduce((acc, item) => acc + (item.stats?.irrelevant || 0), 0)
}

const clearFilter = () => {
  filter.grading_label = ''
  filter.session_id = null
  load(1)
}

const gradingLabel = (label: string | null) => {
  if (label === 'relevant') return '相关'
  if (label === 'partially_relevant') return '部分相关'
  if (label === 'irrelevant') return '不相关'
  return '未评级'
}

const gradingClass = (label: string | null) => {
  if (label === 'relevant') return 'bg-green-50 text-green-700 border-green-100'
  if (label === 'partially_relevant') return 'bg-amber-50 text-amber-700 border-amber-100'
  if (label === 'irrelevant') return 'bg-red-50 text-red-700 border-red-100'
  return 'bg-gray-50 text-gray-500 border-gray-200'
}

onMounted(() => load())
</script>

<style scoped>
</style>
