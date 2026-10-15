/** 知识加工域常量与纯函数（R5 文档状态机 + 六阶段链路 + 原型文案）。
 * 契约来源：src/api/generated/model（DocumentStatus / PipelineJobView / PipelineRecord…）。 */
import type {
  DocumentStatus,
  DocumentStatusStatus,
  PipelineJobView,
} from '@/api/generated/model'

/* ------------------------------------------------------------------ *
 * R5 文档状态机：status ∈ parsed/chunked/embedded/indexed/graphed/failed
 * 完成 = indexed ∪ graphed；failed 附 fail_stage + fail_reason
 * ------------------------------------------------------------------ */
/** 契约未就绪时 provider/db 的兜底值（vector/stores 列表解析失败时使用）。
 * 对齐种子默认实例 ai_vector_databases（provider=milvus / vector_db_name=Milvus）：
 * 集合路径的 db 参数是实例名，不是 Milvus 内部 database 名（milvus/default 422）。 */
export const PIPELINE_PROVIDER_FALLBACK = 'milvus'
export const PIPELINE_DB_FALLBACK = 'Milvus'

export type DocStatus = DocumentStatusStatus

export const DOC_STATUS_LABEL: Record<DocStatus, string> = {
  parsed: '已解析',
  chunked: '已切块',
  embedded: '已嵌入',
  indexed: '已索引',
  graphed: '已构建图谱',
  failed: '失败',
}

/** 到达阶数（failed 不参与，单独判断）。 */
export const DOC_STATUS_ORDER: Record<Exclude<DocStatus, 'failed'>, number> = {
  parsed: 1,
  chunked: 2,
  embedded: 3,
  indexed: 4,
  graphed: 5,
}

export function isDoneStatus(status: DocStatus): boolean {
  return status === 'indexed' || status === 'graphed'
}

/** 到达态次行说明（knowledge-base 态 2 状态列）。 */
export function statusSubline(doc: DocumentStatus): string {
  switch (doc.status) {
    case 'graphed':
      return '全阶段完成 · 可被问答引用'
    case 'indexed':
      return '落库即完成 · 可被问答引用'
    case 'embedded':
      return '嵌入完成 · 等待索引写入'
    case 'chunked':
      return '切块完成 · 等待嵌入调度'
    case 'parsed':
      return '解析完成 · 等待切块调度'
    case 'failed':
      return `${failStageLabel(doc)} · ${doc.fail_reason ?? '未知原因'}`
  }
}

/** 失败阶段显示（fail_stage ∈ load/chunk/embed/store/graph_extract/graph_index）。 */
export function failStageLabel(doc: DocumentStatus): string {
  const stage = doc.fail_stage ?? 'load'
  return `${FAIL_STAGE_LABEL[stage] ?? stage}阶段`
}

/* ------------------------------------------------------------------ *
 * 六阶段链路（job_type / active_stage 同枚举）：
 * load → chunk → embed → store → graph_extract → graph_index
 * ------------------------------------------------------------------ */
export const STAGE_ORDER = [
  'load',
  'chunk',
  'embed',
  'store',
  'graph_extract',
  'graph_index',
] as const

export type PipelineStage = (typeof STAGE_ORDER)[number]

/** 阶段显示名（RunsPage 阶段胶囊 / JobTable 类型列）。 */
export const STAGE_LABEL: Record<PipelineStage, string> = {
  load: '解析加载',
  chunk: '切块',
  embed: '嵌入',
  store: '向量索引',
  graph_extract: '图谱抽取',
  graph_index: '图谱入库',
}

/** 阶段短名（执行中进度覆盖态「执行中 · 嵌入 41%」用）。 */
export const STAGE_SHORT: Record<PipelineStage, string> = {
  load: '解析',
  chunk: '切块',
  embed: '嵌入',
  store: '索引',
  graph_extract: '图谱',
  graph_index: '图谱',
}

/** 失败阶段 → 中文（failStageLabel 用）。 */
export const FAIL_STAGE_LABEL: Record<PipelineStage, string> = {
  load: '解析',
  chunk: '切块',
  embed: '嵌入',
  store: '索引',
  graph_extract: '图谱抽取',
  graph_index: '图谱入库',
}

