<!--
  服务商选择器：带厂商标识图标与搜索的自定义下拉。

  原生 <select> 无法渲染图标，这里用触发按钮 + 浮层列表实现：
  - 触发按钮展示当前厂商图标与中文名
  - 浮层支持关键字过滤、键盘 Enter/Esc、点击外部关闭
  - modelValue 不在目录中（历史自定义厂商）时置顶显示"自定义"项
-->
<template>
  <div ref="rootRef" class="relative">
    <!-- 触发按钮 -->
    <button
      type="button"
      class="w-full flex items-center gap-2 px-2.5 py-2 border border-gray-300 rounded-lg bg-white text-left transition-all hover:border-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-400"
      :class="{ 'ring-2 ring-blue-500 border-blue-400': open }"
      @click="toggle"
    >
      <img
        v-if="selected?.icon_url"
        :src="selected.icon_url"
        class="h-4 w-4 rounded-sm shrink-0 object-contain"
        alt=""
      />
      <span v-else class="h-4 w-4 rounded-sm shrink-0 bg-gray-200 inline-flex items-center justify-center text-[9px] text-gray-500 font-medium">
        {{ (selected?.label || modelValue || '?').slice(0, 1).toUpperCase() }}
      </span>
      <span class="flex-1 truncate text-xs" :class="selected ? 'text-gray-800' : 'text-gray-400'">
        {{ selected?.label || (modelValue ? `${modelValue}（自定义）` : '选择服务商') }}
      </span>
      <svg
        class="h-3.5 w-3.5 text-gray-400 shrink-0 transition-transform"
        :class="{ 'rotate-180': open }"
        viewBox="0 0 20 20" fill="currentColor"
      >
        <path fill-rule="evenodd" d="M5.23 7.21a.75.75 0 011.06.02L10 11.17l3.71-3.94a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z" clip-rule="evenodd" />
      </svg>
    </button>

    <!-- 下拉浮层 -->
    <div
      v-if="open"
      class="absolute z-30 mt-1 w-full max-h-72 overflow-y-auto bg-white border border-gray-200 rounded-lg shadow-lg py-1"
    >
      <div class="sticky top-0 bg-white px-2 pb-1.5 pt-1">
        <input
          ref="searchRef"
          v-model="keyword"
          type="text"
          class="w-full px-2 py-1.5 border border-gray-200 rounded-md text-xs focus:outline-none focus:border-blue-400"
          placeholder="搜索服务商..."
          @keydown.enter.prevent="selectFilteredFirst"
          @keydown.esc.prevent="close"
        />
      </div>
      <!-- 历史自定义值置顶，避免打开编辑时无法回选 -->
      <button
        v-if="customOption"
        type="button"
        class="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-blue-50 transition-colors"
        @click="pick(customOption.value)"
      >
        <span class="h-4 w-4 rounded-sm shrink-0 bg-gray-200 inline-flex items-center justify-center text-[9px] text-gray-500 font-medium">{{ customOption.label.slice(0, 1).toUpperCase() }}</span>
        <span class="flex-1 text-left truncate text-gray-700">{{ customOption.label }}</span>
      </button>
      <button
        v-for="opt in filtered"
        :key="opt.value"
        type="button"
        class="w-full flex items-center gap-2 px-3 py-1.5 text-xs transition-colors"
        :class="opt.value === modelValue ? 'bg-blue-50 text-blue-700' : 'hover:bg-blue-50 text-gray-700'"
        @click="pick(opt.value)"
      >
        <img
          v-if="opt.icon_url"
          :src="opt.icon_url"
          class="h-4 w-4 rounded-sm shrink-0 object-contain"
          alt=""
          loading="lazy"
        />
        <span v-else class="h-4 w-4 rounded-sm shrink-0 bg-gray-100"></span>
        <span class="flex-1 text-left truncate">{{ opt.label }}</span>
        <span v-if="opt.typesLabel" class="text-[10px] text-gray-400 shrink-0">{{ opt.typesLabel }}</span>
      </button>
      <div v-if="!filtered.length && !customOption" class="px-3 py-2 text-xs text-gray-400">无匹配服务商</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount, nextTick } from 'vue'

export interface ProviderOption {
  value: string
  /** 展示名（中文名优先，由调用方决定） */
  label: string
  icon_url?: string
  /** 支持的模型类型标注，如 chat · embedding */
  typesLabel?: string
}

const props = defineProps<{
  modelValue: string
  options: ProviderOption[]
}>()

const emit = defineEmits<{ (e: 'update:modelValue', v: string): void }>()

const open = ref(false)
const keyword = ref('')
const rootRef = ref<HTMLElement | null>(null)
const searchRef = ref<HTMLInputElement | null>(null)

const selected = computed(() => props.options.find((o) => o.value === props.modelValue))

const customOption = computed<ProviderOption | null>(() => {
  if (!props.modelValue || selected.value) return null
  return { value: props.modelValue, label: `${props.modelValue}（自定义）` }
})

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  const list = props.options
  if (!kw) return list
  return list.filter(
    (o) => o.label.toLowerCase().includes(kw) || o.value.toLowerCase().includes(kw),
  )
})

function toggle() {
  if (open.value) close()
  else show()
}

async function show() {
  open.value = true
  keyword.value = ''
  await nextTick()
  searchRef.value?.focus()
}

function close() {
  open.value = false
}

function pick(value: string) {
  emit('update:modelValue', value)
  close()
}

function selectFilteredFirst() {
  const first = filtered.value[0] ?? customOption.value
  if (first) pick(first.value)
}

function onDocClick(e: MouseEvent) {
  if (open.value && rootRef.value && !rootRef.value.contains(e.target as Node)) close()
}

onMounted(() => document.addEventListener('mousedown', onDocClick))
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocClick))
</script>
