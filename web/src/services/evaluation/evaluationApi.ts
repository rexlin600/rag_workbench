import api from '../axios'

export interface MetricConfig {
  enable_retrieval_ranking?: boolean  // MRR, NDCG@5, 命中率（默认 true）
  enable_generation_text?: boolean    // ROUGE-L, Token F1（默认 true）
}

export interface EvaluationTaskCreate {
  eval_set_id: number
  provider: string
  vector_db_name: string
  collection_name: string
  embedding_provider: string
  embedding_model: string
  llm_provider: string
  llm_model: string
  rerank_enabled?: boolean
  eval_mode?: string
  sample_size?: number
  sample_strategy?: string
  selected_categories?: string[]
  metric_config?: MetricConfig
  judge_enabled?: boolean
}

export interface EvaluationTaskInfo {
  id: number
  eval_set_id: number
  collection_name: string
  llm_provider: string
  llm_model: string
  rerank_enabled: boolean
  eval_mode: string
  sample_size: number
  sample_strategy: string
  selected_categories_text?: string | null
  total_candidates: number
  actual_sample_size: number
  status: string
  progress: number
  progress_detail: string
  run_id?: number | null
  error_message?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface EvaluationTaskListResponse {
  items: EvaluationTaskInfo[]
  total: number
}

export interface FeedbackStats {
  total_messages: number
  rated_messages: number
  thumb_up_count: number
  thumb_down_count: number
  satisfaction_rate?: number | null
}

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
  eval_mode: string
  sample_size: number
  sample_strategy: string
  selected_categories_text?: string | null
  total_candidates: number
  total_questions: number
  success_count: number
  avg_latency_s: number
  avg_keyword_recall?: number | null
  avg_context_hit_rate?: number | null
  avg_mrr?: number | null
  avg_ndcg?: number | null
  avg_map?: number | null
  avg_recall_at_k?: number | null
  avg_hits_at_k?: number | null
  avg_rouge_l?: number | null
  avg_bleu?: number | null
  avg_answer_f1?: number | null
  avg_answer_relevance?: number | null
  avg_faithfulness?: number | null
  avg_context_precision?: number | null
  avg_context_recall?: number | null
  deleted_flag: boolean
  is_baseline?: boolean
  baseline_run_id?: number | null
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
  mrr?: number | null
  ndcg?: number | null
  map_score?: number | null
  recall_at_k?: number | null
  hits_at_k?: number | null
  rouge_l?: number | null
  bleu?: number | null
  answer_f1?: number | null
  answer_relevance?: number | null
  faithfulness?: number | null
  context_precision?: number | null
  context_recall?: number | null
  error?: string | null
  baseline_run_id?: number | null
  baseline_metrics?: Record<string, number | null> | null
  metric_deltas?: Record<string, number | null> | null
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
  eval_mode: string
  sample_size: number
  sample_strategy: string
  total_candidates: number
  avg_latency_s: number
  avg_keyword_recall?: number | null
  avg_context_hit_rate?: number | null
  avg_mrr?: number | null
  avg_ndcg?: number | null
  avg_map?: number | null
  avg_recall_at_k?: number | null
  avg_hits_at_k?: number | null
  avg_rouge_l?: number | null
  avg_bleu?: number | null
  avg_answer_f1?: number | null
  avg_answer_relevance?: number | null
  avg_faithfulness?: number | null
  avg_context_precision?: number | null
  avg_context_recall?: number | null
  is_baseline?: boolean
  baseline_run_id?: number | null
}

export interface EvaluationTrendResponse {
  points: EvaluationTrendPoint[]
}

export interface EvaluationBaselineInfo {
  collection_name: string
  run_id: number
  run_name?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export const evaluationApi = {
  listRuns(params?: { page?: number; page_size?: number; collection_name?: string }) {
    return api.get<EvaluationRunListResponse>('/api/v1/evaluations', {
      params,
      timeout: 10000,
    })
  },

  getRun(id: number) {
    return api.get<EvaluationRunInfo>(`/api/v1/evaluations/${id}`)
  },

  getResults(runId: number, params?: { page?: number; page_size?: number }) {
    return api.get<EvaluationResultListResponse>(`/api/v1/evaluations/${runId}/results`, { params })
  },

  getResultsWithBaseline(runId: number, params?: {
    page?: number
    page_size?: number
    baseline_run_id?: number
    sort_by?: string
    metric?: string
  }) {
    return api.get<EvaluationResultListResponse>(`/api/v1/evaluations/${runId}/results`, { params })
  },

  getTrend(params?: { collection_name?: string; limit?: number }) {
    return api.get<EvaluationTrendResponse>('/api/v1/evaluations/trend', {
      params,
      timeout: 10000,
    })
  },

  deleteRun(id: number) {
    return api.delete(`/api/v1/evaluations/${id}`)
  },

  getBaseline(collectionName: string) {
    return api.get<EvaluationBaselineInfo | null>('/api/v1/evaluations/baseline', {
      params: { collection_name: collectionName },
    })
  },

  setBaseline(runId: number) {
    return api.put<EvaluationBaselineInfo>(`/api/v1/evaluations/${runId}/baseline`)
  },

  createTask(payload: EvaluationTaskCreate) {
    return api.post<EvaluationTaskInfo>('/api/v1/evaluations/tasks', payload)
  },

  getTask(id: number) {
    return api.get<EvaluationTaskInfo>(`/api/v1/evaluations/tasks/${id}`)
  },

  listTasks(params?: { page?: number; page_size?: number }) {
    return api.get<EvaluationTaskListResponse>('/api/v1/evaluations/tasks', {
      params,
      timeout: 10000,
    })
  },

  getFeedbackStats(params?: { start_date?: string; end_date?: string }) {
    return api.get<FeedbackStats>('/api/v1/evaluations/feedback-stats', { params })
  },
}
