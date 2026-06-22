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
  api.get('/api/v1/eval/config')

export const upsertEvalConfig = (data: EvalConfigUpdate): Promise<EvalConfigRead> =>
  api.put('/api/v1/eval/config', data)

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
  document_ids: string | null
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
  document_ids?: string | null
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
  api.get('/api/v1/eval/sets')

export const createEvalSet = (data: EvalSetCreate): Promise<EvalSetRead> =>
  api.post('/api/v1/eval/sets', data)

export const deleteEvalSet = (setId: number): Promise<void> =>
  api.delete(`/api/v1/eval/sets/${setId}`)

export const downloadEvalSetTemplate = async (): Promise<void> => {
  const res = await api.get('/api/v1/eval/sets/template', { responseType: 'blob' })
  const url = URL.createObjectURL(res as unknown as Blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'eval_set_template.xlsx'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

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
  return api.post('/api/v1/eval/sets/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } })
}

export const listEvalSetItems = (
  setId: number,
  params: { page?: number; page_size?: number; category?: string; difficulty?: string } = {}
): Promise<EvalSetItemListResponse> =>
  api.get(`/api/v1/eval/sets/${setId}/items`, { params })

export const bulkAddEvalSetItems = (
  setId: number,
  data: EvalSetItemBulkCreate
): Promise<{ added: number }> =>
  api.post(`/api/v1/eval/sets/${setId}/items/bulk`, data)

export const deleteEvalSetItem = (setId: number, itemId: number): Promise<void> =>
  api.delete(`/api/v1/eval/sets/${setId}/items/${itemId}`)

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
  api.get('/api/v1/eval/runs', { params })

export const createEvalRun = (data: EvalRunCreate): Promise<EvalRunRead> =>
  api.post('/api/v1/eval/runs', data)

export const getEvalRun = (runId: number): Promise<EvalRunRead> =>
  api.get(`/api/v1/eval/runs/${runId}`)

export const deleteEvalRun = (runId: number): Promise<void> =>
  api.delete(`/api/v1/eval/runs/${runId}`)

export const listEvalRunItems = (
  runId: number,
  params: { page?: number; page_size?: number; category?: string; difficulty?: string } = {}
): Promise<EvalRunItemListResponse> =>
  api.get(`/api/v1/eval/runs/${runId}/items`, { params })

export interface EvalRunFilterOptions {
  categories: string[]
  difficulties: string[]
}

export const getEvalRunFilterOptions = (runId: number): Promise<EvalRunFilterOptions> =>
  api.get(`/api/v1/eval/runs/${runId}/filter-options`)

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
  api.get(`/api/v1/eval/runs/${runId}/breakdown`)

// ─── AI 生成 ────────────────────────────────────────────────────────────────

export interface GenerateItemsReq {
  llm_config_id: number
  categories: string[]
  count_per_category?: number
  topic?: string
}

export interface GenerateItemsResult {
  success: boolean
  added: number
  skipped: number
}

export const generateEvalSetItems = (
  setId: number,
  data: GenerateItemsReq,
): Promise<GenerateItemsResult> =>
  api.post(`/api/v1/eval/sets/${setId}/generate`, data)
