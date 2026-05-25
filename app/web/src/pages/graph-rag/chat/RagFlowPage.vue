<template>
  <div class="flex flex-col h-full overflow-hidden p-6 gap-4">
    <!-- 说明信息 -->
    <div class="flex-shrink-0 p-4 bg-blue-50 rounded-lg border border-blue-200">
      <div class="flex items-start gap-3">
        <svg class="w-5 h-5 mt-0.5 text-blue-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
            d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7" />
        </svg>
        <div>
          <h2 class="text-sm font-semibold text-blue-700 mb-1">RAG 流程编排</h2>
          <p class="text-sm text-blue-600 leading-6">
            以下流程图由后端
            <code class="px-1 py-0.5 bg-blue-100 rounded text-xs">api/src/services/graph/graph.py</code>
            中的 LangGraph 定义驱动，实时反映当前代码的实际执行行为。当后端代码中的节点或边发生变化时，刷新页面即可看到最新流程图。
          </p>
        </div>
      </div>
    </div>

    <!-- 流程图：撑满剩余高度 -->
    <div class="flex-1 min-h-0 rounded-xl border border-gray-200 bg-white shadow-sm">
      <RagFlowChart class="w-full h-full" />
    </div>
  </div>
</template>

<script setup lang="ts">
import RagFlowChart from '@/components/workflow/RagFlowChart.vue'
</script>
