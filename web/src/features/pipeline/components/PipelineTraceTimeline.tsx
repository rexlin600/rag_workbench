import { Link } from 'react-router'
import { CircleX, Cpu, FileText, RotateCw, Timer } from 'lucide-react'
import type { PipelineJobView } from '@/api/generated/model'
import { PipelineJobTable } from '@/features/pipeline/components/PipelineJobTable'

/** 运行汇总卡（原型 pipeline-runs 右侧 .sumrow 直译）+ 运行任务表。 */
export function PipelineTraceTimeline({
  jobs,
  documentId,
}: {
  jobs: PipelineJobView[]
  documentId: number
}) {
  const times = jobs
    .flatMap((j) => [j.created_at, j.updated_at])
    .filter((t): t is string => Boolean(t))
    .map((t) => new Date(t).getTime())
    .filter((t) => !Number.isNaN(t))
  const spanMs = times.length > 1 ? Math.max(...times) - Math.min(...times) : 0
  const totalText =
    spanMs >= 60_000
      ? `${Math.floor(spanMs / 60_000)}m${Math.round((spanMs % 60_000) / 1000)}s`
      : `${(spanMs / 1000).toFixed(1)}s`
  const failCount = jobs.filter((j) => j.status === 'error').length
  const runningCount = jobs.filter((j) => j.status === 'running' || j.status === 'queued').length

  return (
    <aside className="card" style={{ boxShadow: 'none' }}>
      <div className="card-b" style={{ padding: '12px 14px' }}>
        <div className="label" style={{ marginBottom: 4 }}>
          运行汇总
        </div>
        <div className="sumrow">
          <span className="k">
            <Timer className="ic-sm ic" />
            总耗时
          </span>
          <span className="v num">{totalText}</span>
        </div>
        <div className="sumrow">
          <span className="k">
            <Cpu className="ic-sm ic" />
            tokens
          </span>
          <span className="v num">—</span>
        </div>
        <div className="sumrow">
          <span className="k">
            <RotateCw className="ic-sm ic" />
            进行中
          </span>
          <span className="v num">{runningCount}</span>
        </div>
        <div className="sumrow">
          <span className="k">
            <CircleX className="ic-sm ic" />
            失败
          </span>
          <span
            className="v num"
            style={{ color: failCount > 0 ? 'var(--destructive)' : 'var(--ok)' }}
          >
            {failCount}
          </span>
        </div>
        <Link className="btn sm" style={{ width: '100%', marginTop: 12 }} to={`/pipeline/documents/${documentId}`}>
          <FileText className="ic-sm ic" />
          在文档中查看
        </Link>
        <p className="muted" style={{ fontSize: 11, margin: '8px 0 0' }}>
          失败阶段支持从上一成功阶段断点续跑
        </p>
      </div>

      <div className="card-b" style={{ borderTop: '1px solid var(--border)', padding: '12px 14px' }}>
        <div className="label" style={{ marginBottom: 8 }}>
          处理任务
        </div>
        <PipelineJobTable jobs={jobs} documentId={documentId} />
      </div>
    </aside>
  )
}
