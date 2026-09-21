/**
 * 流水线后台任务：提交后服务端继续跑，观看 SSE 断开不会取消任务。
 */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'
import { createLogger } from '@/utils/logger'

const logger = createLogger('pipelineJobApi')

export type PipelineJobType = 'load' | 'chunk' | 'embed' | 'store'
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
  event_count?: number
}

export interface PipelineJobSnapshotEvent extends PipelineJobInfo {
  type: 'snapshot'
}

const STORAGE_PREFIX = 'ragwb:pipeline-job:'

export function savePipelineJobId(jobType: PipelineJobType, jobId: string) {
  sessionStorage.setItem(`${STORAGE_PREFIX}${jobType}`, jobId)
}

export function getPipelineJobId(jobType: PipelineJobType): string | null {
  return sessionStorage.getItem(`${STORAGE_PREFIX}${jobType}`)
}

export function clearPipelineJobId(jobType: PipelineJobType) {
  sessionStorage.removeItem(`${STORAGE_PREFIX}${jobType}`)
}

export async function getPipelineJob(jobId: string): Promise<PipelineJobInfo | null> {
  const response = await api.get<{ success: boolean; data?: PipelineJobInfo }>(
    `/api/v1/pipeline-jobs/${jobId}`
  )
  if (!response.success || !response.data) return null
  return response.data
}

export async function submitPipelineJob(
  jobType: Exclude<PipelineJobType, 'load'>,
  formData: FormData
): Promise<PipelineJobInfo> {
  const response = await api.post<{ success: boolean; data?: PipelineJobInfo }>(
    `/api/v1/pipeline-jobs/${jobType}`,
    formData
  )
  if (!response.success || !response.data) {
    throw new Error('提交后台任务失败')
  }
  savePipelineJobId(jobType, response.data.id)
  return response.data
}

export async function submitLoadJob(formData: FormData): Promise<PipelineJobInfo> {
  const response = await api.post<{ success: boolean; data?: PipelineJobInfo }>(
    '/api/v1/pipeline-jobs/load',
    formData
  )
  if (!response.success || !response.data) {
    throw new Error('提交加载任务失败')
  }
  savePipelineJobId('load', response.data.id)
  return response.data
}

export async function* watchPipelineJob<T = Record<string, unknown>>(
  jobId: string,
  signal?: AbortSignal
): AsyncGenerator<T, void, unknown> {
  const url = `${API_BASE_URL}/api/v1/pipeline-jobs/${jobId}/stream`
  const token = localStorage.getItem('access_token')
  const pending: T[] = []
  const parser = createParser({
    onEvent: (event) => {
      try {
        pending.push(JSON.parse(event.data))
      } catch (e) {
        logger.error('Failed to parse SSE chunk:', e, event.data)
      }
    },
  })

  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        Accept: 'text/event-stream',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      signal,
    })
    if (!response.ok) {
      if (response.status === 401) {
        localStorage.removeItem('access_token')
        localStorage.removeItem('user_info')
      }
      throw new Error(`HTTP ${response.status}: ${await response.text()}`)
    }
    reader = response.body?.getReader()
    if (!reader) throw new Error('Response body is not readable')
    const decoder = new TextDecoder()
    try {
      while (true) {
        const { done, value } = await reader.read()
        if (done) {
          const tail = decoder.decode(undefined, { stream: false })
          if (tail) parser.feed(tail)
          yield* pending.splice(0)
          break
        }
        parser.feed(decoder.decode(value, { stream: true }))
        yield* pending.splice(0)
      }
    } finally {
      parser.reset()
      try { reader.releaseLock() } catch { /* already released */ }
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '未知错误',
    } as T
  }
}

export function markJobFinished(jobType: PipelineJobType, status?: string) {
  if (!status || status === 'done' || status === 'error') {
    clearPipelineJobId(jobType)
  }
}
