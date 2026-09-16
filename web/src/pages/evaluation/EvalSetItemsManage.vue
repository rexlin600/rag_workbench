<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead
      :title="pageTitle"
      :subtitle="pageSubtitle"
    >
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            v-if="activeSet"
            type="button"
            @click="handleRefresh"
            :disabled="loadingSet || loadingItems"
            class="btn"
          >
            <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loadingSet || loadingItems }" />
            {{ loadingSet || loadingItems ? '刷新中...' : '刷新' }}
          </button>
          <button
            v-if="activeSet"
            @click="showImportArea = !showImportArea"
            class="btn"
          >
            <UploadIcon class="h-4 w-4 text-gray-500" />
            {{ showImportArea ? '收起导入' : '批量导入' }}
          </button>
          <router-link
            to="/evaluation/eval-sets"
            class="btn"
          >
            <ArrowLeft class="h-4 w-4" />
            返回评测数据
          </router-link>
        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6 space-y-5">
      <div v-if="loadingSet" class="bg-white border border-gray-200 rounded-lg p-8 flex items-center justify-center text-gray-500 text-sm shadow-sm">
        <div class="flex items-center justify-center gap-2">
          <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
          <span>加载中...</span>
        </div>
      </div>

      <div v-else-if="!activeSet" class="bg-white border border-gray-200 rounded-lg p-8 text-center text-gray-500 text-sm shadow-sm">
        评测集不存在或已删除
      </div>

      <template v-else>
        <!-- 筛选栏 -->
        <div class="flex items-center gap-3">
          <select
            v-model="filterCategory"
            @change="applyFilter"
            class="px-3 py-1.5 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-blue-400"
          >
            <option value="">全部分类</option>
            <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
          </select>
          <select
            v-model="filterDifficulty"
            @change="applyFilter"
            class="px-3 py-1.5 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-blue-400"
          >
            <option value="">全部难度</option>
            <option v-for="d in difficulties" :key="d" :value="d">{{ d }}</option>
          </select>
          <span class="text-sm font-semibold text-gray-600">筛选结果：{{ itemsTotal }} 题</span>
        </div>

        <!-- 批量导入（文件） -->
        <div v-if="showImportArea" class="p-4 bg-gray-50 rounded-lg border border-gray-200">
          <div class="flex items-center justify-between mb-2">
            <h4 class="text-xs font-semibold text-gray-700 uppercase tracking-wider">批量导入（文件）</h4>
            <button
              type="button"
              @click="doDownloadTemplate"
              class="text-xs text-blue-600 hover:text-blue-800 hover:underline font-medium"
            >
              下载模版 (xlsx)
            </button>
          </div>
          <div
            @click="itemFileInputRef?.click()"
            @dragover.prevent
            @drop.prevent="onItemFileDrop"
            class="flex flex-col items-center justify-center border-2 border-dashed border-gray-300 rounded-lg p-6 cursor-pointer hover:border-blue-500 hover:bg-blue-50/20 transition-colors bg-white min-h-[100px]"
          >
            <input ref="itemFileInputRef" type="file" accept=".xlsx,.xls,.csv" class="hidden" @change="onItemFileChange" />
            <UploadIcon class="h-8 w-8 text-gray-400 mb-2" />
            <span v-if="importFile" class="text-sm font-semibold text-gray-700 truncate max-w-[90%]">{{ importFile.name }}</span>
            <span v-else class="text-sm text-gray-500">点击选择或拖拽文件到此处</span>
          </div>
          <div class="flex items-center gap-3 mt-3">
            <button
              @click="doImportFile"
              :disabled="importingFile || !importFile"
              class="inline-flex items-center justify-center rounded-lg border border-gray-300 bg-white px-4 py-2 text-xs font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50 shadow-sm"
            >
              {{ importingFile ? '导入中...' : '开始导入' }}
            </button>
            <span v-if="importFileError" class="text-xs text-red-600 font-medium">{{ importFileError }}</span>
            <span v-else-if="importFileSuccess" class="text-xs text-green-600 font-medium">{{ importFileSuccess }}</span>
          </div>
        </div>

        <!-- 题目列表 -->
        <div>
          <div class="text-xs font-semibold text-gray-700 uppercase tracking-wider mb-3">题目列表</div>
          <div v-if="loadingItems" class="bg-white border border-gray-200 rounded-lg p-8 flex items-center justify-center text-gray-500 text-sm shadow-sm">
            <div class="flex items-center justify-center gap-2">
              <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
              <span>加载中...</span>
            </div>
          </div>
          <div v-else-if="!items.length" class="p-8 border border-gray-200 border-dashed rounded-lg text-center text-gray-500 text-sm bg-white">
            暂无题目
          </div>
          <div v-else class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm">
            <div class="overflow-x-auto">
              <table class="w-full border-collapse">
                <thead>
                  <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                    <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-28 whitespace-nowrap">分类</th>
                    <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-24 whitespace-nowrap">难度</th>
                    <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-24 whitespace-nowrap">题型</th>
                    <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-[30%]">问题</th>
                    <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-[30%]">参考答案</th>
                    <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">关键词</th>
                    <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-24">操作</th>
                  </tr>
                </thead>
                <tbody class="[&_tr:last-child]:border-0">
                  <tr v-for="item in items" :key="item.id" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                    <td class="h-10 px-4 align-middle text-xs whitespace-nowrap">
                      <span v-if="item.category" class="inline-flex items-center px-2 py-0.5 rounded bg-gray-100 text-gray-800 font-medium">
                        {{ item.category }}
                      </span>
                      <span v-else class="text-gray-400">—</span>
                    </td>
                    <td class="h-10 px-4 align-middle text-xs whitespace-nowrap">
                      <span v-if="item.difficulty" :class="getDiffBadgeClass(item.difficulty)" class="inline-flex items-center px-2 py-0.5 rounded font-semibold border">
                        {{ item.difficulty }}
                      </span>
                      <span v-else class="text-gray-400">—</span>
                    </td>
                    <td class="h-10 px-4 align-middle text-xs whitespace-nowrap">
                      <span class="inline-flex items-center px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-medium">
                        {{ item.query_kind || 'single' }}
                      </span>
                    </td>
                    <td class="h-10 px-4 align-middle text-xs text-gray-900 max-w-[240px] truncate" :title="item.question">
                      {{ item.question }}
                    </td>
                    <td class="h-10 px-4 align-middle text-xs text-gray-600 max-w-[240px] truncate" :title="item.ground_truth">
                      {{ item.ground_truth }}
                    </td>
                    <td class="h-10 px-4 align-middle text-xs text-gray-500 max-w-[120px] truncate" :title="item.expected_keywords || ''">
                      {{ item.expected_keywords || '—' }}
                    </td>
                    <td class="h-10 px-4 align-middle text-xs text-left whitespace-nowrap">
                      <div class="flex items-center gap-2">
                        <button
                          @click="deleteItem(item.id)"
                          class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors text-red-600 hover:text-red-900 hover:underline"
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

        <!-- 分页 -->
        <div
          v-if="itemsTotal > PAGE_SIZE"
          class="flex items-center justify-between border-t border-gray-200 pt-4"
        >
          <div class="text-sm text-gray-700">
            显示第 {{ (itemsPage - 1) * PAGE_SIZE + 1 }} 到
            {{ Math.min(itemsPage * PAGE_SIZE, itemsTotal) }}
            条，共 {{ itemsTotal }} 条
          </div>
          <div class="flex items-center gap-2">
            <button
              @click="itemsPage--; loadItems()"
              :disabled="itemsPage <= 1"
              class="btn btn-sm"
            >
              上一页
            </button>
            <span class="text-sm text-gray-700 px-2">
              第 {{ itemsPage }} / {{ Math.ceil(itemsTotal / PAGE_SIZE) }} 页
            </span>
            <button
              @click="itemsPage++; loadItems()"
              :disabled="itemsPage * PAGE_SIZE >= itemsTotal"
              class="btn btn-sm"
            >
              下一页
            </button>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import PageHead from '@/components/ui/PageHead.vue'
