<template>
  <div class="flex flex-col h-full">
    <PageHead title="长期记忆管理" subtitle="查看、搜索和删除 AI 积累的用户长期记忆">
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6 space-y-4">
      <!-- 长期记忆未启用提示 -->
      <div v-if="disabledMsg" class="bg-amber-50 border border-amber-100 rounded-lg p-4">
        <div class="text-sm font-medium text-amber-800 mb-1">长期记忆未启用</div>
        <div class="text-sm text-amber-700">{{ disabledMsg }}请先在「QA 配置」中开启长期记忆并配置 embedding / 向量库。</div>
      </div>

      <!-- 加载失败提示 -->
      <div v-else-if="errorMsg" class="bg-red-50 border border-red-100 rounded-lg p-4 flex items-center justify-between">
        <div class="text-sm text-red-700">加载失败：{{ errorMsg }}</div>
        <button @click="load" class="text-xs text-red-600 hover:text-red-800 underline shrink-0">重试</button>
      </div>

      <!-- Profile card (用户画像摘要) -->
      <div v-if="profile.rendered_block && profileFacts.length > 0" class="border border-gray-200 bg-gray-50/50 rounded-xl p-4">
        <div class="flex items-center justify-between mb-3">
          <div class="flex items-center gap-2">
            <h4 class="text-sm font-semibold text-gray-700">用户画像摘要</h4>
            <button
              @click="handleRefreshProfile"
              :disabled="refreshingProfile"
              class="text-blue-600 hover:text-blue-900 flex items-center gap-1 text-xs font-semibold focus:outline-none disabled:opacity-40"
              title="手动刷新重新提取用户画像"
            >
              <RefreshCw class="h-3.5 w-3.5 text-blue-500" :class="{ 'animate-spin': refreshingProfile }" />
              {{ refreshingProfile ? '刷新中...' : '刷新画像' }}
            </button>
          </div>
          <span v-if="profile.version" class="text-xs text-gray-400 font-mono">版本 v{{ profile.version }}</span>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-2">
          <div 
            v-for="(fact, index) in displayedProfileFacts" 
            :key="index" 
            class="flex items-start gap-2 text-sm text-gray-600"
          >
            <span class="text-gray-400 select-none">•</span>
            <span>{{ fact }}</span>
          </div>
        </div>

        <!-- Collapse toggle -->
        <div v-if="profileFacts.length > 4" class="mt-3">
          <button 
            @click="isProfileExpanded = !isProfileExpanded" 
            class="text-blue-600 hover:text-blue-900 hover:underline text-xs font-semibold"
          >
            {{ isProfileExpanded ? '收起全部' : `展开全部 (${profileFacts.length})` }}
          </button>
        </div>
      </div>

      <!-- Search & Query bar -->
      <div class="space-y-2">
        <div class="flex gap-2">
          <select
            v-model="searchType"
            @change="onSearchTypeChange"
            class="border border-gray-300 rounded-lg px-3 py-1.5 text-sm bg-white text-gray-700 hover:border-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-blue-400 shadow-sm transition-all w-40"
          >
            <option value="semantic">按提示词搜索</option>
            <option value="keyword">按名词搜索</option>
          </select>
          <input
            v-model="searchQuery"
            @keydown.enter="handleQuery"
            type="text"
            :placeholder="searchPlaceholder"
            class="flex-1 border border-gray-300 rounded-lg px-3 py-1.5 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-400 hover:border-gray-400 shadow-sm transition-all"
          />
          <button
            @click="handleQuery"
            :disabled="loading || searching"
            class="px-4 py-1.5 text-sm font-medium bg-gray-900 text-white rounded-lg hover:bg-gray-800 disabled:opacity-40 transition-colors shadow-sm"
          >
            {{ (loading || searching) ? '查询中...' : '查询' }}
          </button>
          <button
            v-if="isSearchMode"
            @click="exitSearch"
            class="px-3 py-1.5 text-sm border border-gray-300 text-gray-700 bg-white rounded-lg hover:bg-gray-50 transition-colors shadow-sm"
          >返回列表</button>
        </div>
        <!-- 提示信息 -->
        <div class="text-xs text-gray-500 flex items-center gap-1.5 transition-all">
          <span class="inline-flex items-center justify-center w-4 h-4 rounded-full bg-blue-50 text-blue-600 font-semibold text-[10px]">i</span>
          <span>{{ searchTip }}</span>
        </div>
      </div>

      <!-- List -->
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="flex items-center justify-between px-4 py-3 border-b border-gray-100 bg-gray-50/50">
          <div class="text-sm font-medium text-gray-700">
            {{ isSearchMode ? `搜索结果（${searchItems.length} 条）` : `全部记忆（${total} 条）` }}
          </div>
        </div>

        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-3 text-center align-middle font-medium text-gray-400 text-xs w-12">#</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-44">知识库</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">记忆内容</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-48">更新时间</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-24">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <!-- Loading -->
              <tr v-if="loading || searching" class="border-b border-gray-200 transition-colors">
                <td colspan="5" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <!-- Empty -->
              <tr v-else-if="displayItems.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="5" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <template v-if="isSearchMode">{{ searchError ? `搜索失败：${searchError}` : '未找到匹配记忆' }}</template>
                  <template v-else-if="disabledMsg">长期记忆未启用</template>
                  <template v-else-if="errorMsg">加载失败</template>
                  <template v-else>暂无长期记忆</template>
                </td>
              </tr>
              <!-- Rows -->
              <tr
                v-else
                v-for="(item, index) in paginatedDisplayItems"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50"
              >
                <td class="px-3 align-middle w-12 text-center text-xs font-mono text-gray-300">
                  {{ (currentPage - 1) * pageSize + index + 1 }}
                </td>
                <td class="py-3 px-4 align-top text-sm w-44">
                  <span
                    v-if="item.metadata?.kb_collection"
                    class="inline-flex items-center px-2 py-0.5 rounded text-xs font-mono bg-indigo-50 text-indigo-700 border border-indigo-200"
                  >
                    {{ item.metadata.kb_collection }}
                  </span>
                  <span v-else class="text-gray-400 text-xs">—</span>
                </td>
                <td class="py-3 px-4 align-top text-sm">
                  <div class="text-gray-950 font-normal leading-relaxed">{{ item.memory }}</div>
                  <div class="flex flex-wrap gap-1 mt-2">
                    <!-- score -->
                    <span v-if="isSearchMode && item.score != null" class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-green-50 text-green-700 border border-green-200">
                      相关度 {{ item.score?.toFixed(3) }}
                    </span>
                    <!-- metadata tags (excluding kb_collection) -->
                    <template v-if="item.metadata && Object.keys(item.metadata).length > 0">
                      <template v-for="(v, k) in item.metadata" :key="k">
                        <span
                          v-if="k !== 'kb_collection'"
                          class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-mono bg-indigo-50 text-indigo-700 border border-indigo-200"
                        >
                          {{ k }}: {{ v }}
                        </span>
                      </template>
                    </template>
                  </div>
                </td>
                <td class="py-3 px-4 align-top text-sm text-gray-500 font-mono text-xs w-48">
                  <div>{{ formatDate(item.created_at) }}</div>
                  <div v-if="item.updated_at && item.updated_at !== item.created_at" class="text-gray-400 mt-1">更新: {{ formatDate(item.updated_at) }}</div>
                </td>
                <td class="py-3 px-4 align-top text-sm w-24">
                  <button
                    @click="deleteItem(item.id)"
                    class="text-red-600 hover:text-red-900 hover:underline text-sm font-medium transition-colors"
                  >
                    删除
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 分页 (样式对齐提示词模板管理页面) -->
      <div
        v-if="pagination && pagination.total_pages > 0"
        class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4"
      >
        <div class="text-sm text-gray-700">
          显示第 {{ (pagination.page - 1) * pagination.page_size + 1 }} 到
          {{ Math.min(pagination.page * pagination.page_size, pagination.total) }}
          条，共 {{ pagination.total }} 条
        </div>
        <div class="flex items-center gap-2">
          <button
            @click="changePage(pagination.page - 1)"
            :disabled="pagination.page <= 1"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>

      <!-- Delete confirm modal -->
      <div
        v-if="confirmDeleteId"
        class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
      >
        <div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-auto p-6" @click.stop>
          <h3 class="text-xl font-semibold text-gray-900 mb-4">确认删除</h3>
          <p class="text-gray-600 mb-6">确定要删除此条长期记忆吗？此操作不可撤销，删除后 AI 在后续对话中将不再包含这部分记忆。</p>
          <div class="flex justify-end gap-3">
            <button
              @click="confirmDeleteId = null"
              type="button"
              class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9"
            >
              取消
            </button>
            <button
              @click="confirmDelete"
              type="button"
              class="inline-flex items-center justify-center rounded-xl bg-red-600 px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:bg-red-700 h-9"
            >
              确认删除
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import api from '@/services/axios'