/** 到达态 → 已完成的阶段集合（document-detail 时间线 / 重跑锁定依据）。 */
const DONE_STAGES: Record<Exclude<DocStatus, 'failed'>, PipelineStage[]> = {
  parsed: ['load'],
  chunked: ['load', 'chunk'],
  embedded: ['load', 'chunk', 'embed'],
  indexed: ['load', 'chunk', 'embed', 'store'],
  graphed: ['load', 'chunk', 'embed', 'store', 'graph_extract', 'graph_index'],
}

export function doneStagesOf(doc: DocumentStatus): Set<PipelineStage> {
  if (doc.status === 'failed') return new Set()
  return new Set(DONE_STAGES[doc.status])
}

/** 重跑起始 job_type：到达态对应阶段；failed 自失败阶段起重跑。 */
export function rerunJobType(doc: DocumentStatus): PipelineStage {
  if (doc.status === 'failed') {
    const stage = doc.fail_stage ?? 'load'
    return (STAGE_ORDER as readonly string[]).includes(stage) ? (stage as PipelineStage) : 'load'
  }
  const map: Record<Exclude<DocStatus, 'failed'>, PipelineStage> = {
    parsed: 'load',
    chunked: 'chunk',
    embedded: 'embed',
    indexed: 'store',
    graphed: 'graph_extract',
  }
  return map[doc.status]
}

/** 重跑抽屉当前步骤（1 文件 / 2 解析 / 3 切块 / 4 嵌入与索引 / 5 图谱构建）。 */
export function rerunStep(doc: DocumentStatus): number {
  if (doc.status === 'failed') {
    const stage = rerunJobType(doc)
    return { load: 2, chunk: 3, embed: 4, store: 4, graph_extract: 5, graph_index: 5 }[stage]
  }
  return { parsed: 2, chunked: 3, embedded: 4, indexed: 4, graphed: 5 }[doc.status]
}

/** 重跑起点中文名（按钮「重跑 · 自X起」）。 */
export function rerunStageName(doc: DocumentStatus): string {
  return FAIL_STAGE_LABEL[rerunJobType(doc)]
}

/* ------------------------------------------------------------------ *
 * 概览 · 六步骤到达时间线（document-detail STEP_META 直译；
 * load 覆盖前两步「解析清洗 + 加载入库」，图谱两阶段合并为「构建图谱」）
 * ------------------------------------------------------------------ */
export interface TimelineStep {
  nm: string
  /** 依赖的阶段（判定 done/err）。 */
  stage: PipelineStage
  /** 阶段内的分步序（load 有 1/2 两步）。 */
  part?: number
}

export const TIMELINE_STEPS: TimelineStep[] = [
  { nm: '解析清洗', stage: 'load', part: 1 },
  { nm: '加载入库', stage: 'load', part: 2 },
  { nm: '切块', stage: 'chunk' },
  { nm: '嵌入', stage: 'embed' },
  { nm: '向量索引', stage: 'store' },
  { nm: '构建图谱', stage: 'graph_extract' },
]

/** 时间线步骤状态：done 已到达 / err 失败（fail_stage 命中）/ wait 未执行。 */
export function timelineStepState(
  step: TimelineStep,
  doc: DocumentStatus,
): 'done' | 'err' | 'wait' {
  if (doc.status === 'failed') {
    const failIdx = TIMELINE_STEPS.findIndex(
      (s) => s.stage === (doc.fail_stage ?? 'load'),
    )
    const idx = TIMELINE_STEPS.indexOf(step)
    // 失败阶段的第一分步标 err，其余 wait
    return failIdx >= 0 && idx === failIdx ? 'err' : 'wait'
  }
  return doneStagesOf(doc).has(step.stage) ? 'done' : 'wait'
}

/** G3 聚合列表 items 为 unknown[]（PaginatedResponse 泛型丢失）→ 域内统一断言。 */
export function asDocuments(items: unknown[] | undefined): DocumentStatus[] {
  return (items ?? []) as DocumentStatus[]
}

/** 时间线步骤结果行（done 显示产出统计，err 显示失败原因）。 */
export function timelineStepResult(step: TimelineStep, doc: DocumentStatus): string {
  if (doc.status === 'failed' && timelineStepState(step, doc) === 'err') {
    return doc.fail_reason ?? '未知原因'
  }
  switch (step.stage) {
    case 'load':
      return step.part === 1
        ? `${doc.page_count ?? '—'} 页 · 解析完成`
        : `源文件 ${formatSizeText(doc.size_bytes)} 已加载`
    case 'chunk':
      return `${doc.chunk_count} 块`
    case 'embed':
      return `${doc.vector_count} 向量`
    case 'store':
      return doc.collection ? `collection ${doc.collection}` : '未落库'
    case 'graph_extract':
    case 'graph_index':
      return `${doc.entity_count} 实体`
  }
}

