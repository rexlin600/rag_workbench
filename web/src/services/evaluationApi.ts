import api from './axios'

export interface EvaluationRunInfo {
  id: number
  name: string
  notes?: string | null
  eval_framework: string
  eval_set_name: string
  collection_name: string
  embedding_provider: string
  embedding_model: string
  llm_provider: string
  llm_model: string
  rerank_enabled: boolean
  total_questions: number
  success_count: number
  avg_latency_s: number
  avg_keyword_recall?: number | null
  avg_context_hit_rate?: number | null
  avg_answer_relevance?: number | null
  avg_faithfulness?: number | null
  avg_context_precision?: number | null
  avg_context_recall?: number | null
  deleted_flag: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface EvaluationResultInfo {
  id: number
  run_id: number
  question_id: string
  category: string
  question: string
  reference_answer?: string | null
  answer_preview: string
  latency_s?: number | null
  context_count: number
  keyword_recall?: number | null
  context_hit_rate?: number | null
  answer_relevance?: number | null
  faithfulness?: number | null
  context_precision?: number | null
  context_recall?: number | null
  error?: string | null
  created_at?: string | null
}

export interface EvaluationRunListResponse {
  items: EvaluationRunInfo[]
  total: number
}

export interface EvaluationResultListResponse {
  items: EvaluationResultInfo[]
  total: number
}

export interface EvaluationTrendPoint {
  id: number
  name: string
  created_at?: string | null
  avg_latency_s: number
  avg_keyword_recall?: number | null
  avg_context_hit_rate?: number | null
  avg_answer_relevance?: number | null
  avg_faithfulness?: number | null
  avg_context_precision?: number | null
  avg_context_recall?: number | null
}

export interface EvaluationTrendResponse {
  points: EvaluationTrendPoint[]
}

export const evaluationApi = {
  listRuns(params?: { page?: number; page_size?: number; collection_name?: string }) {
    return api.get<EvaluationRunListResponse>('/api/v1/evaluations', { params })
  },

  getRun(id: number) {
    return api.get<EvaluationRunInfo>(`/api/v1/evaluations/${id}`)
  },

  getResults(runId: number, params?: { page?: number; page_size?: number }) {
    return api.get<EvaluationResultListResponse>(`/api/v1/evaluations/${runId}/results`, { params })
  },

  getTrend(params?: { collection_name?: string; limit?: number }) {
    return api.get<EvaluationTrendResponse>('/api/v1/evaluations/trend', { params })
  },

  deleteRun(id: number) {
    return api.delete(`/api/v1/evaluations/${id}`)
  },
}
