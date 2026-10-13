<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="visible"
        class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[200] p-4"
        @click.self="handleCancel"
      >
        <Transition name="scale">
          <div
            v-if="visible"
            class="bg-white rounded-lg shadow-xl max-w-md w-full mx-auto"
            @click.stop
          >
            <!-- 弹窗头部 -->
            <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200">
              <div class="flex items-center gap-3">
                <div class="flex-shrink-0 w-10 h-10 rounded-full bg-red-100 flex items-center justify-center">
                  <svg
                    class="w-5 h-5 text-red-600"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
                    />
                  </svg>
                </div>
                <h3 class="text-lg font-semibold text-gray-900">确认删除</h3>
              </div>
              <button
                @click="handleCancel"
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

            <!-- 弹窗内容 -->
            <div class="px-6 py-4">
              <p class="text-sm text-gray-700 mb-2">
                {{ message || `确定要删除 "${title}" 吗？` }}
              </p>
              <p class="text-sm text-red-600 font-medium">此操作不可恢复，请谨慎操作。</p>
              <p v-if="error" class="mt-3 text-sm text-red-600">{{ error }}</p>
            </div>

            <!-- 弹窗底部 -->
            <div class="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200">
              <button
                @click="handleCancel"
                :disabled="loading"
                class="btn"
              >
                取消
              </button>
              <!-- 级联删除（可选）：存在下游产物阻断时由父组件启用 -->
              <button
                v-if="cascadeLabel"
                @click="handleCascade"
                :disabled="loading"
                class="btn border-red-300 text-red-700 hover:bg-red-50"
                :title="`连同下游产物一起删除`"
              >
                <svg
                  v-if="loading"
                  class="animate-spin h-4 w-4"
                  fill="none"
                  viewBox="0 0 24 24"
                >
                  <circle
                    class="opacity-25"
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    stroke-width="4"
                  ></circle>
                  <path
                    class="opacity-75"
                    fill="currentColor"
                    d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                  ></path>
                </svg>
                {{ cascadeLabel }}
              </button>
              <button
                @click="handleConfirm"
                :disabled="loading"
                class="btn btn-danger"
              >
                <svg
                  v-if="loading"
                  class="animate-spin h-4 w-4"
                  fill="none"
                  viewBox="0 0 24 24"
                >
                  <circle
                    class="opacity-25"
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    stroke-width="4"
                  ></circle>
                  <path
                    class="opacity-75"
                    fill="currentColor"
                    d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                  ></path>
                </svg>
                {{ loading ? '删除中...' : '确认删除' }}
              </button>
            </div>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { onUnmounted, watch } from 'vue'

interface Props {
  visible: boolean
  title?: string
  message?: string
  loading?: boolean
  error?: string
  /** 非空时显示「级联删除」按钮，点击触发 cascade 事件（用于存在下游产物被阻断的场景） */
  cascadeLabel?: string
}

interface Emits {
  (e: 'update:visible', value: boolean): void
  (e: 'confirm'): void
  (e: 'cancel'): void
  (e: 'cascade'): void
}

const props = withDefaults(defineProps<Props>(), {
  visible: false,
  title: '',
  message: '',
  loading: false,
  error: '',
  cascadeLabel: '',
})

const emit = defineEmits<Emits>()

const handleConfirm = () => {
  emit('confirm')
}

const handleCascade = () => {
  emit('cascade')
}

const handleCancel = () => {
  emit('update:visible', false)
  emit('cancel')
}

// 处理 ESC 键
const handleEscape = (e: KeyboardEvent) => {
  if (e.key === 'Escape' && props.visible && !props.loading) {
    handleCancel()
  }
}

// 监听 visible 变化，添加/移除 ESC 键监听
watch(
  () => props.visible,
  (newVal) => {
    if (newVal) {
      document.addEventListener('keydown', handleEscape)
    } else {
      document.removeEventListener('keydown', handleEscape)
    }
  },
  { immediate: true }
)

// 组件卸载时清理
onUnmounted(() => {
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

