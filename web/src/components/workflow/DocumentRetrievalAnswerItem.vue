<template>
  <div class="flex justify-start">
    <div class="max-w-[85%] w-full">
      <!-- 检索结果（如果有） -->
      <div v-if="item.searchResults" class="mb-3">
        <button
          @click="onToggleHistoryResults(item)"
          class="mb-2 group flex items-center gap-2 text-xs transition-colors select-none"
        >
          <div class="flex items-center gap-1.5 px-2 py-1 bg-indigo-50 text-indigo-600 rounded-lg group-hover:bg-indigo-100 transition-colors">
            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18 18.247 18.477 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
            </svg>
            <span class="font-bold tracking-wider text-xs">知识来源</span>
          </div>

          <span class="font-medium text-gray-500 text-xs">找到 {{ item.searchResults?.results?.length || 0 }} 条相关依据</span>

          <svg
            :class="item.showResults ? 'rotate-180' : ''"
            class="w-3 h-3 transition-transform text-gray-400 group-hover:text-indigo-500"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
          </svg>

          <div v-if="item.qaStats" class="ml-auto text-[11px] text-gray-500 font-medium bg-gray-100 px-1.5 py-0.5 rounded">
            耗时 {{ (item.qaStats.search_time * 1000).toFixed(0) }}ms
          </div>
        </button>

        <div v-if="item.loadingResults" class="text-xs text-gray-400 mb-2">
          正在加载详情...
        </div>
        <div v-if="item.loadingResults" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 mb-4">
          <div v-for="i in 4" :key="i" class="p-2.5 rounded-xl border border-gray-200 bg-white h-28">
            <div class="skeleton-line w-[40%]"></div>
            <div class="skeleton-line w-[90%]"></div>
            <div class="skeleton-line w-[70%]"></div>
          </div>
        </div>

        <!-- 检索结果内容 - Grid 布局 -->
        <div v-if="item.showResults && (item.searchResults?.results?.length || 0) > 0" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 mb-4">
          <div
            v-for="(result, idx) in item.searchResults?.results || []"
            :key="result.id"
            :class="['p-2.5 rounded-xl border transition-all cursor-pointer group flex flex-col h-28 overflow-hidden relative', highlightedDocIndex === idx + 1 ? 'border-indigo-500 ring-2 ring-indigo-200 bg-indigo-50 shadow-md transform scale-[1.02] z-10' : 'bg-white border-gray-200 hover:border-indigo-300 hover:shadow-sm']"
            :title="getResultContent(result)"
          >
            <!-- 顶部：ID 和 序号 -->
            <div class="flex items-center justify-between mb-1.5">
              <div class="flex items-center gap-1.5">
                <!-- 序号徽章 -->
                <span class="flex items-center justify-center min-w-[18px] h-[18px] bg-indigo-100 text-indigo-700 text-[10px] font-bold rounded-md shadow-sm border border-indigo-200">
                  {{ idx + 1 }}
                </span>
                <!-- 数据库ID -->
                <span class="text-[10px] font-mono text-gray-400 truncate opacity-75">#{{ result.id }}</span>
              </div>
              <!-- 分数 -->
              <span
                class="text-[9px] font-bold px-1.5 py-0.5 rounded-md"
                :class="isRerankResult(item.searchResults) ? 'bg-green-50 text-green-700 border border-green-100' : 'bg-indigo-50 text-indigo-700 border border-indigo-100'"
              >
                {{ isRerankResult(item.searchResults) && 'rerank_score' in result ? formatFloat(result.rerank_score) : formatFloat(result.score) }}
              </span>
            </div>

            <!-- 简略内容 -->
            <p class="text-xs text-gray-600 leading-relaxed line-clamp-3 group-hover:text-gray-900 transition-colors">
              {{ getResultContent(result) || '暂无内容' }}
            </p>
            <!-- 底部渐变遮罩 -->
            <div class="absolute bottom-0 left-0 right-0 h-6 bg-gradient-to-t from-white via-white/80 to-transparent"></div>
          </div>
        </div>
      </div>

      <!-- 思考过程（DeepSeek 风格） -->
      <div v-if="item.reasoningContent" class="mb-4">
        <div class="pl-4 border-l-2 border-gray-200 hover:border-gray-300 transition-colors">
          <button
            type="button"
            class="flex items-center gap-2 transition-colors mb-1 select-none text-left"
            @click="onToggleReasoning(item)"
          >
            <div class="flex items-center gap-1.5 text-purple-600 font-bold text-xs">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
              </svg>
              <span>深度思考</span>
            </div>
            <span v-if="item.qaStats?.reasoning_time" class="text-[11px] text-gray-500 font-medium bg-gray-100 px-1.5 py-0.5 rounded">
               耗时 {{ formatNumber((item.qaStats.reasoning_time * 1000).toFixed(0)) }}ms
            </span>
            <svg
              class="w-3 h-3 text-gray-400 transition-transform"
              :class="item.showReasoning ? 'rotate-180' : ''"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </button>

          <div
            class="text-[12px] text-gray-400 italic whitespace-pre-wrap"
            :class="item.showReasoning ? '' : 'line-clamp-3'"
          >
            {{ item.reasoningContent }}
          </div>
        </div>
      </div>

      <!-- 回答内容 -->
      <div class="relative">
        <div class="bg-white/90 backdrop-blur-sm text-gray-800 px-4 py-3 rounded-xl border border-gray-200/60 shadow-sm">
          <div class="prose prose-sm max-w-none" v-html="item.html" @click="onCitationClick($event, item)"></div>
          <div v-if="item.status === 'failed'" class="mt-2 text-xs text-red-500 flex items-center gap-2">
            <span>保存失败</span>
            <button class="underline" @click="onRetry(item)">重试</button>
          </div>
        </div>
        <div class="answer-meta-row">
          <div
            v-if="item.qaStats"
            class="answer-meta-stats"
          >
            <span v-if="buildMetaStatsLine(item.qaStats)">{{ buildMetaStatsLine(item.qaStats) }}</span>
          </div>
          <div class="answer-meta-actions">
            <button
              class="icon-action"
              :class="item.feedback === 'up' ? 'icon-action-active' : ''"
              title="喜欢"
              @click="onToggleFeedback(item._listIndex, 'up')"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.6" d="M8 10.5V7a4 4 0 014-4l.5 3.5H17a2 2 0 012 2l-1.2 5.3a2 2 0 01-2 1.6H9.5a1.5 1.5 0 01-1.5-1.5V10.5Zm-3 0h3v6H5a2 2 0 01-2-2v-2a2 2 0 012-2Z"/>
              </svg>
            </button>
            <button
              class="icon-action"
              :class="item.feedback === 'down' ? 'icon-action-active' : ''"
              title="不喜欢"
              @click="onToggleFeedback(item._listIndex, 'down')"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.6" d="M16 13.5V17a4 4 0 01-4 4l-.5-3.5H7a2 2 0 01-2-2l1.2-5.3a2 2 0 012-1.6h5.3a1.5 1.5 0 011.5 1.5v3.4Zm3 0h-3v-6h3a2 2 0 012 2v2a2 2 0 01-2 2Z"/>
              </svg>
            </button>
            <button
              class="icon-action"
              title="复制"
              @click="onCopy(item.content)"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <rect x="9" y="9" width="10" height="10" rx="2" stroke-width="1.6"/>
                <rect x="5" y="5" width="10" height="10" rx="2" stroke-width="1.6"/>
              </svg>
            </button>
            <button
              class="icon-action"
              title="重新生成"
              @click="onRegenerate(item._listIndex)"
            >
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.6" d="M4 4v6h6M20 20v-6h-6M5 9a7 7 0 0111-3l2-2m-1 14a7 7 0 01-11 3l-2 2" />
              </svg>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
