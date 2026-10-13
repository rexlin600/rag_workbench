import api from '../axios'
import type { RetrievalMode } from '../qa-config/chatConfigApi'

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
  external_id: string | null
  raw_extra: Record<string, unknown> | null
  created_at: string
}

export interface EvalSetItemInput {
  question: string
  ground_truth: string
  external_id?: string | null
  raw_extra?: Record<string, unknown> | null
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
  params: { page?: number; page_size?: number } = {}
): Promise<EvalSetItemListResponse> =>
  api.get(`/api/v1/eval/sets/${setId}/items`, { params })

export const bulkAddEvalSetItems = (
  setId: number,
  data: EvalSetItemBulkCreate
): Promise<{ added: number }> =>
  api.post(`/api/v1/eval/sets/${setId}/items/bulk`, data)

export const uploadEvalSetItems = (setId: number, file: File): Promise<{ added: number }> => {
  const form = new FormData()
  form.append('file', file)
  return api.post(`/api/v1/eval/sets/${setId}/items/upload`, form, { headers: { 'Content-Type': 'multipart/form-data' } })
}

export const deleteEvalSetItem = (setId: number, itemId: number): Promise<void> =>
  api.delete(`/api/v1/eval/sets/${setId}/items/${itemId}`)

// ─── Eval Runs ─────────────────────────────────────────────────────────────

export interface EvalRunRead {
  id: number
  eval_set_id: number
  name: string | null
  llm_config_id: number | null
  judge_prompt_template_id?: number | null
  /** 创建时快照的 Judge LLM 参数覆盖（如 temperature） */
  judge_llm_parameters?: Record<string, unknown> | null
  collection_config: EvalRunCollectionConfig | null
  sample_config?: EvalRunSampleConfig | null
  /** 创建时冻结的检索编排快照；null = 旧 run 跟随实时编排 */
  retrieval_snapshot?: Record<string, unknown> | null
  status: 'pending' | 'running' | 'done' | 'failed'
  /** 队列优先级（数值越大越先领取） */
  priority: number
  total_items: number
  scored_items: number
  avg_faithfulness: number | null
  avg_answer_relevancy: number | null
  avg_context_precision: number | null
  avg_context_recall: number | null
  avg_ragas_score: number | null
  /** 单题 QA 耗时 P95（毫秒）；基线门槛 ≤ 6000 */
  p95_latency_ms: number | null
  /** 引用覆盖率：有有效 [doc:N] 引用的答案占比；基线门槛 ≥ 0.80 */
  citation_coverage: number | null
  /** QA 失败或超时题数占比；超过服务端门槛时任务直接失败 */
  qa_error_rate: number | null
  eval_tokens_used: number
  error_message: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface EvalRunSampleConfig {
  method: 'random' | string
  size: number
}

export interface EvalRunCollectionConfig {
  provider: string
  vector_db_name: string
  collection_name: string
  embedding_provider: string
  embedding_model: string
  dimension: number
  /** 检索模式（H10 归档；早期旧 run 为空 = 未标注，实际口径为编排默认 hybrid） */
  retrieval_mode?: string | null
}

export interface EvalRunCreate {
  eval_set_id: number
  name?: string | null
  priority?: number
  /** 已废弃：Judge LLM 由问答编排「评测 LLM」决定，后端忽略此字段 */
  llm_config_id?: number
  collection_config: EvalRunCollectionConfig
  sample_method?: 'random'
  sample_size?: number
  /** 检索模式覆盖（路径预设）；缺省跟随当前问答编排，归档进 run 的 collection_config */
  retrieval_mode?: RetrievalMode
  /**
   * 检索编排参数快照（字段同问答编排 RetrievalConfig；发起页预填编排值可按 run 调整）。
   * 归档进 run，执行期整体覆盖实时编排，实现评测与问答编排解耦；缺省 = 跟随实时编排
   */
  retrieval_snapshot?: Record<string, unknown>
}

export interface EvalRunItemRead {
  id: number
  eval_run_id: number
  eval_set_item_id: number
  question: string
  ground_truth: string
  /** pending_answer / pending_score / scored / error / timeout */
  status: 'pending_answer' | 'pending_score' | 'scored' | 'error' | 'timeout'
  generated_answer: string | null
  retrieved_contexts: string[] | null
  faithfulness: number | null
  answer_relevancy: number | null
  context_precision: number | null
  context_recall: number | null
  ragas_score: number | null
  item_tokens_used: number
  /** 单题 QA 耗时（毫秒） */
  qa_latency_ms: number | null
  /** 答案中 [doc:N] 标记总数 */
  citation_markers: number | null
  /** 是否存在映射到入模上下文的有效引用 */
  citation_valid: boolean | null
  error_message: string | null
  created_at: string
}

export interface EvalRunItemListResponse {
  items: EvalRunItemRead[]
  total: number
  page: number
  page_size: number
}

export interface PagedEvalRuns {
  items: EvalRunRead[]
  total: number
  page: number
  page_size: number
  mode_counts: Record<string, number>
}

export const listEvalRunsPaged = (params: {
  page?: number
  page_size?: number
  retrieval_mode?: string
  eval_set_id?: number
} = {}): Promise<PagedEvalRuns> =>
  api.get('/api/v1/eval/runs/paged', { params }).then((res) => res.data)

export const listEvalRuns = (params: { eval_set_id?: number } = {}): Promise<EvalRunRead[]> =>
  api.get('/api/v1/eval/runs', { params })

export const createEvalRun = (data: EvalRunCreate): Promise<EvalRunRead> =>
  api.post('/api/v1/eval/runs', data)

export const getEvalRun = (runId: number): Promise<EvalRunRead> =>
  api.get(`/api/v1/eval/runs/${runId}`)

export const deleteEvalRun = (runId: number): Promise<void> =>
  api.delete(`/api/v1/eval/runs/${runId}`)

export const retryEvalRun = (runId: number): Promise<EvalRunRead> =>
  api.post(`/api/v1/eval/runs/${runId}/retry`)

export const listEvalRunItems = (
  runId: number,
  params: { page?: number; page_size?: number } = {}
): Promise<EvalRunItemListResponse> =>
  api.get(`/api/v1/eval/runs/${runId}/items`, { params })
