<template>
  <div class="flex flex-col h-full overflow-hidden p-4 gap-3 bg-slate-50/50">
    <!-- Header with Toggle Button -->
    <div class="flex-shrink-0 flex items-center justify-between">
      <div class="flex items-center gap-2">
        <span class="p-1.5 bg-indigo-50 text-indigo-600 rounded-lg">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
          </svg>
        </span>
        <h1 class="t-page-title" style="margin: 0;">流程拓扑编排</h1>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          class="text-xs font-semibold text-slate-500 hover:text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 shadow-sm transition-all"
          @click="showHelp = !showHelp"
        >
          {{ showHelp ? '隐藏说明' : '显示说明' }}
        </button>
        <button
          v-if="closable"
          type="button"
          class="text-xs font-semibold text-slate-500 hover:text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 shadow-sm transition-all"
          @click="emit('close')"
        >
          关闭
        </button>
      </div>
    </div>

    <!-- 说明信息 (支持折叠) -->
    <transition name="slide-up">
      <div v-if="showHelp" class="flex-shrink-0 p-4 bg-blue-50/70 rounded-xl border border-blue-200/60 shadow-sm relative transition-all duration-200">
        <button
          type="button"
          class="absolute right-3 top-3 text-blue-400 hover:text-blue-600 p-0.5 rounded transition-all"
          @click="showHelp = false"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
        <div class="flex items-start gap-3">
          <svg class="w-5 h-5 mt-0.5 text-blue-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
              d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7" />
          </svg>
          <div>
            <h2 class="text-sm font-semibold text-blue-700 mb-1">RAG 流程编排</h2>
            <p class="text-sm text-blue-600 leading-6">
              流程图按当前问答配置渲染：稠密∥稀疏∥图三路召回骨架始终展示（未启用为灰显虚线）；精排 / 父块 / Web 等仍按开关省略。实线为主链必经，虚线为可选旁路（意图分流、稀疏、图）。后处理异步，不在请求主链内。
            </p>
          </div>
        </div>
      </div>
    </transition>

    <!-- 流程图：撑满剩余高度 -->
    <div class="flex-1 min-h-0 rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
      <RagFlowChart class="w-full h-full" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import RagFlowChart from '@/components/workflow/RagFlowChart.vue'

defineProps<{
  closable?: boolean
}>()

const emit = defineEmits<{
  close: []
}>()

const showHelp = ref(false)
</script>

<style scoped>
.slide-up-enter-active,
.slide-up-leave-active {
  transition: all 0.25s ease-out;
}
.slide-up-enter-from,
.slide-up-leave-to {
  transform: translateY(-10px);
  opacity: 0;
}
</style>
