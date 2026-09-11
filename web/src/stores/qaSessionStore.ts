import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import type { QAConfigDefaults } from '@/services/qa-config/chatConfigApi'
import { appStorage, STORAGE_KEYS } from '@/utils/storage'

export interface SessionItem {
  id: number
  title: string
  summary?: string | null
  metadata?: Record<string, any>
  updated_at: string
}

export interface KbSnapshot {
  qa_config_id?: number
  captured_at?: string
  provider: string
  vector_db_name: string
  collection_name: string
  embedding_config_id?: number
  embedding_provider: string
  embedding_model: string
  dimension?: number
  metric_type?: string
  retrieve_n?: number
  top_k?: number
  similarity_threshold?: number
  enable_rerank?: boolean
  rerank_provider?: string
  rerank_model?: string
  rerank_top_n?: number
  rerank_threshold?: number
}

type HeaderCache = {
  userId?: number
  snapshot: KbSnapshot | null
  qaDefaults: QAConfigDefaults | null
}

function currentUserId(): number | undefined {
  try {
    const raw = localStorage.getItem('user_info')
    if (!raw) return undefined
    const parsed = JSON.parse(raw)
    return typeof parsed?.id === 'number' ? parsed.id : undefined
  } catch {
    return undefined
  }
}

function readHeaderCache(): HeaderCache {
  const empty: HeaderCache = { snapshot: null, qaDefaults: null }
  const raw = appStorage.getItem(STORAGE_KEYS.KB_HEADER_CACHE)
  if (!raw) return empty
  try {
    const parsed = JSON.parse(raw) as HeaderCache
    const userId = currentUserId()
    if (parsed.userId != null && userId != null && parsed.userId !== userId) {
      return empty
    }
    return {
      userId,
      snapshot: parsed.snapshot || null,
      qaDefaults: parsed.qaDefaults || null,
    }
  } catch {
    return empty
  }
}

export const useQASessionStore = defineStore('qaSession', () => {
  const sessions = ref<SessionItem[]>([])
  const selectedSessionId = ref<number | null>(null)
  const sessionsLoading = ref(false)

  const cached = readHeaderCache()
  const kbSnapshot = ref<KbSnapshot | null>(cached.snapshot)
  const qaDefaults = ref<QAConfigDefaults | null>(cached.qaDefaults)

  const persistHeaderCache = () => {
    appStorage.setItem(STORAGE_KEYS.KB_HEADER_CACHE, JSON.stringify({
      userId: currentUserId(),
      snapshot: kbSnapshot.value,
      qaDefaults: qaDefaults.value,
    } satisfies HeaderCache))
  }

  watch([kbSnapshot, qaDefaults], persistHeaderCache, { deep: true })

  const clearHeaderCache = () => {
    kbSnapshot.value = null
    qaDefaults.value = null
    appStorage.removeItem(STORAGE_KEYS.KB_HEADER_CACHE)
  }

  return {
    sessions,
    selectedSessionId,
    sessionsLoading,
    kbSnapshot,
    qaDefaults,
    clearHeaderCache,
  }
})
