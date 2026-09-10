<template>
  <Transition name="palette-fade">
    <div v-if="open" class="palette-mask" @click="$emit('update:open', false)">
      <div class="palette" @click.stop @keydown="handleKeyDown">
        <input
          ref="inputRef"
          v-model="query"
          class="palette-input"
          placeholder="跳转到任意页面…"
          spellcheck="false"
        />
        <div class="palette-list" ref="listRef">
          <div v-if="groupedItems.length === 0" class="empty-state">
            未找到结果
          </div>
          <div v-for="[group, items] in groupedItems" :key="group">
            <div class="palette-section">{{ group }}</div>
            <div
              v-for="item in items"
              :key="item.path"
              :class="['palette-item', activePath === item.path ? 'active' : '']"
              @click="handleNavigate(item.path)"
              @mouseenter="activePath = item.path"
            >
              <component :is="item.icon" :size="14" class="palette-icon" />
              <span>{{ item.title }}</span>
              <span class="palette-hint">{{ item.path }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { USER_ALLOWED_PATHS } from '@/router/authPaths'
import {
  Upload,
  Scissors,
  Box,
  Layers,
  Database,
  FileText,
  Search,
  Cpu,
  SortAsc,
  Bot,
  FileCode,
  Settings2,
  FileSearch,
  BarChart2,
  Brain,
  ClipboardList,
  PlayCircle,
  Globe,
} from 'lucide-vue-next'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const router = useRouter()
const userStore = useUserStore()
const query = ref('')
const activePath = ref('')
const inputRef = ref<HTMLInputElement | null>(null)
const listRef = ref<HTMLElement | null>(null)

const groupMap: Record<string, string> = {
  pipeline: '文档加工',
  resource: '资源管理',
  workbench: '知识问答',
  evaluation: '问答评估',
  'ai-config': 'AI 配置',
  'qa-config': '问答配置',
  other: '其他',
}

const GROUP_ORDER = ['知识问答', '问答配置', '问答评估', '文档加工', '资源管理', 'AI 配置', '其他']

const iconMap: Record<string, any> = {
  '/pipeline/document-load': Upload,
  '/pipeline/document-chunk': Scissors,
  '/pipeline/document-embed': Box,
  '/pipeline/vector-store': Database,
  '/pipeline/collection-func': Layers,
  '/pipeline/similarity-search': Search,
  '/resource/loaded-documents': FileText,
  '/resource/chunked-documents': Scissors,
  '/resource/embedded-documents': Box,
  '/resource/collections': Layers,
  '/resource/vector-stores': Database,
  '/workbench/qna': FileSearch,
  '/workbench/retrieval-quality': BarChart2,
  '/workbench/memory-management': Brain,
  '/evaluation/eval-sets': ClipboardList,
  '/evaluation/runs': PlayCircle,
  '/evaluation/analysis': BarChart2,
  '/ai-config/llm-configs': Bot,
  '/ai-config/embedding-configs': Cpu,
  '/ai-config/vector-databases': Database,
  '/ai-config/rerank-configs': SortAsc,
  '/ai-config/prompt-templates': FileCode,
  '/ai-config/web-search-configs': Globe,
  '/qa-config/chat': Settings2,
}

const allItems = computed(() => {
  const routes = router.getRoutes()
  // Mirror main.ts guard: treat missing user info as regular user (fail-closed)
  const role = userStore.currentUser?.role
  const isUserRole = !role || role === 'user'
  return routes
    .filter(r => {
      if (!r.meta?.title) return false
      if (r.path === '/login' || r.path === '/register') return false
      if (r.path.includes(':')) return false
      if (isUserRole && !USER_ALLOWED_PATHS.includes(r.path)) return false
      return true
    })
    .map(r => ({
      path: r.path,
      title: r.meta.title as string,
      group: groupMap[(r.meta.menu as string) || 'other'] || '工作台',
      icon: iconMap[r.path] || FileText
    }))
})

const filteredItems = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return allItems.value
  return allItems.value.filter(it => 
    it.title.toLowerCase().includes(q) || 
    it.path.toLowerCase().includes(q) ||
    it.group.toLowerCase().includes(q)
  )
})

const groupedItems = computed(() => {
  const groups: Record<string, any[]> = {}
  filteredItems.value.forEach(it => {
    if (!groups[it.group]) groups[it.group] = []
    groups[it.group].push(it)
  })
  return Object.entries(groups).sort((a, b) => {
    const ia = GROUP_ORDER.indexOf(a[0])
    const ib = GROUP_ORDER.indexOf(b[0])
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib)
  })
})

const flatItems = computed(() => filteredItems.value)

watch(() => props.open, (newVal) => {
  if (newVal) {
    query.value = ''
    if (flatItems.value.length > 0) {
      activePath.value = flatItems.value[0].path
    }
    setTimeout(() => {
      inputRef.value?.focus()
    }, 50)
  }
})

watch(filteredItems, (newItems) => {
  if (newItems.length > 0) {
    if (!newItems.find(it => it.path === activePath.value)) {
      activePath.value = newItems[0].path
    }
  } else {
    activePath.value = ''
  }
})

const handleNavigate = (path: string) => {
  router.push(path)
  emit('update:open', false)
}

const handleKeyDown = (e: KeyboardEvent) => {
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    if (!flatItems.value.length) return
    const idx = flatItems.value.findIndex(it => it.path === activePath.value)
    const nextIdx = (idx + 1) % flatItems.value.length
    activePath.value = flatItems.value[nextIdx].path
    scrollToActive()
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    if (!flatItems.value.length) return
    const idx = flatItems.value.findIndex(it => it.path === activePath.value)
    const nextIdx = (idx - 1 + flatItems.value.length) % flatItems.value.length
    activePath.value = flatItems.value[nextIdx].path
    scrollToActive()
  } else if (e.key === 'Enter') {
    if (activePath.value) {
      handleNavigate(activePath.value)
    }
  } else if (e.key === 'Escape') {
    emit('update:open', false)
  }
}

const scrollToActive = () => {
  setTimeout(() => {
    const activeEl = listRef.value?.querySelector('.palette-item.active')
    if (activeEl) {
      activeEl.scrollIntoView({ block: 'nearest' })
    }
  }, 10)
}

const handleGlobalKey = (e: KeyboardEvent) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    emit('update:open', !props.open)
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleGlobalKey)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleGlobalKey)
})
</script>

<style scoped>
.palette-fade-enter-active,
.palette-fade-leave-active {
  transition: opacity var(--dur-fast) var(--ease-out);
}

.palette-fade-enter-from,
.palette-fade-leave-to {
  opacity: 0;
}

.empty-state {
  padding: 32px 16px;
  text-align: center;
  color: var(--fg-subtle);
  font-size: var(--text-base);
}

.palette-icon {
  color: var(--ink-500);
  flex-shrink: 0;
}

.palette-item.active .palette-icon {
  color: var(--ink-950);
}
</style>
