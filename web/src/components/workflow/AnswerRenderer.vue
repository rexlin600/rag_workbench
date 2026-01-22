<template>
  <div class="bg-white border border-gray-200 rounded-lg p-4 h-full flex flex-col overflow-hidden">
    <!-- 头部操作栏 -->
    <div class="flex items-center justify-between mb-3">
      <h3 class="text-lg font-semibold text-gray-900">AI 回答</h3>
      <div class="flex gap-2">
        <button
          v-if="answer"
          @click="copyAnswer"
          class="text-sm text-gray-600 hover:text-blue-600 transition-colors"
          title="复制答案"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
          </svg>
        </button>
        <button
          v-if="answer"
          @click="clearAnswer"
          class="text-sm text-gray-600 hover:text-red-600 transition-colors"
          title="清空答案"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
          </svg>
        </button>
      </div>
    </div>

    <!-- 答案内容 (Markdown 渲染) -->
    <div v-if="answer || isGenerating" class="min-h-[100px] flex-1 overflow-y-auto">
      <!-- 生成中状态 -->
      <div v-if="isGenerating && !answer" class="flex items-center gap-2 text-gray-400">
        <svg class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
          <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
          <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
        </svg>
        <span class="text-sm">正在生成答案...</span>
      </div>

      <!-- Markdown 渲染 -->
      <div
        v-else
        v-html="renderedMarkdown"
        class="prose prose-sm max-w-none markdown-body"
      ></div>

      <!-- 光标闪烁效果（生成中） -->
      <span v-if="isGenerating && answer" class="inline-block w-0.5 h-4 bg-blue-600 animate-pulse ml-0.5"></span>
    </div>

    <!-- 空状态 -->
    <div
      v-else
      class="flex-1 flex flex-col items-center justify-center text-gray-400"
    >
      <svg class="w-12 h-12 mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
      </svg>
      <p class="text-sm">提交问题后，AI 将基于知识库内容生成答案</p>
    </div>

    <!-- 统计信息 -->
    <div
      v-if="stats"
      class="mt-4 pt-3 border-t border-gray-200 flex items-center gap-4 text-xs text-gray-500"
    >
      <span>检索: {{ stats.search_time?.toFixed(2) }}s</span>
      <span>生成: {{ stats.generation_time?.toFixed(2) }}s</span>
      <span>总耗时: {{ stats.total_time?.toFixed(2) }}s</span>
      <span>Tokens: {{ stats.total_tokens }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

// 配置 marked
marked.setOptions({
  breaks: true,  // 支持 GFM 换行
  gfm: true,     // 启用 GitHub Flavored Markdown
})

const answer = ref('')
const isGenerating = ref(false)
const stats = ref<any>(null)

const renderedMarkdown = computed(() => {
  if (!answer.value) return ''
  // 使用 marked 渲染 Markdown
  const rawHtml = marked(answer.value) as string
  // 使用 DOMPurify 清理 XSS
  return DOMPurify.sanitize(rawHtml)
})

const copyAnswer = async () => {
  try {
    await navigator.clipboard.writeText(answer.value)
    // 可以添加 toast 提示
    console.log('答案已复制到剪贴板')
  } catch {
    console.error('复制失败')
  }
}

const clearAnswer = () => {
  answer.value = ''
  stats.value = null
}

// 暴露方法供父组件调用
defineExpose({
  appendAnswer: (chunk: string) => {
    answer.value += chunk
  },
  setAnswer: (newAnswer: string) => {
    answer.value = newAnswer
  },
  setGenerating: (generating: boolean) => {
    isGenerating.value = generating
  },
  setStats: (newStats: any) => {
    stats.value = newStats
  },
  reset: () => {
    answer.value = ''
    isGenerating.value = false
    stats.value = null
  }
})
</script>

<style scoped>
/* Markdown 样式 */
.markdown-body {
  color: #1f2937;
  line-height: 1.6;
}

.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4),
.markdown-body :deep(h5),
.markdown-body :deep(h6) {
  font-weight: 600;
  margin-top: 1.5em;
  margin-bottom: 0.5em;
  line-height: 1.25;
}

.markdown-body :deep(h1) { font-size: 1.5em; }
.markdown-body :deep(h2) { font-size: 1.25em; }
.markdown-body :deep(h3) { font-size: 1.125em; }

.markdown-body :deep(p) {
  margin-top: 0;
  margin-bottom: 1em;
}

.markdown-body :deep(code) {
  background-color: #f3f4f6;
  border-radius: 0.25rem;
  font-size: 0.875em;
  padding: 0.125rem 0.25rem;
}

.markdown-body :deep(pre) {
  background-color: #f3f4f6;
  border-radius: 0.375rem;
  font-size: 0.875em;
  line-height: 1.5;
  margin-top: 0;
  margin-bottom: 1em;
  overflow-x: auto;
  padding: 0.75rem;
}

.markdown-body :deep(pre code) {
  background-color: transparent;
  padding: 0;
}

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin-top: 0;
  margin-bottom: 1em;
  padding-left: 1.5em;
}

.markdown-body :deep(li) {
  margin-top: 0.25em;
  margin-bottom: 0.25em;
}

.markdown-body :deep(blockquote) {
  border-left: 4px solid #d1d5db;
  color: #6b7280;
  font-style: italic;
  margin-top: 0;
  margin-bottom: 1em;
  padding-left: 1em;
}

.markdown-body :deep(table) {
  border-collapse: collapse;
  width: 100%;
  margin-bottom: 1em;
}

.markdown-body :deep(table th),
.markdown-body :deep(table td) {
  border: 1px solid #e5e7eb;
  padding: 0.5rem;
  text-align: left;
}

.markdown-body :deep(table th) {
  background-color: #f9fafb;
  font-weight: 600;
}

.markdown-body :deep(a) {
  color: #2563eb;
  text-decoration: underline;
}

.markdown-body :deep(a:hover) {
  color: #1d4ed8;
}

.markdown-body :deep(hr) {
  border-color: #e5e7eb;
  margin: 1.5em 0;
}
</style>
