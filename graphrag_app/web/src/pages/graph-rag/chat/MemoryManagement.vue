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

      <!-- Profile card -->
      <div v-if="profile.rendered_block" class="bg-blue-50 border border-blue-100 rounded-lg p-4">
        <div class="text-xs font-medium text-blue-700 mb-2">用户画像摘要</div>
        <div class="text-sm text-blue-800 whitespace-pre-wrap">{{ profileText }}</div>
      </div>

      <!-- Search bar -->
      <div class="flex gap-2">
        <input
          v-model="searchQuery"
          @keydown.enter="doSearch"
          type="text"
          placeholder="语义搜索记忆内容..."
          class="flex-1 border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-gray-300"
        />
        <button
          @click="doSearch"
          :disabled="!searchQuery.trim() || searching"
          class="px-4 py-1.5 text-sm font-medium bg-gray-900 text-white rounded-lg hover:bg-gray-800 disabled:opacity-40 transition-colors"
        >搜索</button>
        <button
          v-if="isSearchMode"
          @click="exitSearch"
          class="px-3 py-1.5 text-sm border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors"
        >返回列表</button>
      </div>

      <!-- List -->
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="flex items-center justify-between px-4 py-3 border-b border-gray-100 bg-gray-50/50">
          <div class="text-sm font-medium text-gray-700">
            {{ isSearchMode ? `搜索结果（${searchItems.length} 条）` : `全部记忆（${total} 条）` }}
          </div>
          <div class="flex items-center gap-3">
            <label v-if="!isSearchMode" class="flex items-center gap-1.5 text-xs text-gray-400">
              <span>显示</span>
              <select
                v-model.number="fetchSize"
                @change="load"
                class="border border-gray-200 rounded px-1.5 py-0.5 text-xs text-gray-600 focus:outline-none focus:ring-1 focus:ring-gray-300"
              >
                <option :value="100">100</option>
                <option :value="200">200</option>
                <option :value="500">500</option>
              </select>
              <span>条</span>
            </label>
            <button
              @click="load"
              :disabled="loading"
              class="text-xs text-gray-400 hover:text-gray-600 transition-colors"
            >刷新</button>
          </div>
        </div>

        <div v-if="loading || searching" class="h-24 flex items-center justify-center">
          <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
          <span class="ml-2 text-sm text-gray-400">加载中...</span>
        </div>

        <div v-else-if="displayItems.length === 0" class="h-24 flex items-center justify-center text-sm text-gray-400">
          <template v-if="isSearchMode">{{ searchError ? `搜索失败：${searchError}` : '未找到匹配记忆' }}</template>
          <template v-else-if="disabledMsg">长期记忆未启用</template>
          <template v-else-if="errorMsg">加载失败</template>
          <template v-else>暂无长期记忆</template>
        </div>

        <div v-else class="divide-y divide-gray-100">
          <div
            v-for="item in displayItems"
            :key="item.id"
            class="px-4 py-3 hover:bg-gray-50/50 transition-colors group"
          >
            <div class="flex items-start gap-3">
              <div class="flex-1 min-w-0">
                <div class="text-sm text-gray-800">{{ item.memory }}</div>
                <div class="flex items-center gap-3 mt-1">
                  <span v-if="isSearchMode && item.score != null" class="text-xs text-gray-400">相关度 {{ item.score?.toFixed(3) }}</span>
                  <span v-if="item.created_at" class="text-xs text-gray-400">{{ formatDate(item.created_at) }}</span>
                  <span v-if="item.updated_at && item.updated_at !== item.created_at" class="text-xs text-gray-400">更新 {{ formatDate(item.updated_at) }}</span>
                </div>
                <div v-if="item.metadata && Object.keys(item.metadata).length > 0" class="mt-1">
                  <span
                    v-for="(v, k) in item.metadata"
                    :key="k"
                    class="inline-flex items-center px-1.5 py-0.5 mr-1 rounded text-xs bg-gray-100 text-gray-500 font-mono"
                  >{{ k }}: {{ v }}</span>
                </div>
              </div>
              <button
                @click="deleteItem(item.id)"
                class="opacity-0 group-hover:opacity-100 text-xs text-red-400 hover:text-red-600 transition-all shrink-0"
              >删除</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Delete confirm modal -->
      <div v-if="confirmDeleteId" class="fixed inset-0 z-50 flex items-center justify-center">
        <div class="absolute inset-0 bg-black/20" @click="confirmDeleteId = null"></div>
        <div class="relative bg-white border border-gray-200 rounded-xl shadow-xl p-6 w-80">
          <div class="text-sm font-medium text-gray-900 mb-2">确认删除</div>
          <div class="text-sm text-gray-500 mb-4">此操作不可撤销，确定要删除这条记忆吗？</div>
          <div class="flex gap-2 justify-end">
            <button @click="confirmDeleteId = null" class="px-3 py-1.5 text-sm border border-gray-200 rounded-lg hover:bg-gray-50">取消</button>
            <button @click="confirmDelete" class="px-3 py-1.5 text-sm bg-red-600 text-white rounded-lg hover:bg-red-700">确认删除</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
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
const confirmDeleteId = ref<string | null>(null)
const fetchSize = ref(200)
const errorMsg = ref('')        // 加载失败的通用错误
const disabledMsg = ref('')     // 长期记忆未启用（后端 400）
const searchError = ref('')

const displayItems = computed(() => isSearchMode.value ? searchItems.value : items.value)

const profileText = computed(() => {
  const p = profile.value?.profile || {}
  return Object.entries(p).map(([k, v]) => `${k}: ${v}`).join('\n')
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
    const data = await api.get('/memory', { params: { top_k: fetchSize.value } })
    items.value = data.items || []
    total.value = data.total || 0
  } catch (e: any) {
    items.value = []; total.value = 0
    const { status, detail } = parseErr(e)
    if (status === 400) disabledMsg.value = detail
    else errorMsg.value = detail
  }
  finally { loading.value = false }
}

const loadProfile = async () => {
  try { profile.value = await api.get('/memory/profile') } catch { /* ignore */ }
}

const doSearch = async () => {
  if (!searchQuery.value.trim()) return
  searching.value = true
  isSearchMode.value = true
  searchError.value = ''
  try {
    const data = await api.post('/memory/search', { query: searchQuery.value, top_k: 20 })
    searchItems.value = data.items || []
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
}

const deleteItem = (id: string) => { confirmDeleteId.value = id }

const confirmDelete = async () => {
  if (!confirmDeleteId.value) return
  try {
    await api.delete(`/memory/${confirmDeleteId.value}`)
    items.value = items.value.filter(i => i.id !== confirmDeleteId.value)
    total.value = Math.max(0, total.value - 1)
  } catch { /* ignore */ }
  finally { confirmDeleteId.value = null }
}

const formatDate = (s: string) => {
  try { return new Date(s).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) }
  catch { return s }
}

onMounted(() => { load(); loadProfile() })
</script>