import { ArrowLeft, RefreshCw, Upload as UploadIcon } from 'lucide-vue-next'
import {
  listEvalSets, listEvalSetItems, deleteEvalSetItem,
  downloadEvalSetTemplate, uploadEvalSetItems,
  getEvalSetFilterOptions,
} from '@/services/eval/evalApi'
import type { EvalSetRead, EvalSetItemRead } from '@/services/eval/evalApi'
import { createLogger } from '@/utils/logger'

const logger = createLogger('EvalSetItemsManage')
const route = useRoute()

const PAGE_SIZE = 20

const loadingSet = ref(false)
const activeSet = ref<EvalSetRead | null>(null)
const items = ref<EvalSetItemRead[]>([])
const itemsTotal = ref(0)
const itemsPage = ref(1)
const loadingItems = ref(false)
const filterCategory = ref('')
const filterDifficulty = ref('')
const categories = ref<string[]>([])
const difficulties = ref<string[]>([])

const importFile = ref<File | null>(null)
const importingFile = ref(false)
const importFileError = ref('')
const importFileSuccess = ref('')
const itemFileInputRef = ref<HTMLInputElement | null>(null)

const showImportArea = ref(false)

const pageTitle = computed(() =>
  activeSet.value ? `题目管理 — ${activeSet.value.name}` : '题目管理'
)
const pageSubtitle = computed(() =>
  activeSet.value ? `共 ${activeSet.value.item_count} 题` : '管理评测集中的题目'
)

