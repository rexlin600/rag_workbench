import { onBeforeUnmount } from 'vue'
import {
  clearPipelineJobId,
  getPipelineJob,
  getPipelineJobId,
  markJobFinished,
  watchPipelineJob,
  type PipelineJobInfo,
  type PipelineJobType,
} from '@/services/pipeline/pipelineJobApi'

export function useResumePipelineJob<T extends { type?: string }>(
  jobType: PipelineJobType,
  applyEvent: (event: T) => void,
  applySnapshot?: (job: PipelineJobInfo) => void,
) {
  let abortController: AbortController | null = null

  const detach = () => {
    abortController?.abort()
    abortController = null
  }

  onBeforeUnmount(detach)

  const resume = async (): Promise<boolean> => {
    const jobId = getPipelineJobId(jobType)
    if (!jobId) return false
    let job: PipelineJobInfo | null = null
    try {
      job = await getPipelineJob(jobId)
    } catch {
      clearPipelineJobId(jobType)
      return false
    }
    if (!job) {
      clearPipelineJobId(jobType)
      return false
    }
    applySnapshot?.(job)
    if (job.status === 'done' && job.result) {
      applyEvent({ type: 'done', ...job.result } as T)
      markJobFinished(jobType, 'done')
      return true
    }
    if (job.status === 'error') {
      // 合成的错误事件只携带公共字段，与具体页面的事件联合类型无静态重叠
      applyEvent({ type: 'error', message: job.error || '后台任务失败' } as unknown as T)
      markJobFinished(jobType, 'error')
      return true
    }
    abortController = new AbortController()
    try {
      for await (const event of watchPipelineJob<T>(jobId, abortController.signal)) {
        if ((event as { type?: string }).type === 'snapshot') continue
        if (event.type === 'done' || event.type === 'error') markJobFinished(jobType)
        applyEvent(event)
      }
    } finally {
      abortController = null
    }
    return true
  }

  return { resume, detach }
}