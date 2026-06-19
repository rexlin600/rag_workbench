import api from '../axios'

// ─── Eval Config ───────────────────────────────────────────────────────────

export interface EvalConfigRead {
  id: number
  llm_config_id: number
  embedding_config_id: number | null
  embedding_dimension: number
  collection_config: Record<string, unknown> | null
}

export interface EvalConfigUpdate {
  llm_config_id: number
  embedding_config_id?: number | null
  embedding_dimension?: number
  collection_config?: Record<string, unknown> | null
}

export const getEvalConfig = (): Promise<EvalConfigRead | null> =>
  api.get('/eval/config').then(r => r.data)

export const upsertEvalConfig = (data: EvalConfigUpdate): Promise<EvalConfigRead> =>
  api.put('/eval/config', data).then(r => r.data)

// ─── Eval Sets ─────────────────────────────────────────────────────────────

export interface EvalSetRead {
  id: number
  name: string
  description: string | null
  item_count: number
  created_at: string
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
  category: string | null
  difficulty: string | null
  expected_keywords: string | null
  source: string | null
  remark: string | null
  created_at: string
}

export interface EvalSetItemInput {
  question: string
  ground_truth: string
  category?: string | null
  difficulty?: string | null
  expected_keywords?: string | null
  source?: string | null
  remark?: string | null
}

export interface EvalSetItemBulkCreate {
  items: EvalSetItemInput[]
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

export interface EvalSetUploadResult {
  success: boolean
  id: number
  name: string
  added: number
  overwritten: boolean
}

export const uploadEvalSet = (file: File, name: string, description?: string): Promise<EvalSetUploadResult> => {
  const form = new FormData()
  form.append('file', file)
  form.append('name', name)
  if (description) form.append('description', description)
  return api.post('/eval/sets/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } }).then(r => r.data)
}

export const listEvalSetItems = (
  setId: number,
  params: { page?: number; page_size?: number; category?: string; difficulty?: string } = {}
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
  category: string | null
  difficulty: string | null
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

export const listEvalRuns = (params: { eval_set_id?: number } = {}): Promise<EvalRunRead[]> =>
  api.get('/eval/runs', { params }).then(r => r.data)

export const createEvalRun = (data: EvalRunCreate): Promise<EvalRunRead> =>
  api.post('/eval/runs', data).then(r => r.data)

export const getEvalRun = (runId: number): Promise<EvalRunRead> =>
  api.get(`/eval/runs/${runId}`).then(r => r.data)

export const deleteEvalRun = (runId: number): Promise<void> =>
  api.delete(`/eval/runs/${runId}`)

export const listEvalRunItems = (
  runId: number,
  params: { page?: number; page_size?: number; category?: string; difficulty?: string } = {}
): Promise<EvalRunItemListResponse> =>
  api.get(`/eval/runs/${runId}/items`, { params }).then(r => r.data)

export interface EvalRunFilterOptions {
  categories: string[]
  difficulties: string[]
}

export const getEvalRunFilterOptions = (runId: number): Promise<EvalRunFilterOptions> =>
  api.get(`/eval/runs/${runId}/filter-options`).then(r => r.data)

export interface EvalRunBreakdownRow {
  group: string
  count: number
  avg_faithfulness: number | null
  avg_answer_relevancy: number | null
  avg_context_precision: number | null
  avg_context_recall: number | null
  avg_answer_correctness: number | null
}

export interface EvalRunBreakdown {
  by_category: EvalRunBreakdownRow[]
  by_difficulty: EvalRunBreakdownRow[]
}

export const getEvalRunBreakdown = (runId: number): Promise<EvalRunBreakdown> =>
  api.get(`/eval/runs/${runId}/breakdown`).then(r => r.data)
