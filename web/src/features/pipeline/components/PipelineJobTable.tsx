import { Ban, RotateCw } from 'lucide-react'
import type { PipelineJobView } from '@/api/generated/model'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  getListPipelineJobsQueryKey,
  useCancelPipelineJob,
  useCreatePipelineJob,
} from '@/api/generated/pipeline/pipeline'
import { formatRelativeTime } from '@/lib/format'
import {
  JOB_STATUS_META,
  STAGE_LABEL,
  isJobActive,
  jobProgressValue,
} from '@/features/pipeline/constants'

/** 处理任务表（任务要求补充，原型态 2 无此卡）：
 * 心跳 = updated_at 相对时间（随 useJobPolling 刷新）；进度条读 job.progress.value；
 * 取消 = DELETE /pipeline/jobs/{id}；重试 = 契约无重试端点，前端按原 job_type 重新入队。 */
export function PipelineJobTable({
  jobs,
  documentId,
}: {
  jobs: PipelineJobView[]
  documentId?: number
}) {
  const queryClient = useQueryClient()
  const cancelMutation = useCancelPipelineJob()
  const retryMutation = useCreatePipelineJob()

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: getListPipelineJobsQueryKey() })
  }

  const cancel = (job: PipelineJobView) => {
    cancelMutation.mutate(
      { jobId: job.id },
      {
        onSuccess: () => {
          toast.success(`已取消任务 ${job.id.slice(0, 8)}（${STAGE_LABEL[job.job_type] ?? job.job_type}）`)
          refresh()
        },
      },
    )
  }

  const retry = (job: PipelineJobView) => {
    retryMutation.mutate(
      {
        data: {
          job_type: job.job_type,
          label: `${job.label ?? job.id} · 重试`,
          params: { retry_of: job.id, document_id: documentId },
        },
      },
      {
        onSuccess: () => {
          toast.success(`已重新入队：${STAGE_LABEL[job.job_type] ?? job.job_type} 任务`)
          refresh()
        },
      },
    )
  }

  if (jobs.length === 0) {
    return (
      <div className="empty">
        <div className="e-t">暂无处理任务</div>
        <p>上传文档或重跑后，任务将在此展示心跳与进度</p>
      </div>
    )
  }

  return (
    <div className="table-wrap">
      <table className="tbl">
        <thead>
          <tr>
            <th>任务</th>
            <th>类型</th>
            <th>状态</th>
            <th style={{ minWidth: 132 }}>进度</th>
            <th>心跳</th>
            <th>创建</th>
            <th style={{ width: 120 }}>操作</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => {
            const meta = JOB_STATUS_META[job.status]
            const progress = jobProgressValue(job)
            const active = isJobActive(job)
            return (
              <tr key={job.id}>
                <td>
                  <div className="cell-main mono" title={job.id}>
                    {job.id.slice(0, 8)}
                  </div>
                  <div className="cell-sub truncate">{job.label ?? '—'}</div>
                </td>
                <td>{STAGE_LABEL[job.job_type] ?? job.job_type}</td>
                <td>
                  <span className={`badge ${meta.badge}`}>
                    {active && <span className="dot" />}
                    {meta.label}
                  </span>
                  {job.status === 'error' && job.error && (
                    <div className="cell-sub err-c truncate" title={job.error}>
                      {job.error}
                    </div>
                  )}
                </td>
                <td>
                  {progress != null ? (
                    <div className="progress thin" title={`${progress}%`}>
                      <i style={{ width: `${Math.max(2, progress)}%` }} />
                    </div>
                  ) : (
                    <span className="muted">—</span>
                  )}
                </td>
                <td className="nowrap">{formatRelativeTime(job.updated_at ?? null)}</td>
                <td className="num nowrap">{formatRelativeTime(job.created_at ?? null)}</td>
                <td className="ops">
                  {(job.status === 'error' || job.status === 'canceled') && (
                    <button
                      className="op-link"
                      disabled={retryMutation.isPending}
                      onClick={() => retry(job)}
                    >
                      <RotateCw className="ic ic-sm" />
                      重试
                    </button>
                  )}
                  {active && (
                    <button
                      className="op-link danger"
                      disabled={cancelMutation.isPending}
                      onClick={() => cancel(job)}
                    >
                      <Ban className="ic ic-sm" />
                      取消
                    </button>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
