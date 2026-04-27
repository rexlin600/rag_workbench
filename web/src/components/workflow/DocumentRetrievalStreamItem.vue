<template>
  <div class="space-y-4">
    <!-- 当前检索结果 -->
    <div v-if="currentStreamSearchResults" class="mb-3">
      <button
        @click="onToggleStreamResults()"
        class="mb-2 group flex items-center gap-2 text-xs transition-colors select-none"
      >
        <div class="flex items-center gap-1.5 px-2 py-1 bg-indigo-50 text-indigo-600 rounded-lg group-hover:bg-indigo-100 transition-colors">
          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18.477 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
          </svg>
          <span class="font-bold tracking-wider text-xs">知识来源</span>
        </div>

        <span class="font-medium text-gray-500 text-xs">找到 {{ currentStreamSearchResults?.results?.length || 0 }} 条相关依据</span>

        <svg
          :class="showCurrentStreamResults ? 'rotate-180' : ''"
          class="w-3 h-3 transition-transform text-gray-400 group-hover:text-indigo-500"
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      <div v-if="showCurrentStreamResults && (currentStreamSearchResults?.results?.length || 0) > 0" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 mb-4">
        <div
          v-for="(result, idx) in currentStreamSearchResults?.results || []"
          :key="result.id"
          :class="['p-2.5 rounded-xl border transition-all cursor-pointer group flex flex-col h-28 overflow-hidden relative', highlightedDocIndex === idx + 1 ? 'border-indigo-500 ring-2 ring-indigo-200 bg-indigo-50 shadow-md transform scale-[1.02] z-10' : 'bg-white border-gray-200 hover:border-indigo-300 hover:shadow-sm']"
          :title="getResultContent(result)"
          @click="onResultClick(idx)"
        >
          <div class="flex items-center justify-between mb-1.5">
            <div class="flex items-center gap-1.5">
              <span class="flex items-center justify-center min-w-[18px] h-[18px] bg-indigo-100 text-indigo-700 text-[10px] font-bold rounded-md shadow-sm border border-indigo-200">
                {{ idx + 1 }}
              </span>
              <span class="text-[10px] font-mono text-gray-400 truncate opacity-75">#{{ result.id }}</span>
            </div>
            <span
              class="text-[9px] font-bold px-1.5 py-0.5 rounded-md"
              :class="isRerankResult(currentStreamSearchResults) ? 'bg-green-50 text-green-700 border border-green-100' : 'bg-indigo-50 text-indigo-700 border border-indigo-100'"
            >
              {{ isRerankResult(currentStreamSearchResults) && 'rerank_score' in result ? formatFloat(result.rerank_score) : formatFloat(result.score) }}
            </span>
          </div>
          <p class="text-xs text-gray-600 leading-relaxed line-clamp-3 group-hover:text-gray-900 transition-colors">
            {{ getResultContent(result) || '暂无内容' }}
          </p>
          <div class="absolute bottom-0 left-0 right-0 h-6 bg-gradient-to-t from-white via-white/80 to-transparent"></div>
        </div>
      </div>
    </div>

    <!-- 思考过程 -->
    <div v-if="currentStreamReasoning" class="mb-4">
      <div class="pl-4 border-l-2 border-purple-200 bg-gradient-to-r from-purple-50/30 to-transparent rounded-r-lg py-1">
        <div class="flex items-center gap-2 text-purple-600 mb-2 select-none">
          <div class="flex items-center gap-1.5 font-bold text-xs">
            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
            </svg>
            <span>深度思考</span>
          </div>
          <span class="w-1 h-1 rounded-full bg-purple-400"></span>
          <span class="font-mono text-[11px] text-purple-500 font-medium bg-purple-50 px-1.5 py-0.5 rounded">{{ formatNumber(currentStreamReasoning.length) }} chars</span>
          <span class="text-[11px] text-purple-400">实时更新中</span>
        </div>

        <div
          ref="reasoningContentRef"
          class="max-h-56 overflow-y-auto rounded-xl border border-purple-100 bg-white/70 px-3 py-2 text-[12px] text-slate-500 italic whitespace-pre-wrap leading-6 shadow-sm"
        >
          {{ currentStreamReasoning }}
        </div>
      </div>
    </div>

    <!-- AI 回答中 -->
    <div class="flex justify-start">
      <div class="max-w-[85%] w-full">
        <div v-if="currentStreamAnswer" class="relative">
          <div class="bg-white/90 backdrop-blur-sm text-gray-800 px-4 py-3 rounded-xl border border-gray-200/60 shadow-sm">
            <div
              v-if="currentStreamAnswerHtml"
              class="prose prose-sm max-w-none"
              v-html="currentStreamAnswerHtml"
              @click="onCitationClick($event)"
            ></div>
            <div v-else class="text-sm leading-relaxed whitespace-pre-wrap text-slate-700">
              {{ currentStreamAnswer }}
            </div>
          </div>
        </div>
        <div v-else class="space-y-2">
          <div class="skeleton-card">
            <div class="skeleton-line w-[82%]"></div>
            <div class="skeleton-line w-[68%]"></div>
            <div class="skeleton-line w-[40%]"></div>
          </div>
          <div class="flex items-center gap-2 px-2 py-1 text-gray-400">
            <span class="flex gap-0.5">
              <span class="w-1 h-1 rounded-full bg-gray-400 animate-bounce" style="animation-delay: 0ms"></span>
              <span class="w-1 h-1 rounded-full bg-gray-400 animate-bounce" style="animation-delay: 150ms"></span>
              <span class="w-1 h-1 rounded-full bg-gray-400 animate-bounce" style="animation-delay: 300ms"></span>
            </span>
            <span class="text-xs">生成中...</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'

type AnyItem = Record<string, any>

const props = defineProps<{
  currentStreamSearchResults: AnyItem | null
  showCurrentStreamResults: boolean
  onToggleStreamResults: () => void
  highlightedDocIndex: number
  getResultContent: (result: AnyItem) => string
  isRerankResult: (results: AnyItem) => boolean
  formatFloat: (value: number) => string
  currentStreamReasoning: string
  formatNumber: (value: string | number) => string
  currentStreamAnswer: string
  currentStreamAnswerHtml: string
  onCitationClick: (event: Event) => void
  onResultClick: (index: number) => void
}>()

const reasoningContentRef = ref<HTMLElement | null>(null)

watch(
  () => props.currentStreamReasoning,
  async () => {
    await nextTick()
    const el = reasoningContentRef.value
    if (!el) return
    el.scrollTop = el.scrollHeight
  }
)
</script>