const loading = ref(false)
const searching = ref(false)
const items = ref<any[]>([])
const total = ref(0)
const profile = ref<any>({ profile: {}, rendered_block: '', version: 0 })
const searchQuery = ref('')
const searchItems = ref<any[]>([])
const isSearchMode = ref(false)
const searchType = ref('semantic')

const searchPlaceholder = computed(() => {
  return searchType.value === 'semantic'
    ? '使用 AI 语义相似度搜索记忆内容（如：喜欢的小说，留空则查询/刷新全部）...'
    : '输入名词或关键词模糊匹配记忆（如：韩立，留空则展示全部）...'
})

const searchTip = computed(() => {
  return searchType.value === 'semantic'
    ? '提示词搜索（相似度检索）：利用向量模型计算语义相似度，寻找意思相近的记忆（支持自然语言提问）。'
    : '名词搜索（模糊匹配）：在已有记忆中直接查找包含指定关键词或名词的文本片段。'
})

const onSearchTypeChange = () => {
  exitSearch()
}
const confirmDeleteId = ref<string | null>(null)
const fetchSize = ref(200)
const errorMsg = ref('')        // 加载失败的通用错误
const disabledMsg = ref('')     // 长期记忆未启用（后端 400）
const searchError = ref('')

const isProfileExpanded = ref(false)