type AnyItem = Record<string, any>

defineProps<{
  item: AnyItem
  highlightedDocIndex: number
  onToggleHistoryResults: (item: AnyItem) => void
  onToggleReasoning: (item: AnyItem) => void
  getResultContent: (result: AnyItem) => string
  isRerankResult: (results: AnyItem) => boolean
  formatFloat: (value: number) => string
  formatNumber: (value: string | number) => string
  onCitationClick: (event: Event, item: AnyItem) => void
  onToggleFeedback: (index: number | undefined, type: 'up' | 'down') => void
  onCopy: (value: string) => void
  onRegenerate: (index?: number) => void
  onRetry: (item: AnyItem) => void
}>()

const buildMetaStatsLine = (qaStats: AnyItem) => {
  if (!qaStats) return ''
  const timeParts: string[] = []
  if (qaStats.search_time != null) {
    timeParts.push(`检索=${((qaStats.search_time || 0)).toFixed(2)}秒`)
  }
  if (qaStats.rerank_time != null) {
    timeParts.push(`重排=${((qaStats.rerank_time || 0)).toFixed(2)}秒`)
  }
  if (qaStats.reasoning_time != null) {
    timeParts.push(`思考=${((qaStats.reasoning_time || 0)).toFixed(2)}秒`)
  }
  if (qaStats.generation_time != null) {
    timeParts.push(`生成=${((qaStats.generation_time || 0)).toFixed(2)}秒`)
  }
  if (qaStats.total_time != null) {
    timeParts.push(`总计=${((qaStats.total_time || 0)).toFixed(2)}秒`)
  }

  const tokenParts: string[] = []
  const hasAnyToken =
    qaStats.input_tokens != null ||
    qaStats.rerank_tokens != null ||
    qaStats.reasoning_tokens != null ||
    qaStats.output_tokens != null ||
    qaStats.total_tokens != null
  if (hasAnyToken) {
    tokenParts.push(`输入=${qaStats.input_tokens ?? '0'}Token`)
    tokenParts.push(`重排=${qaStats.rerank_tokens ?? '0'}Token`)
    tokenParts.push(`思考=${qaStats.reasoning_tokens ?? '0'}Token`)
    tokenParts.push(`输出=${qaStats.output_tokens ?? '0'}Token`)
  }

  const parts: string[] = []
  if (timeParts.length > 0) {
    parts.push(`${timeParts.join(' ')}`)
  }
  if (tokenParts.length > 0) {
    parts.push(`${tokenParts.join(' ')}`)
  }
  return parts.join(' | ')
}
</script>

<style scoped>
.icon-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: 6px;
  color: #9ca3af;
  transition: background-color 120ms ease, color 120ms ease, transform 120ms ease;
}

.icon-action:hover {
  background-color: rgba(15, 23, 42, 0.04);
  color: #111827;
  transform: translateY(-1px);
}

.icon-action-active {
  color: #111827;
}

.answer-meta-row {
  margin-top: 10px;
  padding-top: 6px;
  border-top: 1px solid rgba(229, 231, 235, 0.7);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.answer-meta-stats {
  font-size: 12px;
  color: #9ca3af;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
}

.answer-meta-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #9ca3af;
  line-height: 1;
}

.answer-meta-actions svg {
  display: block;
}
</style>