const setId = computed(() => Number(route.params.setId))

const resetItemState = () => {
  itemsPage.value = 1
  filterCategory.value = ''
  filterDifficulty.value = ''
  categories.value = []
  difficulties.value = []
  importFile.value = null
  importFileError.value = ''
  importFileSuccess.value = ''
  showImportArea.value = false
}

const loadSet = async () => {
  const id = setId.value
  if (!Number.isFinite(id) || id <= 0) {
    activeSet.value = null
    return
  }
  loadingSet.value = true
  try {
    const sets = await listEvalSets()
    activeSet.value = sets.find(s => s.id === id) ?? null
  } catch (e) {
    logger.error('加载评测集失败', e)
    activeSet.value = null
  } finally {
    loadingSet.value = false
  }
}

const applyFilter = () => { itemsPage.value = 1; loadItems() }

const loadFilterOptions = async () => {
  if (!activeSet.value) return
  try {
    const opts = await getEvalSetFilterOptions(activeSet.value.id)
    categories.value = opts.categories
    difficulties.value = opts.difficulties
  } catch (e) {
    logger.error('加载过滤选项失败', e)
  }
}

const loadItems = async () => {
  if (!activeSet.value) return
  loadingItems.value = true
  try {
    const params: Record<string, unknown> = { page: itemsPage.value, page_size: PAGE_SIZE }
    if (filterCategory.value) params.category = filterCategory.value
    if (filterDifficulty.value) params.difficulty = filterDifficulty.value
    const resp = await listEvalSetItems(activeSet.value.id, params)
    items.value = resp.items
    itemsTotal.value = resp.total
  } finally { loadingItems.value = false }
}

const handleRefresh = async () => {
  await Promise.all([refreshSetMeta(), loadFilterOptions(), loadItems()])
}

const refreshSetMeta = async () => {
  if (!activeSet.value) return
  try {
    const sets = await listEvalSets()
    activeSet.value = sets.find(s => s.id === activeSet.value!.id) ?? activeSet.value
  } catch (e) {
    logger.error('刷新评测集失败', e)
  }
}

const onItemFileChange = (e: Event) => {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  importFile.value = f
  importFileError.value = ''
  importFileSuccess.value = ''
}

const onItemFileDrop = (e: DragEvent) => {
  const f = e.dataTransfer?.files?.[0]
  if (!f) return
  importFile.value = f
  importFileError.value = ''
  importFileSuccess.value = ''
}

const doImportFile = async () => {
  importFileError.value = ''
  importFileSuccess.value = ''
  if (!activeSet.value || !importFile.value) return
  importingFile.value = true
  try {
    const res = await uploadEvalSetItems(activeSet.value.id, importFile.value)
    importFileSuccess.value = `成功导入 ${res.added} 条题目`
    importFile.value = null
    if (itemFileInputRef.value) itemFileInputRef.value.value = ''
    await loadItems()
    await loadFilterOptions()
    await refreshSetMeta()
  } catch (e: any) {
    importFileError.value = e?.response?.data?.detail || '导入失败'
  } finally {
    importingFile.value = false
  }
}

const deleteItem = async (itemId: number) => {
  if (!activeSet.value) return
  await deleteEvalSetItem(activeSet.value.id, itemId)
  await loadItems()
  await loadFilterOptions()
  await refreshSetMeta()
}

const getDiffBadgeClass = (diff: string) => {
  switch (diff) {
    case '简单': return 'bg-green-50 text-green-700 border-green-100'
    case '中等': return 'bg-amber-50 text-amber-700 border-amber-100'
    case '困难': return 'bg-red-50 text-red-700 border-red-100'
    default: return 'bg-gray-50 text-gray-700 border-gray-100'
  }
}

const doDownloadTemplate = async () => {
  try {
    await downloadEvalSetTemplate()
  } catch (e) {
    logger.error('模版下载失败', e)
    importFileError.value = '模版下载失败，请稍后重试'
  }
}

watch(() => route.params.setId, async () => {
  resetItemState()
  await loadSet()
  if (activeSet.value) {
    await Promise.all([loadItems(), loadFilterOptions()])
  } else {
    items.value = []
    itemsTotal.value = 0
  }
}, { immediate: true })
</script>
