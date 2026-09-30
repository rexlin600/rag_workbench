/**
 * 流水线后台任务：提交后服务端继续跑，进度以轮询获取（任务状态持久化在
 * 数据库，多 worker 部署下任意实例可应答），断开/关 Tab 不会取消任务。
 */
import api from '../axios'
import { createLogger } from '@/utils/logger'

const logger = createLogger('pipelineJobApi')

export type PipelineJobType = 'load' | 'chunk' | 'embed' | 'store' | 'graph' | 'graph_community'
export type PipelineJobStatus = 'queued' | 'running' | 'done' | 'error'

export interface PipelineJobInfo {
  id: string
  job_type: PipelineJobType
  label: string
  status: PipelineJobStatus
  progress: {
    value?: number
    message?: string
    current?: number
    total?: number
    elapsed_ms?: number
    throughput_per_second?: number
    eta_seconds?: number
    retry_count?: number
    concurrency?: number
  }
  result?: Record<string, unknown> | null
  error?: string | null
  created_at: string
  updated_at: string
}

const POLL_INTERVAL_MS = 1000

// localStorage（非 sessionStorage）：任务态在服务端数据库，
// 跨标签页/新开窗口也能恢复观看
const STORAGE_PREFIX = 'ragwb:pipeline-job:'

export function savePipelineJobId(jobType: PipelineJobType, jobId: string) {
  localStorage.setItem(`${STORAGE_PREFIX}${jobType}`, jobId)
}

export function getPipelineJobId(jobType: PipelineJobType): string | null {
  return localStorage.getItem(`${STORAGE_PREFIX}${jobType}`)
}

export function clearPipelineJobId(jobType: PipelineJobType) {
  localStorage.removeItem(`${STORAGE_PREFIX}${jobType}`)
}

export async function getPipelineJob(jobId: string): Promise<PipelineJobInfo | null> {
  const response = await api.get<{ success: boolean; data?: PipelineJobInfo }>(
    `/api/v1/pipeline-jobs/${jobId}`
  )
  if (!response.success || !response.data) return null
  return response.data
}

const JOB_SUBMIT_PATH: Record<Exclude<PipelineJobType, 'load'>, string> = {
  chunk: 'chunk',
  embed: 'embed',
  store: 'store',
  graph: 'graph-extract',
  graph_community: 'graph-community',
}

export async function submitPipelineJob(
  jobType: Exclude<PipelineJobType, 'load'>,
  formData: FormData
): Promise<PipelineJobInfo> {
  const response = await api.post<{ success: boolean; data?: PipelineJobInfo }>(
    `/api/v1/pipeline-jobs/${JOB_SUBMIT_PATH[jobType]}`,
    formData
  )
  if (!response.success || !response.data) {
    throw new Error('提交后台任务失败')
  }
  savePipelineJobId(jobType, response.data.id)
  return response.data
}

export async function submitLoadJob(
  formData: FormData,
  onUploadProgress?: (percent: number) => void
): Promise<PipelineJobInfo> {
  const response = await api.post<{ success: boolean; data?: PipelineJobInfo }>(
    '/api/v1/pipeline-jobs/load',
    formData,
    onUploadProgress
      ? {
          onUploadProgress: (e) => {
            if (e.total) onUploadProgress(Math.round((e.loaded / e.total) * 100))
          },
        }
      : undefined
  )
  if (!response.success || !response.data) {
    throw new Error('提交加载任务失败')
  }
  savePipelineJobId('load', response.data.id)
  return response.data
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(finish, ms)
    function finish() {
      clearTimeout(timer)
      signal?.removeEventListener('abort', finish)
      resolve()
    }
    signal?.addEventListener('abort', finish)
  })
}

/**
 * 轮询任务并按快照差异合成事件流（与旧 SSE 事件形状对齐，页面消费方无感）：
 * - progress 变化 → {type:'progress', ...progress}
 * - 终态 done → {type:'done', ...result}
 * - 终态 error → {type:'error', message}
 */
export async function* watchPipelineJob<T = Record<string, unknown>>(
  jobId: string,
  signal?: AbortSignal
): AsyncGenerator<T, void, unknown> {
  let lastProgressJson = ''
  for (;;) {
    if (signal?.aborted) return
    let job: PipelineJobInfo | null = null
    try {
      job = await getPipelineJob(jobId)
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      logger.error('轮询任务状态失败:', error)
      yield {
        type: 'error',
        message: error instanceof Error ? error.message : '轮询任务状态失败',
      } as T
      return
    }
    if (!job) {
      yield { type: 'error', message: '任务不存在或已被清理' } as T
      return
    }

    const progress = job.progress || {}
    const progressJson = JSON.stringify(progress)
    if (progressJson !== lastProgressJson && Object.keys(progress).length > 0) {
      lastProgressJson = progressJson
      yield { type: 'progress', ...progress } as T
    }

    if (job.status === 'done') {
      yield { type: 'done', ...(job.result || {}) } as T
      return
    }
    if (job.status === 'error') {
      yield { type: 'error', message: job.error || '后台任务失败' } as T
      return
    }
    await sleep(POLL_INTERVAL_MS, signal)
  }
}

export function markJobFinished(jobType: PipelineJobType, status?: string) {
  if (!status || status === 'done' || status === 'error') {
    clearPipelineJobId(jobType)
  }
}

export interface PipelineJobListQuery {
  job_type?: PipelineJobType
  status?: PipelineJobStatus
  limit?: number
}

export async function listPipelineJobs(query: PipelineJobListQuery = {}): Promise<PipelineJobInfo[]> {
  const response = await api.get<{ success: boolean; data?: PipelineJobInfo[] }>(
    '/api/v1/pipeline-jobs',
    {
      params: {
        job_type: query.job_type,
        status: query.status,
        limit: query.limit ?? 50,
      },
    },
  )
  if (response.success === false || response.data === undefined) {
    throw new Error('\u67e5\u8be2\u6784\u5efa\u5386\u53f2\u5931\u8d25')
  }
  return response.data
}

export interface PipelineJobListPagedQuery {
  /** 多类型合并为一条时间线（如构建历史 = graph + graph_community） */
  job_types?: PipelineJobType[]
  status?: PipelineJobStatus
  page?: number
  page_size?: number
}

export interface PipelineJobPage {
  items: PipelineJobInfo[]
  total: number
  page: number
  page_size: number
}

/** 分页列出流水线任务（服务端 created_at 倒序 + total 计数） */
export async function listPipelineJobsPaged(
  query: PipelineJobListPagedQuery = {}
): Promise<PipelineJobPage> {
  const response = await api.get<{ success: boolean; data?: PipelineJobPage }>(
    '/api/v1/pipeline-jobs',
    {
      params: {
        job_type: query.job_types?.length ? query.job_types.join(',') : undefined,
        status: query.status,
        page: query.page ?? 1,
        page_size: query.page_size ?? 10,
      },
    },
  )
  if (response.success === false || response.data === undefined) {
    throw new Error('查询构建历史失败')
  }
  return response.data
}
