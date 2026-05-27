<template>
  <div class="flex items-center border border-gray-200 rounded-lg bg-white px-4 py-2">
    <template v-for="(step, index) in steps" :key="step.id">
      <!-- 连线（非第一个步骤前显示） -->
      <div
        v-if="index > 0"
        class="flex-1 h-px mx-2"
        :class="getLineColor(index)"
      />

      <!-- 步骤节点 -->
      <div
        class="flex items-center gap-2 cursor-pointer select-none group"
        @click="handleStepClick(step)"
      >
        <!-- 圆点 -->
        <div
          class="flex items-center justify-center w-4 h-4 rounded-full text-[10px] leading-none transition-colors"
          :class="getDotClass(index)"
        >
          <template v-if="isCompleted(index)">
            <svg class="w-2.5 h-2.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="3" d="M5 13l4 4L19 7" />
            </svg>
          </template>
          <template v-else>
            {{ index + 1 }}
          </template>
        </div>

        <!-- 标题 -->
        <span
          class="text-xs transition-colors"
          :class="getTitleClass(index)"
        >
          {{ step.title }}
        </span>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'

/** 步骤定义 */
interface Step {
  id: string
  title: string
  path: string
}

interface Props {
  /** 步骤列表 */
  steps: Step[]
  /** 当前激活步骤的 id */
  current: string
}

const props = defineProps<Props>()

const router = useRouter()

/** 获取当前步骤在数组中的索引 */
const currentIndex = (): number => {
  return props.steps.findIndex((s) => s.id === props.current)
}

/** 判断指定索引的步骤是否已完成（在当前步骤之前） */
const isCompleted = (index: number): boolean => {
  return index < currentIndex()
}

/** 判断指定索引是否为当前步骤 */
const isCurrent = (index: number): boolean => {
  return index === currentIndex()
}

/** 连线颜色：已完成为绿色，否则为灰色 */
const getLineColor = (index: number): string => {
  return isCompleted(index) ? 'bg-green-500' : 'bg-gray-300'
}

/** 圆点样式 */
const getDotClass = (index: number): string => {
  if (isCurrent(index)) {
    return 'bg-gray-900 text-white font-bold'
  }
  if (isCompleted(index)) {
    return 'bg-green-500 text-white'
  }
  return 'border-2 border-gray-300 text-gray-400'
}

/** 标题样式 */
const getTitleClass = (index: number): string => {
  if (isCurrent(index)) {
    return 'text-gray-900 font-bold'
  }
  if (isCompleted(index)) {
    return 'text-gray-700 font-normal'
  }
  return 'text-gray-400 font-normal'
}

/** 点击步骤节点，跳转路由 */
const handleStepClick = (step: Step): void => {
  router.push(step.path)
}
</script>
