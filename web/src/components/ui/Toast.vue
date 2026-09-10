<template>
  <Teleport to="body">
    <TransitionGroup
      name="toast"
      tag="div"
      class="fixed top-4 right-4 z-[100] flex flex-col gap-2 max-w-md w-full"
    >
      <div
        v-for="toast in toasts"
        :key="toast.id"
        :class="getToastClass(toast.type)"
        class="flex items-start gap-3 p-4 rounded-lg shadow-lg border bg-white backdrop-blur-sm animate-in slide-in-from-top-5"
      >
        <component
          :is="getIcon(toast.type)"
          :class="getIconClass(toast.type)"
          class="h-5 w-5 flex-shrink-0 mt-0.5"
        />
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium leading-5">{{ toast.message }}</p>
        </div>
        <button
          @click="removeToast(toast.id)"
          class="flex-shrink-0 text-gray-400 hover:text-gray-600 transition-colors rounded-sm focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-gray-400"
          aria-label="关闭"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
    </TransitionGroup>
  </Teleport>
</template>

<script setup lang="ts">
import { useToast } from '@/composables/useToast'
import { AlertCircle, CheckCircle2, Info, X, XCircle } from 'lucide-vue-next'

const { toasts, removeToast } = useToast()

type ToastType = 'success' | 'error' | 'warning' | 'info'

const getToastClass = (type: ToastType): string => {
  const classes = {
    success: 'bg-green-50 border-green-200 text-green-800',
    error: 'bg-red-50 border-red-200 text-red-800',
    warning: 'bg-yellow-50 border-yellow-200 text-yellow-800',
    info: 'bg-blue-50 border-blue-200 text-blue-800',
  }
  return classes[type]
}

const getIcon = (type: ToastType) => {
  const icons = {
    success: CheckCircle2,
    error: XCircle,
    warning: AlertCircle,
    info: Info,
  }
  return icons[type]
}

const getIconClass = (type: ToastType): string => {
  const classes = {
    success: 'text-green-600',
    error: 'text-red-600',
    warning: 'text-yellow-600',
    info: 'text-blue-600',
  }
  return classes[type]
}
</script>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.3s ease;
}

.toast-enter-from {
  opacity: 0;
  transform: translateX(100%);
}

.toast-leave-to {
  opacity: 0;
  transform: translateX(100%);
}

.toast-move {
  transition: transform 0.3s ease;
}
</style>
