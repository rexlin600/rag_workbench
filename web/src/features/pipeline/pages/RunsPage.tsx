import { Link, useParams } from 'react-router'
import { toast } from 'sonner'
import {
  ChevronLeft,
  ExternalLink,
  Moon,
  RefreshCw,
  Sun,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import type { DocumentStatus, PipelineJobView } from '@/api/generated/model'
import {
  useCreatePipelineJob,
  useGetPipelineRecordContent,
  useListPipelineDocuments,
  useListPipelineJobs,
  useListPipelineRecords,
} from '@/api/generated/pipeline/pipeline'
import { useTheme } from '@/app/layout/ThemeProvider'
import { formatRelativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { PipelineLogStream, logLinesToText } from '@/features/pipeline/components/PipelineLogStream'
import { PipelineStageFlow, type StageFlowItem } from '@/features/pipeline/components/PipelineStageFlow'
import { PipelineTraceTimeline } from '@/features/pipeline/components/PipelineTraceTimeline'
import { useJobPolling } from '@/features/pipeline/hooks/useJobPolling'
import {
  STAGE_LABEL,
  STAGE_ORDER,
  asDocuments,
  contentToLogLines,
  type LogLine,
  type PipelineStage,
} from '@/features/pipeline/constants'
import '@/features/pipeline/pipeline.css'

/** 文档链路详情（原型 pipeline-runs.html）：
 * 文档条卡（上下文 + 运行选择）→ StageFlow 六阶段链路 → LogStream 阶段日志流
 * → TraceTimeline 运行汇总。
 *
 * 契约口径（contract-first，迭代 3 联调校准）：
 * - run = 单阶段 job（POST /pipeline/jobs 返回 PipelineJobView）；契约暂无
 *   「一次加工 = 六阶段运行」的聚合端点，也无 listPipelineJobs 的 doc 过滤参数
 *   —— 链路以选中 job 为锚，按 job_type 聚合最近 50 条任务还原六阶段形态。
 * - 日志：pipeline 生成客户端无日志 SSE 端点（src/api/sse.ts 的 useSSE 是问答
 *   POST 流专用），故按「自动刷新开关（10s）+ useJobPolling」轮询
 *   useGetPipelineRecordContent（G5：加工记录内容，load/chunk/embed 三阶段）。
 *   store / graph_* 两阶段无记录产物，日志行由该阶段最近 job 状态合成。 */
export function Component() {
  const { id } = useParams()
  const { theme, toggle } = useTheme()
  const docId = id ? Number(id) : NaN

  const [activeFlag, setActiveFlag] = useState(false)
  const poll = useJobPolling(activeFlag)

  const docsQuery = useListPipelineDocuments({ page: 1, size: 100 }, { query: { refetchInterval: poll } })
  const doc =
    asDocuments(docsQuery.data?.data?.items as unknown[] | undefined).find((d) => d.id === docId) ??
    null

  /* 运行选择器：契约 listPipelineJobs 暂无 doc 过滤参数，取最近 50 条供选择 */
  const jobsQuery = useListPipelineJobs({ page: 1, size: 50 }, { query: { refetchInterval: poll } })
  const jobs = useMemo(() => jobsQuery.data?.data?.items ?? [], [jobsQuery.data])

  useEffect(() => {
    setActiveFlag(jobs.some((j) => j.status === 'running' || j.status === 'queued'))
  }, [jobs])

  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const selectedJob = jobs.find((j) => j.id === selectedJobId) ?? jobs[0] ?? null

  /* 自动刷新（默认开 · 10s）：与 useJobPolling 取更密者 */
  const [autoRefresh, setAutoRefresh] = useState(true)
  const refreshInterval = autoRefresh ? (poll !== false ? poll : 10_000) : false

  const [activeStage, setActiveStage] = useState<PipelineStage>('load')
  useEffect(() => {
    if (selectedJob) setActiveStage(selectedJob.job_type)
  }, [selectedJob?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  /* 重新处理该文档 */
  const reprocessMutation = useCreatePipelineJob()

  if (!doc) {
    return (
      <div className="pl app-page">
        <header className="page-head">
          <div className="spread">
            <div>
              <div className="breadcrumb">
                <span>知识加工</span>
                <span>/</span>
                <Link to="/pipeline/libraries">知识库</Link>
              </div>
              <h1>文档链路</h1>
            </div>
          </div>
        </header>
        <main className="content">
          <div className="empty">
            <div className="e-t">未找到文档 {id}</div>
            <p>文档可能在其他知识库，或尚未入库</p>
            <Link className="btn" to="/pipeline/libraries">
              返回知识库
            </Link>
          </div>
        </main>
      </div>
    )
  }

  return (
    <div className="pl app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <Link className="btn ghost sm" to="/pipeline/libraries" style={{ marginRight: 2 }}>
                <ChevronLeft className="ic-sm ic" />
                返回文档列表
              </Link>
              <span>知识加工</span>
              <span>/</span>
              <Link to="/pipeline/libraries">知识库</Link>
              <span>/</span>
              <b className="truncate" style={{ color: 'var(--foreground)' }}>
                {doc.file_name}
              </b>
            </div>
            <h1>文档链路</h1>
            <div className="row" style={{ gap: 8, marginTop: 2 }}>
              <span className="muted" style={{ fontSize: 13 }}>
                {doc.file_name} · {STAGE_LABEL[selectedJob?.job_type ?? 'load'] ?? '—'} 锚定
              </span>
            </div>
          </div>
          <div className="actions">
            <button
              className="btn"
              disabled={reprocessMutation.isPending}
              onClick={() =>
                reprocessMutation.mutate(
                  {
                    data: {
                      job_type: 'load',
                      label: `${doc.file_name} · 重新处理`,
                      params: { document_id: doc.id, clean_downstream: true },
                    },
                  },
                  {
                    onSuccess: () => {
                      toast.success('已重新入队 · 本页将自动刷新')
                    },
                  },
                )
              }
            >
              <RefreshCw className="ic-sm ic" />
              重新处理该文档
            </button>
            <button className="btn ghost icon" onClick={toggle} title="切换 Light / Dark">
              {theme === 'dark' ? <Sun className="ic" /> : <Moon className="ic" />}
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        {/* 文档条卡：本文档上下文 + 运行选择 */}
        <section className="card">
          <div className="card-b" style={{ padding: '12px 16px' }}>
            <div className="spread" style={{ gap: 12, flexWrap: 'wrap' }}>
              <div className="row wrap" style={{ gap: 10 }}>
                <div style={{ minWidth: 0 }}>
                  <div className="cell-main truncate" style={{ fontWeight: 600 }}>
                    {doc.file_name}
                  </div>
                  <div className="cell-sub">文档 ID {doc.id} · 上传 {formatRelativeTime(doc.created_at)}</div>
                </div>
                <span
                  className={cn('badge', doc.status === 'failed' ? 'err' : 'ok')}
                  title="文档当前到达态"
                >
                  <span className="dot" />
                  {doc.status === 'failed' ? '失败' : '已入库'}
                </span>
              </div>
              <div className="row wrap" style={{ gap: 8 }}>
                <span className="muted" style={{ fontSize: 12 }}>
                  运行
                </span>
                <select
                  className="select"
                  style={{ width: 236 }}
                  aria-label="选择要查看的运行实例"
                  value={selectedJob?.id ?? ''}
                  onChange={(e) => setSelectedJobId(e.target.value)}
                >
                  {jobs.length === 0 && <option value="">暂无运行记录</option>}
                  {jobs.map((job) => (
                    <option key={job.id} value={job.id}>
                      {job.id.slice(0, 8)} · {STAGE_LABEL[job.job_type] ?? job.job_type} ·{' '}
                      {formatRelativeTime(job.created_at ?? null)}
                    </option>
                  ))}
                </select>
                <Link className="btn" to={`/pipeline/documents/${doc.id}`} title="查看切块预览与处理配置">
                  <ExternalLink className="ic-sm ic" />
                  在文档详情打开
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* 六阶段链路 + 阶段日志流 + 运行汇总 */}
        <section className="card" style={{ marginTop: 16 }}>
          <div className="card-h">
            <h3>链路分析</h3>
            <span className="badge neutral">{selectedJob ? `锚定 ${selectedJob.id.slice(0, 8)}` : '无运行'}</span>
            <span className="spacer" />
            <label className="btn ghost" style={{ cursor: 'pointer' }} title="每 10s 轮询该文档运行状态与日志">
              <input
                type="checkbox"
                className="switch mini"
                role="switch"
                checked={autoRefresh}
                onChange={(e) => setAutoRefresh(e.target.checked)}
              />
              自动刷新
            </label>
          </div>
          <div className="card-b">
            <div className="trace-grid">
              <div style={{ minWidth: 0 }}>
                <PipelineStageFlow
                  stages={buildStageFlow(jobs, selectedJob)}
                  activeStage={activeStage}
                  onSelect={setActiveStage}
                />
                <StageLogs doc={doc} stage={activeStage} jobs={jobs} interval={refreshInterval} />
              </div>
              <PipelineTraceTimeline jobs={jobs} documentId={doc.id} />
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}

/* ---------------- 六阶段链路形态（以选中 job 为锚聚合） ---------------- */

function jobDuration(job: PipelineJobView): string {
  if (!job.created_at || !job.updated_at) return '—'
  const ms = new Date(job.updated_at).getTime() - new Date(job.created_at).getTime()
  if (Number.isNaN(ms) || ms < 0) return '—'
  if (ms < 60_000) return `${(ms / 1000).toFixed(0)}s`
  return `${Math.floor(ms / 60_000)}m${Math.round((ms % 60_000) / 1000)}s`
}

function jobState(job: PipelineJobView): StageFlowItem['st'] {
  switch (job.status) {
    case 'done':
      return 'ok'
    case 'error':
      return 'err'
    case 'running':
    case 'queued':
      return 'run'
    default:
      return 'wait'
  }
}

function buildStageFlow(jobs: PipelineJobView[], anchor: PipelineJobView | null): StageFlowItem[] {
  return STAGE_ORDER.map((stage) => {
    const mine = jobs.filter((j) => j.job_type === stage)
    if (mine.length === 0) return { stage, st: 'wait' as const, duration: '—' }
    // 锚定 job 命中该阶段 → 用它；否则取该阶段最近一条
    const job = (anchor && anchor.job_type === stage ? anchor : mine[0])
    return { stage, st: jobState(job), duration: jobDuration(job) }
  })
}

/* ---------------- 阶段日志流 ---------------- */

function StageLogs({
  doc,
  stage,
  jobs,
  interval,
}: {
  doc: DocumentStatus
  stage: PipelineStage
  jobs: PipelineJobView[]
  interval: number | false
}) {
  const recordStages = ['load', 'chunk', 'embed'] as const
  const hasRecordStage = (recordStages as readonly string[]).includes(stage)

  // load/chunk/embed：G5 加工记录（按文件名检索最近一条）→ 内容轮询
  const recordsQuery = useListPipelineRecords(
    hasRecordStage ? (stage as 'load' | 'chunk' | 'embed') : 'load',
    { search: doc.file_name, page: 1, size: 5 },
    { query: { enabled: hasRecordStage } },
  )
  const record = recordsQuery.data?.data?.items?.[0]
  const contentQuery = useGetPipelineRecordContent(
    hasRecordStage ? (stage as 'load' | 'chunk' | 'embed') : 'load',
    record?.id ?? '',
    {
      query: {
        enabled: hasRecordStage && record != null,
        // SSE 缺失 → 轮询（自动刷新开关 / useJobPolling 控制节奏）
        refetchInterval: interval,
      },
    },
  )

  const lines: LogLine[] = useMemo(() => {
    if (hasRecordStage) {
      return contentToLogLines(contentQuery.data?.data, STAGE_LABEL[stage])
    }
    // store / graph_*：无记录产物 → 由该阶段最近 job 状态合成日志行
    const stageJobs = jobs.filter((j) => j.job_type === stage).slice(0, 5)
    return stageJobs.map((job) => ({
      ts: job.updated_at ?? job.created_at ?? '—',
      tag: STAGE_LABEL[stage],
      level: job.status === 'error' ? ('err' as const) : job.status === 'done' ? ('info' as const) : ('warn' as const),
      msg: `任务 ${job.id.slice(0, 8)} · ${job.status} · ${job.label ?? ''}${
        job.error ? ` · ${job.error}` : ''
      }`,
    }))
  }, [hasRecordStage, contentQuery.data, jobs, stage])

  const exportLogs = () => {
    const blob = new Blob([logLinesToText(lines)], { type: 'text/plain;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${STAGE_LABEL[stage]}.log`
    a.click()
    a.remove()
    toast.success(`已导出 ${lines.length} 行日志 → ${STAGE_LABEL[stage]}.log`)
  }

  const state = stageStateOf(jobs, stage)
  return (
    <PipelineLogStream
      stage={stage}
      state={state}
      lines={lines}
      loading={contentQuery.isLoading || recordsQuery.isLoading}
      onExport={exportLogs}
    />
  )
}

function stageStateOf(jobs: PipelineJobView[], stage: PipelineStage): StageFlowItem['st'] {
  const mine = jobs.find((j) => j.job_type === stage)
  if (!mine) return 'wait'
  switch (mine.status) {
    case 'done':
      return 'ok'
    case 'error':
      return 'err'
    case 'running':
    case 'queued':
      return 'run'
    default:
      return 'wait'
  }
}
