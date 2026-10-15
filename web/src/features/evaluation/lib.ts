/** evaluation 域共享工具：模式/状态口径、数字格式化、导入解析、指标自算（P1-15）。 */
import type { AxiosResponse } from 'axios'
import {
  EvalRunCreateReqRetrievalMode,
  type EvalRunItemResp,
  type ListEvalRunsParams,
} from '@/api/generated/model'

/** generated hooks 返回 AxiosResponse；统一解包。 */
export function unwrap<T>(resp: AxiosResponse<T> | null | undefined): T | undefined {
  return resp?.data
}

/* ------------------------------------------------------------------ *
 * 检索模式（对齐后端 RetrievalMode 枚举：vector/hybrid/local/global/graph/mix）
 * ------------------------------------------------------------------ */
export type EvalMode = (typeof EvalRunCreateReqRetrievalMode)[keyof typeof EvalRunCreateReqRetrievalMode]

/** 六模式中文标签：同步自后端单一定义源
 *  backend/foundation/domains/qa/schemas/retrieval_mode.py RETRIEVAL_MODE_LABELS；
 *  运行时优先以 GET /qa/retrieval-modes 下发为准，此静态表仅作离线/降级回退。 */
export const EVAL_MODES: { value: EvalMode; label: string }[] = [
  { value: 'vector', label: '向量检索' },
  { value: 'hybrid', label: '混合检索' },
  { value: 'local', label: '图局部检索' },
  { value: 'global', label: '图全局检索' },
  { value: 'graph', label: '图谱检索' },
  { value: 'mix', label: '综合检索' },
]

/** 评测任务 Tab：全部 + 六模式（对齐旧版 rag_workbench 全称口径）。 */
export const EVAL_MODE_TABS: { value: string; label: string }[] = [
  { value: 'all', label: '全部' },
  ...EVAL_MODES,
]

export function modeLabel(mode: string | null | undefined): string {
  return EVAL_MODES.find((m) => m.value === mode)?.label ?? (mode ?? '—')
}

/* ------------------------------------------------------------------ *
 * 运行状态口径（色 + 图标/文字，不只靠色）
 * ------------------------------------------------------------------ */
export interface EvalRunStatusMeta {
  label: string
  tone: 'ok' | 'warn' | 'err' | 'neutral'
  /** 运行中/排队中：详情行需要轮询刷新。 */
  active: boolean
  spinning?: boolean
}

const STATUS_MAP: Record<string, EvalRunStatusMeta> = {
  pending: { label: '排队中', tone: 'warn', active: true },
  queued: { label: '排队中', tone: 'warn', active: true },
  running: { label: '运行中', tone: 'warn', active: true, spinning: true },
  completed: { label: '完成', tone: 'ok', active: false },
  done: { label: '完成', tone: 'ok', active: false },
  succeeded: { label: '完成', tone: 'ok', active: false },
  failed: { label: '失败', tone: 'err', active: false },
  error: { label: '失败', tone: 'err', active: false },
  cancelled: { label: '已终止', tone: 'neutral', active: false },
  canceled: { label: '已终止', tone: 'neutral', active: false },
}

export function statusMeta(status: string | null | undefined): EvalRunStatusMeta {
  const key = (status ?? '').toLowerCase()
  return STATUS_MAP[key] ?? { label: status ?? '—', tone: 'neutral', active: false }
}

/* ------------------------------------------------------------------ *
 * 数字格式化（Token 用量 / 异常率 / 日期）
 * ------------------------------------------------------------------ */
/** Token 用量：3.2M / 870K / 980（null → —）。 */
export function formatTokens(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`
  return String(value)
}

/** QA 异常率（0-1 小数 → 百分比；null → —）。 */
export function formatErrorRate(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${(value * 100).toFixed(1)}%`
}

