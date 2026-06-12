import { defineStore } from 'pinia'
import { ref } from 'vue'
import type {
  OperationalSummary,
  DailyTrendItem,
  OnlineMetricsSummary,
} from '@/services/eval/evalApi'
import {
  getOperationalSummary,
  getOperationalTrends,
  getOnlineMetricsSummary,
} from '@/services/eval/evalApi'

export const useEvalStore = defineStore('eval', () => {
  const trendDays = ref(7)

  const operationalSummary = ref<OperationalSummary | null>(null)
  const dailyTrends = ref<DailyTrendItem[]>([])
  const onlineSummary = ref<OnlineMetricsSummary | null>(null)

  const loadingOps = ref(false)
  const loadingOnline = ref(false)

  const loadOperational = async (days?: number) => {
    const d = days ?? trendDays.value
    loadingOps.value = true
    try {
      const [summary, trends] = await Promise.all([
        getOperationalSummary(d),
        getOperationalTrends(d),
      ])
      operationalSummary.value = summary
      dailyTrends.value = trends
    } finally {
      loadingOps.value = false
    }
  }

  const loadOnline = async (days?: number) => {
    const d = days ?? trendDays.value
    loadingOnline.value = true
    try {
      onlineSummary.value = await getOnlineMetricsSummary(d)
    } finally {
      loadingOnline.value = false
    }
  }

  return {
    trendDays,
    operationalSummary,
    dailyTrends,
    onlineSummary,
    loadingOps,
    loadingOnline,
    loadOperational,
    loadOnline,
  }
})
