import api from '../axios'

// ─── Eval Config ───────────────────────────────────────────────────────────

export interface EvalConfigRead {
  id: number
  llm_config_id: number
  embedding_config_id: number | null
  embedding_dimension: number
  sampling_rate: number
  daily_token_budget: number
  is_active: boolean
}

export interface EvalConfigUpdate {
  llm_config_id: number
  embedding_config_id?: number | null
  embedding_dimension?: number
  sampling_rate?: number
  daily_token_budget?: number
  is_active?: boolean
}

export const getEvalConfig = (): Promise<EvalConfigRead | null> =>
  api.get('/eval/config').then(r => r.data)

export const upsertEvalConfig = (data: EvalConfigUpdate): Promise<EvalConfigRead> =>
  api.put('/eval/config', data).then(r => r.data)

// ─── Online Eval Metrics ────────────────────────────────────────────────────

export interface OnlineEvalMetricRead {
  id: number
  message_id: number
  session_id: number
  faithfulness: number | null
  answer_relevancy: number | null
  context_precision_wo_ref: number | null
  eval_latency_ms: number | null
  eval_tokens_used: number | null
  error_message: string | null
  created_at: string
}

export interface OnlineMetricsSummary {
  period_days: number
  avg_faithfulness: number | null
  avg_answer_relevancy: number | null
  avg_context_precision_wo_ref: number | null
  scored_count: number
  error_count: number
}

export interface OnlineMetricsListParams {
  page?: number
  page_size?: number
}

export interface OnlineMetricsListResponse {
  items: OnlineEvalMetricRead[]
  total: number
  page: number
  page_size: number
}

export const getOnlineMetrics = (params: OnlineMetricsListParams = {}): Promise<OnlineMetricsListResponse> =>
  api.get('/eval/online/metrics', { params }).then(r => r.data)

export const getOnlineMetricsSummary = (days = 7): Promise<OnlineMetricsSummary> =>
  api.get('/eval/online/metrics/summary', { params: { days } }).then(r => r.data)

// ─── Operational Metrics ───────────────────────────────────────────────────

export interface OperationalSummary {
  period_days: number
  p50_latency_ms: number | null
  p95_latency_ms: number | null
  avg_tokens_used: number | null
  total_messages: number
  fallback_rate: number | null
  positive_feedback_rate: number | null
}

export interface DailyTrendItem {
  date: string
  message_count: number
  avg_latency_ms: number | null
  total_tokens: number | null
  fallback_count: number
  avg_faithfulness: number | null
  avg_answer_relevancy: number | null
  avg_context_precision: number | null
}

export const getOperationalSummary = (days = 7): Promise<OperationalSummary> =>
  api.get('/eval/operational', { params: { days } }).then(r => r.data)

export const getOperationalTrends = (days = 14): Promise<DailyTrendItem[]> =>
  api.get('/eval/operational/trends', { params: { days } }).then(r => r.data)

// ─── Eval Sets ─────────────────────────────────────────────────────────────

export interface EvalSetRead {
  id: number
  name: string
  description: string | null
  item_count: number
  created_at: string
  updated_at: string
}

export interface EvalSetCreate {
  name: string
  description?: string | null
}

export interface EvalSetItemRead {
  id: number
  eval_set_id: number
  question: string
  ground_truth: string
  created_at: string
}

export interface EvalSetItemBulkCreate {
  items: Array<{ question: string; ground_truth: string }>
}

export interface EvalSetItemListResponse {
  items: EvalSetItemRead[]
  total: number
  page: number
  page_size: number
}

export const listEvalSets = (): Promise<EvalSetRead[]> =>
  api.get('/eval/sets').then(r => r.data)

export const createEvalSet = (data: EvalSetCreate): Promise<EvalSetRead> =>
  api.post('/eval/sets', data).then(r => r.data)

export const deleteEvalSet = (setId: number): Promise<void> =>
  api.delete(`/eval/sets/${setId}`)

export const listEvalSetItems = (
  setId: number,
  params: { page?: number; page_size?: number } = {}
): Promise<EvalSetItemListResponse> =>
  api.get(`/eval/sets/${setId}/items`, { params }).then(r => r.data)

export const bulkAddEvalSetItems = (
  setId: number,
  data: EvalSetItemBulkCreate
): Promise<{ added: number }> =>
  api.post(`/eval/sets/${setId}/items/bulk`, data).then(r => r.data)

export const deleteEvalSetItem = (setId: number, itemId: number): Promise<void> =>
  api.delete(`/eval/sets/${setId}/items/${itemId}`)

// ─── Eval Runs ─────────────────────────────────────────────────────────────

export interface EvalRunRead {
  id: number
  eval_set_id: number
  name: string | null
  status: 'pending' | 'running' | 'done' | 'failed'
  total_items: number
  scored_items: number
  avg_faithfulness: number | null
  avg_answer_relevancy: number | null
  avg_context_precision: number | null
  avg_context_recall: number | null
  avg_answer_correctness: number | null
  eval_tokens_used: number
  error_message: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface EvalRunCreate {
  eval_set_id: number
  name?: string | null
}

export interface EvalRunItemRead {
  id: number
  eval_run_id: number
  eval_set_item_id: number
  question: string
  ground_truth: string
  generated_answer: string | null
  retrieved_contexts: string[] | null
  faithfulness: number | null
  answer_relevancy: number | null
  context_precision: number | null
  context_recall: number | null
  answer_correctness: number | null
  item_tokens_used: number
  error_message: string | null
  created_at: string
}

export interface EvalRunItemListResponse {
  items: EvalRunItemRead[]
  total: number
  page: number
  page_size: number
}

export const listEvalRuns = (): Promise<EvalRunRead[]> =>
  api.get('/eval/runs').then(r => r.data)

export const createEvalRun = (data: EvalRunCreate): Promise<EvalRunRead> =>
  api.post('/eval/runs', data).then(r => r.data)

export const getEvalRun = (runId: number): Promise<EvalRunRead> =>
  api.get(`/eval/runs/${runId}`).then(r => r.data)

export const deleteEvalRun = (runId: number): Promise<void> =>
  api.delete(`/eval/runs/${runId}`)

export const listEvalRunItems = (
  runId: number,
  params: { page?: number; page_size?: number } = {}
): Promise<EvalRunItemListResponse> =>
  api.get(`/eval/runs/${runId}/items`, { params }).then(r => r.data)