/** UTC ISO → 本地 YYYY-MM-DD（列表日期列）。 */
export function formatDay(input: string | null | undefined): string {
  if (!input) return '—'
  const d = new Date(input)
  if (Number.isNaN(d.getTime())) return '—'
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/* ------------------------------------------------------------------ *
 * 题集导入解析（.jsonl 每行一题 / CSV · 竖线行按列拆分；失败行计数并记录行号）
 * ------------------------------------------------------------------ */
export interface ParsedItemRow {
  question: string
  ground_truth: string
  external_id?: string
  reference?: string
}

export interface ImportParseResult {
  rows: ParsedItemRow[]
  okCount: number
  failCount: number
  /** 解析失败 / 缺问题的原始行号（1 起，含表头行位置） */
  errorLines: number[]
  totalLines: number
}

export function parseEvalItemsText(text: string): ImportParseResult {
  const lines = String(text)
    .split(/\r?\n/)
    .map((l) => l.trim())
  const res: ImportParseResult = { rows: [], okCount: 0, failCount: 0, errorLines: [], totalLines: 0 }
  lines.forEach((line, idx) => {
    if (!line) return
    res.totalLines += 1
    let row: ParsedItemRow | null = null
    if (line.startsWith('{')) {
      try {
        const o = JSON.parse(line) as Record<string, unknown>
        row = {
          question: String(o.question ?? o.q ?? ''),
          ground_truth: String(o.answer ?? o.a ?? o.ground_truth ?? ''),
          external_id: o.external_id != null ? String(o.external_id) : undefined,
          reference: o.reference != null ? String(o.reference) : (o.chunk != null ? String(o.chunk) : undefined),
        }
      } catch {
        row = null
      }
    } else {
      const parts = line.split(/[,|]/).map((s) => s.trim().replace(/^"|"$/g, ''))
      if (idx === 0 && /^(question|"question"|问题)$/.test(parts[0] ?? '')) return // 表头不计成功也不计失败
      row = { question: parts[0] ?? '', ground_truth: parts[1] ?? '' }
    }
    if (!row || !row.question) {
      res.failCount += 1
      res.errorLines.push(idx + 1)
      return
    }
    res.okCount += 1
    res.rows.push(row)
  })
  return res
}

/* ------------------------------------------------------------------ *
 * 指标自算（P1-15：RunCompareTable 拉逐题 items 前端拼装指标矩阵）
 * ------------------------------------------------------------------ */
export interface ItemMetrics {
  faithfulness: number | null
  answer_relevancy: number | null
  context_precision: number | null
  context_recall: number | null
  ragas_score: number | null
  citationCoverage: number | null
  sampleCount: number
}

function avg(nums: number[]): number | null {
  if (!nums.length) return null
  return nums.reduce((a, b) => a + b, 0) / nums.length
}

export function computeItemMetrics(items: EvalRunItemResp[]): ItemMetrics {
  return {
    faithfulness: avg(items.map((i) => i.faithfulness).filter((v): v is number => v != null)),
    answer_relevancy: avg(items.map((i) => i.answer_relevancy).filter((v): v is number => v != null)),
    context_precision: avg(items.map((i) => i.context_precision).filter((v): v is number => v != null)),
    context_recall: avg(items.map((i) => i.context_recall).filter((v): v is number => v != null)),
    ragas_score: avg(items.map((i) => i.ragas_score).filter((v): v is number => v != null)),
    citationCoverage: avg(
      items
        .map((i): number | null => (i.citation_valid == null ? null : i.citation_valid ? 1 : 0))
        .filter((v): v is number => v != null),
    ),
    sampleCount: items.length,
  }
}

/** 四指标均值（缺项跳过）：RunCompareTable 的 Δ最优 口径。 */
export function meanScore(m: ItemMetrics): number | null {
  const vals = [m.faithfulness, m.answer_relevancy, m.context_precision, m.context_recall].filter(
    (v): v is number => v != null,
  )
  return avg(vals)
}

/** 列表/详情共用的运行查询参数构造。 */
export function runsParams(p: {
  page?: number
  size?: number
  mode?: string
  evalSetId?: number
}): ListEvalRunsParams {
  const params: ListEvalRunsParams = { page: p.page ?? 1, size: p.size ?? 20 }
  if (p.mode && p.mode !== 'all') params.retrieval_mode = p.mode as ListEvalRunsParams['retrieval_mode']
  if (p.evalSetId) params.eval_set_id = p.evalSetId
  return params
}
