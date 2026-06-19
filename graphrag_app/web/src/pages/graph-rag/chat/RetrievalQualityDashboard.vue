<template>
  <div class="flex flex-col h-full">
    <PageHead title="检索质量看板" subtitle="查看 RAG 检索命中结果及文档相关性评分">
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6 space-y-4">
      <!-- Filters -->
      <div class="flex items-center gap-3 flex-wrap">
        <select
          v-model="filter.grading_label"
          @change="load(1)"
          class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm text-gray-700 focus:outline-none focus:ring-1 focus:ring-gray-300"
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
          class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm text-gray-700 focus:outline-none focus:ring-1 focus:ring-gray-300 w-40"
        />
        <button
          @click="clearFilter"
          class="px-3 py-1.5 text-sm text-gray-500 hover:text-gray-700 border border-gray-200 rounded-lg hover:border-gray-300 transition-colors"
        >清除筛选</button>
        <div class="ml-auto text-sm text-gray-400">共 {{ total }} 条</div>
      </div>

      <!-- Stats bar -->
      <div class="grid grid-cols-3 gap-3">
        <div class="bg-green-50 border border-green-100 rounded-lg p-3 text-center">
          <div class="text-lg font-semibold text-green-700">{{ stats.relevant }}</div>
          <div class="text-xs text-green-600 mt-0.5">相关</div>
        </div>
        <div class="bg-yellow-50 border border-yellow-100 rounded-lg p-3 text-center">
          <div class="text-lg font-semibold text-yellow-700">{{ stats.partially_relevant }}</div>
          <div class="text-xs text-yellow-600 mt-0.5">部分相关</div>
        </div>
        <div class="bg-red-50 border border-red-100 rounded-lg p-3 text-center">
          <div class="text-lg font-semibold text-red-700">{{ stats.irrelevant }}</div>
          <div class="text-xs text-red-600 mt-0.5">不相关</div>
        </div>
      </div>

      <!-- Table -->
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50">
                <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">会话</th>
                <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">问题</th>
                <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">检索文档</th>
                <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">相似度</th>
                <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">评级</th>
                <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">评分</th>
                <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">理由</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="loading">
                <td colspan="7" class="h-24 text-center text-sm text-gray-400">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    加载中...
                  </div>
                </td>
              </tr>
              <tr v-else-if="items.length === 0">
                <td colspan="7" class="h-24 text-center text-sm text-gray-400">暂无检索记录，请先开启文档评级（QA 配置 → 检索配置 → 文档评级）</td>
              </tr>
              <tr
                v-else
                v-for="item in items"
                :key="item.id"
                class="border-b border-gray-100 hover:bg-gray-50/50 transition-colors"
              >
                <td class="px-4 py-2 align-top text-xs text-gray-500 whitespace-nowrap">
                  <div class="text-xs font-medium text-gray-700 max-w-[100px] truncate">{{ item.session_title }}</div>
                  <div class="text-gray-400">#{{ item.session_id }}</div>
                </td>
                <td class="px-4 py-2 align-top text-xs text-gray-700 max-w-[160px]">
                  <div class="line-clamp-2">{{ item.question }}</div>
                </td>
                <td class="px-4 py-2 align-top text-xs max-w-[180px]">
                  <div class="font-medium text-gray-800 truncate">{{ item.title || item.doc_id || '-' }}</div>
                  <div class="text-gray-400 line-clamp-2 mt-0.5">{{ item.raw_content }}</div>
                </td>
                <td class="px-4 py-2 align-middle text-xs text-gray-600 whitespace-nowrap">
                  {{ item.score != null ? item.score.toFixed(3) : '-' }}
                </td>
                <td class="px-4 py-2 align-middle whitespace-nowrap">
                  <span
                    :class="gradingClass(item.grading_label)"
                    class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium"
                  >{{ gradingLabel(item.grading_label) }}</span>
                </td>
                <td class="px-4 py-2 align-middle text-xs text-gray-600 whitespace-nowrap">
                  {{ item.grading_score != null ? item.grading_score.toFixed(2) : '-' }}
                </td>
                <td class="px-4 py-2 align-top text-xs text-gray-500 max-w-[200px]">
                  <div class="line-clamp-3">{{ item.grading_reasoning || '-' }}</div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Pagination -->
      <div v-if="total > filter.size" class="flex items-center justify-between">
        <div class="text-xs text-gray-400">第 {{ filter.page }} 页，共 {{ Math.ceil(total / filter.size) }} 页</div>
        <div class="flex items-center gap-2">
          <button
            :disabled="filter.page <= 1"
            @click="load(filter.page - 1)"
            class="px-3 py-1 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50 transition-colors"
          >上一页</button>
          <button
            :disabled="filter.page * filter.size >= total"
            @click="load(filter.page + 1)"
            class="px-3 py-1 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50 transition-colors"
          >下一页</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import api from '@/services/axios'

const loading = ref(false)
const items = ref<any[]>([])
const total = ref(0)
const stats = reactive({ relevant: 0, partially_relevant: 0, irrelevant: 0 })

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
    const data = await api.get('/chat/retrieval-quality', { params })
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

const computeStats = () => {
  stats.relevant = items.value.filter(i => i.grading_label === 'relevant').length
  stats.partially_relevant = items.value.filter(i => i.grading_label === 'partially_relevant').length
  stats.irrelevant = items.value.filter(i => i.grading_label === 'irrelevant').length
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
  if (label === 'relevant') return 'bg-green-100 text-green-800'
  if (label === 'partially_relevant') return 'bg-yellow-100 text-yellow-800'
  if (label === 'irrelevant') return 'bg-red-100 text-red-800'
  return 'bg-gray-100 text-gray-500'
}

onMounted(() => load())
</script>