/* ------------------------------------------------------------------ *
 * document-detail 内容 Tabs（阶段化可用性）
 * ------------------------------------------------------------------ */
export type DocTabKey =
  | 'overview'
  | 'raw'
  | 'chunks'
  | 'vectors'
  | 'collection'
  | 'graph'
  | 'failed'

export const DOC_TABS: { key: DocTabKey; label: string }[] = [
  { key: 'overview', label: '概览' },
  { key: 'raw', label: '原文' },
  { key: 'chunks', label: '分块列表' },
  { key: 'vectors', label: '向量信息' },
  { key: 'collection', label: '向量集合' },
  { key: 'graph', label: '图谱' },
  { key: 'failed', label: '失败信息' },
]

/** tab 可用所需到达阶数（ORDER）。 */
const TAB_MIN_ORDER: Record<Exclude<DocTabKey, 'failed'>, number> = {
  overview: 0,
  raw: 0,
  chunks: 2,
  vectors: 3,
  collection: 4,
  graph: 5,
}

/** 各到达态默认 tab。 */
export const DEFAULT_TAB: Record<DocStatus, DocTabKey> = {
  parsed: 'raw',
  chunked: 'chunks',
  embedded: 'vectors',
  indexed: 'collection',
  graphed: 'graph',
  failed: 'failed',
}

export function tabEnabled(key: DocTabKey, status: DocStatus): boolean {
  if (key === 'failed') return status === 'failed'
  if (status === 'failed') return key === 'overview' || key === 'raw'
  return DOC_STATUS_ORDER[status] >= TAB_MIN_ORDER[key]
}

/** knowledge-base 行「详情」深链 #tab=（按行到达态映射）。 */
export function detailTabOf(doc: DocumentStatus): DocTabKey {
  if (doc.status === 'failed') return 'failed'
  if (doc.status === 'parsed') return 'raw'
  if (doc.status === 'chunked') return 'chunks'
  if (doc.status === 'embedded') return 'vectors'
  if (doc.status === 'indexed') return 'collection'
  return 'overview' // graphed → 概览（原型 done 行 #tab=overview）
}

/* ------------------------------------------------------------------ *
 * knowledge-base 态 2 生命周期 tab（全部/已解析/…/失败/已完成）
 * ------------------------------------------------------------------ */
export type LifecycleFilter = DocStatus | 'all' | 'done'

export const LIFECYCLE_TABS: { key: LifecycleFilter; label: string }[] = [
  { key: 'all', label: '全部' },
  { key: 'parsed', label: '已解析' },
  { key: 'chunked', label: '已切块' },
  { key: 'embedded', label: '已嵌入' },
  { key: 'indexed', label: '已索引' },
  { key: 'graphed', label: '已构建图谱' },
  { key: 'failed', label: '失败' },
  { key: 'done', label: '已完成' },
]

export function lifecycleMatch(doc: DocumentStatus, filter: LifecycleFilter): boolean {
  if (filter === 'all') return true
  if (filter === 'done') return isDoneStatus(doc.status)
  return doc.status === filter
}

/* ------------------------------------------------------------------ *
 * 加工任务（PipelineJobView）
 * ------------------------------------------------------------------ */
export type JobStatus = PipelineJobView['status']

export const JOB_STATUS_META: Record<JobStatus, { label: string; badge: string }> = {
  queued: { label: '排队中', badge: 'neutral' },
  running: { label: '运行中', badge: 'warn' },
  done: { label: '已完成', badge: 'ok' },
  error: { label: '失败', badge: 'err' },
  canceled: { label: '已取消', badge: 'neutral' },
}

export function isJobActive(job: PipelineJobView): boolean {
  return job.status === 'queued' || job.status === 'running'
}

/** job.progress 是自由字典（契约未定 schema），尽力读取 value/percent。 */
export function jobProgressValue(job: PipelineJobView): number | null {
  const p = job.progress as { value?: number; percent?: number } | null
  if (!p || typeof p !== 'object') return null
  for (const key of ['value', 'percent', 'progress']) {
    const v = (p as Record<string, unknown>)[key]
    if (typeof v === 'number') return Math.max(0, Math.min(100, Math.round(v)))
  }
  return null
}

