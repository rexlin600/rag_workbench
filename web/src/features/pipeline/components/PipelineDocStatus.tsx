import { CircleCheck, CircleX, Clock, LoaderCircle, TriangleAlert } from 'lucide-react'
import type { DocumentStatus } from '@/api/generated/model'
import { cn } from '@/lib/utils'
import {
  DOC_STATUS_LABEL,
  STAGE_SHORT,
  extClass,
  extOf,
  failStageLabel,
  isDoneStatus,
  statusSubline,
  type PipelineStage,
} from '@/features/pipeline/constants'

/** 文件类型徽章（原型 .ext-chip + ext 色类）。 */
export function PipelineExtChip({ name, lg }: { name: string; lg?: boolean }) {
  const ext = extOf(name)
  return (
    <span className={cn('ext-chip', extClass(ext), lg && 'ext-lg')}>{ext.toUpperCase()}</span>
  )
}

/** 到达态徽章（R5）：indexed/graphed → 已完成（ok），failed → 失败（err）。 */
export function PipelineDocStatusBadge({ doc }: { doc: DocumentStatus }) {
  if (doc.status === 'failed') {
    return (
      <span className="badge err">
        <CircleX className="ic-sm ic" />
        失败
      </span>
    )
  }
  if (isDoneStatus(doc.status)) {
    return (
      <span className="badge ok">
        <CircleCheck className="ic-sm ic" />
        已完成
      </span>
    )
  }
  return (
    <span className="badge info">
      <span className="dot" />
      {DOC_STATUS_LABEL[doc.status]}
    </span>
  )
}

function activeStageShort(doc: DocumentStatus): string {
  const stage = doc.active_stage as PipelineStage | null | undefined
  return stage ? STAGE_SHORT[stage] : '处理'
}

/** 态 2 状态列（st-cell）：到达态徽章 + 次行说明；执行中为瞬时覆盖态（进度条 + X%）。 */
export function PipelineStatusCell({ doc }: { doc: DocumentStatus }) {
  const running = doc.active_job_id != null && doc.active_stage != null
  const percent = running ? (doc.progress?.value ?? null) : null
  return (
    <div className="st-cell">
      {running ? (
        <span className="badge warn">
          <LoaderCircle className="ic-sm ic ic-spin" />
          执行中
        </span>
      ) : (
        <PipelineDocStatusBadge doc={doc} />
      )}
      {running && percent != null && (
        <div className="progress thin">
          <i style={{ width: `${Math.max(2, Math.min(100, percent))}%` }} />
        </div>
      )}
      {running ? (
        <span className="cell-sub warn-c">
          <LoaderCircle className="ic-sm ic ic-spin" />
          执行中 · {activeStageShort(doc)}
          {percent != null ? ` ${Math.round(percent)}%` : ''}
        </span>
      ) : doc.status === 'failed' ? (
        <span className="cell-sub err-c">
          <TriangleAlert className="ic-sm ic" />
          {failStageLabel(doc)} · {doc.fail_reason ?? '未知原因'}
        </span>
      ) : (
        <span className="cell-sub muted">{statusSubline(doc)}</span>
      )}
    </div>
  )
}

/** 排队中（刚提交、尚无到达态）徽章。 */
export function PipelineQueuedBadge() {
  return (
    <span className="badge warn">
      <Clock className="ic-sm ic" />
      排队中
    </span>
  )
}