// Pagination state variables
const currentPage = ref(1)
const pageSize = ref(20)

const displayItems = computed(() => isSearchMode.value ? searchItems.value : items.value)

// Paginated computed list of memories to display
const paginatedDisplayItems = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  const end = start + pageSize.value
  return displayItems.value.slice(start, end)
})

// Computed pagination details object matching standard backend schema
const pagination = computed(() => {
  const list = displayItems.value || []
  const totalCount = list.length
  const total_pages = Math.ceil(totalCount / pageSize.value)
  return {
    page: currentPage.value,
    page_size: pageSize.value,
    total: totalCount,
    total_pages: total_pages
  }
})

// Combined Query function (handles both semantic search and full list loading/refresh)
const handleQuery = async () => {
  if (searchQuery.value.trim()) {
    if (searchType.value === 'semantic') {
      await doSearch()
    } else {
      doKeywordSearch()
    }
  } else {
    if (isSearchMode.value) {
      exitSearch()
    }
    await load()
  }
}

const doKeywordSearch = () => {
  const query = searchQuery.value.trim().toLowerCase()
  if (!query) return
  isSearchMode.value = true
  searchError.value = ''
  searchItems.value = items.value.filter(item => {
    const memoryMatch = (item.memory || '').toLowerCase().includes(query)
    const metadataMatch = item.metadata && Object.values(item.metadata).some(val => 
      String(val).toLowerCase().includes(query)
    )
    return memoryMatch || metadataMatch
  })
  currentPage.value = 1 // reset page
}

// Change current page helper
const changePage = (page: number) => {
  if (page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
  }
}

// Parse user profile facts list
const profileFacts = computed<string[]>(() => {
  const p = profile.value?.profile
  if (!p) return []
  
  if (Array.isArray(p.facts)) {
    return p.facts
  }
  
  if (p.facts && typeof p.facts === 'string') {
    return p.facts.split(/,\s*|\n|，/).map((s: string) => s.trim()).filter(Boolean)
  }
  
  if (typeof p === 'string') {
    return p.split(/,\s*|\n|，/).map((s: string) => s.trim()).filter(Boolean)
  }
  
  return Object.entries(p).map(([k, v]) => `${k}: ${v}`)
})

// Number of profile facts to display initially
const displayedProfileFacts = computed(() => {
  if (isProfileExpanded.value) {
    return profileFacts.value
  }
  return profileFacts.value.slice(0, 4)
})

const parseErr = (e: any): { status?: number; detail: string } => {
  const status = e?.response?.status
  const detail = e?.response?.data?.detail || e?.message || '请求失败'
  return { status, detail }
}

const load = async () => {
  loading.value = true
  errorMsg.value = ''
  disabledMsg.value = ''
  try {
    const data = await api.get('/api/v1/memory', { params: { top_k: fetchSize.value } })
    items.value = data.items || []
    total.value = data.total || 0
    currentPage.value = 1 // reset page
  } catch (e: any) {
    items.value = []; total.value = 0
    const { status, detail } = parseErr(e)
    if (status === 400) disabledMsg.value = detail
    else errorMsg.value = detail
  }
  finally { loading.value = false }
}

const loadProfile = async () => {
  try { profile.value = await api.get('/api/v1/memory/profile') } catch { /* ignore */ }
}

const refreshingProfile = ref(false)

const handleRefreshProfile = async () => {
  refreshingProfile.value = true
  try {
    const data = await api.post('/api/v1/memory/profile/refresh')
    profile.value = data || { profile: {}, rendered_block: '', version: 0 }
  } catch {
    // ignore
  } finally {
    refreshingProfile.value = false
  }
}

const doSearch = async () => {
  if (!searchQuery.value.trim()) return
  searching.value = true
  isSearchMode.value = true
  searchError.value = ''
  try {
    const data = await api.post('/api/v1/memory/search', { query: searchQuery.value, top_k: 20 })
    searchItems.value = data.items || []
    currentPage.value = 1 // reset page
  } catch (e: any) {
    searchItems.value = []
    searchError.value = parseErr(e).detail
  }
  finally { searching.value = false }
}

const exitSearch = () => {
  isSearchMode.value = false
  searchQuery.value = ''
  searchItems.value = []
  searchError.value = ''
  currentPage.value = 1 // reset page
}

const deleteItem = (id: string) => { confirmDeleteId.value = id }

const confirmDelete = async () => {
  if (!confirmDeleteId.value) return
  try {
    await api.delete(`/api/v1/memory/${confirmDeleteId.value}`)
    items.value = items.value.filter(i => i.id !== confirmDeleteId.value)
    total.value = Math.max(0, total.value - 1)
    // 自动更新画像数据
    await loadProfile()
  } catch { /* ignore */ }
  finally { confirmDeleteId.value = null }
}

const formatDate = (s: string | null | undefined) => {
  if (!s) return '-'
  try {
    const d = new Date(s)
    if (isNaN(d.getTime())) return s
    return d.toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  }
  catch { return s }
}

onMounted(() => { load(); loadProfile() })
</script>