/** job_type 字符串 → PipelineStage（容错）。 */
export function asStage(value: string | null | undefined): PipelineStage | null {
  return value && (STAGE_ORDER as readonly string[]).includes(value)
    ? (value as PipelineStage)
    : null
}

/* ------------------------------------------------------------------ *
 * 文件类型 / 展示工具
 * ------------------------------------------------------------------ */
export function extOf(name: string): string {
  const m = /\.([a-z0-9]+)$/i.exec(name || '')
  const ext = m ? m[1].toLowerCase() : 'txt'
  return ext.length > 4 ? ext.slice(0, 4) : ext
}

/** 原型 ext 色类（未命中的类型走 tokens 的 .ext-chip 底色，见 pipeline.css）。 */
export function extClass(ext: string): string {
  return ['pdf', 'docx', 'xlsx', 'pptx', 'md'].includes(ext) ? `ext-${ext}` : ''
}

export function formatSizeText(bytes: number): string {
  const units = ['B', 'KB', 'MB', 'GB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toFixed(value >= 100 || unit === 0 ? 0 : 1)} ${units[unit]}`
}

/** 文档行副行：「24.6 MB · 86 页」。 */
export function docSizeSubline(doc: DocumentStatus): string {
  const pages = doc.page_count != null ? ` · ${doc.page_count} 页` : ''
  return `${formatSizeText(doc.size_bytes)}${pages}`
}

/* ------------------------------------------------------------------ *
 * 加工记录内容解析（GetPipelineRecordContent200One.items 为自由字典）
 * ------------------------------------------------------------------ */
export interface LogLine {
  ts: string
  tag: string
  level: 'info' | 'warn' | 'err'
  msg: string
}

function pickString(item: Record<string, unknown>, keys: string[]): string | undefined {
  for (const key of keys) {
    const v = item[key]
    if (typeof v === 'string' && v) return v
    if (typeof v === 'number') return String(v)
  }
  return undefined
}

/** 单条内容项 → 展示文本（兼容 text/content/message/markdown/page_content 字段）。 */
export function recordItemText(item: unknown): string {
  if (typeof item === 'string') return item
  if (item && typeof item === 'object') {
    const rec = item as Record<string, unknown>
    return (
      pickString(rec, ['text', 'content', 'message', 'markdown', 'page_content', 'body']) ??
      JSON.stringify(item)
    )
  }
  return String(item ?? '')
}

/** 内容项 → 日志行（ts/level/tag/msg 尽力提取；按文本中 WARN/ERROR 关键字着色）。 */
export function recordItemToLogLine(item: unknown, fallbackTag: string): LogLine {
  if (item && typeof item === 'object' && !Array.isArray(item)) {
    const rec = item as Record<string, unknown>
    const rawLevel = pickString(rec, ['level', 'severity', 'lv'])
    const msg = pickString(rec, ['message', 'msg', 'text', 'content'])
    if (msg || rawLevel) {
      const text = msg ?? ''
      const lvl = (rawLevel ?? '').toLowerCase()
      const level: LogLine['level'] =
        lvl === 'warn' || lvl === 'warning' || /\bWARN\b/.test(text)
          ? 'warn'
          : lvl === 'error' || /\bERROR\b/.test(text)
            ? 'err'
            : 'info'
      return {
        ts: pickString(rec, ['ts', 'time', 'timestamp', 'created_at']) ?? '—',
        tag: pickString(rec, ['tag', 'stage', 'logger']) ?? fallbackTag,
        level,
        msg: text,
      }
    }
  }
  const text = recordItemText(item)
  const level: LogLine['level'] = /\bWARN\b/.test(text) ? 'warn' : /\bERROR\b/.test(text) ? 'err' : 'info'
  return { ts: '—', tag: fallbackTag, level, msg: text }
}

export function contentToLogLines(
  content: { items?: unknown[] } | string | null | undefined,
  fallbackTag: string,
): LogLine[] {
  if (!content) return []
  if (typeof content === 'string') {
    return content
      .split(/\r?\n/)
      .filter((line) => line.trim())
      .map((line) => recordItemToLogLine(line, fallbackTag))
  }
  return (content.items ?? []).map((item) => recordItemToLogLine(item, fallbackTag))
}

/** 边界判断（ChunkPreviewDiff）：块末是否对齐句末（。．.！!？?…）。 */
export function chunkBoundaryOk(text: string): boolean {
  const trimmed = text.trimEnd()
  if (!trimmed) return false
  return /[。．.！!？?…”』】)）]$/.test(trimmed)
}
