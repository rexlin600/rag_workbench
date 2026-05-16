import api from './axios'

export interface EvalSetInfo {
  id: number
  name: string
  description?: string | null
  question_count: number
  deleted_flag: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface EvalSetListResponse {
  items: EvalSetInfo[]
  total: number
}

export interface EvalSetCreate {
  name: string
  description?: string | null
}

export interface EvalSetUpdate {
  name?: string | null
  description?: string | null
}

export interface EvalQuestionInfo {
  id: number
  eval_set_id: number
  category: string
  question: string
  expected_keywords: string
  reference_answer: string
  difficulty?: string | null
  source?: string | null
  notes?: string | null
  created_at?: string | null
}

export interface EvalQuestionListResponse {
  items: EvalQuestionInfo[]
  total: number
}

export interface EvalQuestionCreate {
  category?: string
  question: string
  expected_keywords?: string
  reference_answer?: string
  difficulty?: string | null
  source?: string | null
  notes?: string | null
}

export interface EvalQuestionUpdate {
  category?: string | null
  question?: string | null
  expected_keywords?: string | null
  reference_answer?: string | null
  difficulty?: string | null
  source?: string | null
  notes?: string | null
}

export interface ImportResult {
  imported: number
  errors: string[]
}

// ── EvalSet CRUD ──────────────────────────────────────────────────────────────

export async function listEvalSets(page = 1, pageSize = 50): Promise<EvalSetListResponse> {
  return api.get('/api/v1/eval-sets', { params: { page, page_size: pageSize } })
}

export async function createEvalSet(payload: EvalSetCreate): Promise<EvalSetInfo> {
  return api.post('/api/v1/eval-sets', payload)
}

export async function getEvalSet(id: number): Promise<EvalSetInfo> {
  return api.get(`/api/v1/eval-sets/${id}`)
}

export async function updateEvalSet(id: number, payload: EvalSetUpdate): Promise<EvalSetInfo> {
  return api.put(`/api/v1/eval-sets/${id}`, payload)
}

export async function deleteEvalSet(id: number): Promise<{ success: boolean }> {
  return api.delete(`/api/v1/eval-sets/${id}`)
}

// ── EvalQuestion CRUD ─────────────────────────────────────────────────────────

export async function listQuestions(
  evalSetId: number,
  page = 1,
  pageSize = 100,
  category?: string
): Promise<EvalQuestionListResponse> {
  return api.get(`/api/v1/eval-sets/${evalSetId}/questions`, {
    params: { page, page_size: pageSize, category }
  })
}

export async function createQuestion(
  evalSetId: number,
  payload: EvalQuestionCreate
): Promise<EvalQuestionInfo> {
  return api.post(`/api/v1/eval-sets/${evalSetId}/questions`, payload)
}

export async function updateQuestion(
  evalSetId: number,
  questionId: number,
  payload: EvalQuestionUpdate
): Promise<EvalQuestionInfo> {
  return api.put(`/api/v1/eval-sets/${evalSetId}/questions/${questionId}`, payload)
}

export async function deleteQuestion(
  evalSetId: number,
  questionId: number
): Promise<{ success: boolean }> {
  return api.delete(`/api/v1/eval-sets/${evalSetId}/questions/${questionId}`)
}

// ── 导入导出 ──────────────────────────────────────────────────────────────────

export async function importCsv(evalSetId: number, file: File): Promise<ImportResult> {
  const form = new FormData()
  form.append('file', file)
  return api.post(`/api/v1/eval-sets/${evalSetId}/import/csv`, form, {
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export async function importExcel(evalSetId: number, file: File): Promise<ImportResult> {
  const form = new FormData()
  form.append('file', file)
  return api.post(`/api/v1/eval-sets/${evalSetId}/import/excel`, form, {
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export function exportCsvUrl(evalSetId: number): string {
  return `/api/v1/eval-sets/${evalSetId}/export/csv`
}
