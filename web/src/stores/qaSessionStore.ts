import { defineStore } from 'pinia'
import { ref } from 'vue'

export interface SessionItem {
  id: number
  title: string
  summary?: string | null
  metadata?: Record<string, any>
  updated_at: string
}

export const useQASessionStore = defineStore('qaSession', () => {
  const sessions = ref<SessionItem[]>([])
  const selectedSessionId = ref<number | null>(null)
  const sessionsLoading = ref(false)

  return { sessions, selectedSessionId, sessionsLoading }
})
