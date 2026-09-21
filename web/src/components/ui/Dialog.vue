<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="visible"
        class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[200] p-4"
        @click.self="closeOnClickOutside ? handleClose : () => {}"
      >
        <Transition name="scale">
          <div
            v-if="visible"
            class="bg-white rounded-lg shadow-xl w-full flex flex-col max-h-[90vh]"
            :class="widthClass"
            @click.stop
          >
            <!-- 弹窗头部 -->
            <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 flex-shrink-0">
              <h3 class="text-lg font-semibold text-gray-900">{{ title }}</h3>
              <button
                @click="handleClose"
                class="p-1 text-gray-400 hover:text-gray-600 transition-colors rounded-sm focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-gray-400"
                aria-label="关闭"
              >
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M6 18L18 6M6 6l12 12"
                  />
                </svg>
              </button>
            </div>

            <!-- 弹窗内容 (可滚动) -->
            <div class="overflow-y-auto flex-1" :class="bodyClass || 'px-6 py-4'">
              <slot></slot>
            </div>

            <!-- 弹窗底部 -->
            <div v-if="$slots.footer" class="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200 flex-shrink-0">
              <slot name="footer"></slot>
            </div>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { onUnmounted, watch, computed } from 'vue'

interface Props {
  visible: boolean
  title?: string
  width?: string // e.g., 'max-w-md', 'max-w-lg', 'max-w-xl', 'max-w-2xl'
  closeOnClickOutside?: boolean // 是否允许点击空白区域关闭
  bodyClass?: string // 覆盖内容区默认内边距（px-6 py-4）
}

interface Emits {
  (e: 'update:visible', value: boolean): void
  (e: 'close'): void
}

const props = withDefaults(defineProps<Props>(), {
  visible: false,
  title: '',
  width: 'max-w-2xl', // Default width
  closeOnClickOutside: false, // 默认禁止点击空白区域关闭，防止误操作丢失表单数据
  bodyClass: ''
})

const emit = defineEmits<Emits>()

const widthClass = computed(() => props.width)

const handleClose = () => {
  emit('update:visible', false)
  emit('close')
}

// 处理 ESC 键
const handleEscape = (e: KeyboardEvent) => {
  if (e.key === 'Escape' && props.visible) {
    handleClose()
  }
}

// 监听 visible 变化，添加/移除 ESC 键监听
watch(
  () => props.visible,
  (newVal) => {
    if (newVal) {
      document.body.style.overflow = 'hidden' // Prevent body scrolling
      document.addEventListener('keydown', handleEscape)
    } else {
      document.body.style.overflow = '' // Restore body scrolling
      document.removeEventListener('keydown', handleEscape)
    }
  },
  { immediate: true }
)

// 组件卸载时清理
onUnmounted(() => {
  document.body.style.overflow = ''
  document.removeEventListener('keydown', handleEscape)
})
</script>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.scale-enter-active,
.scale-leave-active {
  transition: all 0.2s ease;
}

.scale-enter-from,
.scale-leave-to {
  opacity: 0;
  transform: scale(0.95);
}
</style>
