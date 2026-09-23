/**
 * 文档切块 API 服务
 */
import api from '../axios'
import { markJobFinished, submitPipelineJob, watchPipelineJob } from './pipelineJobApi'

export interface ChunkDocumentRequest {
  file_id: string
  chunk_strategy: string
  chunk_strategy_params?: Record<string, unknown>
}

export interface ChunkDocumentResponse {
  success: boolean
  data?: {
    file_path: string
    filename: string
    metadata: {
      id: string
      doc_id: string
      doc_name: string
      doc_category?: string
      doc_size?: number
      timestamp: string
      chunk: {
        chunk_code: string
        chunk_name: string
        chunk_params: Record<string, unknown>
        chunk_duration: number
        total: number
        parent_total?: number
        child_total?: number
        preview_total?: number
        is_truncated?: boolean
      }
    }
    chunks: Array<{
      chunk_id: string
      content: string
      word_count: number
      schema?: Record<string, unknown>
      chunk_level?: string
      parent_id?: string
    }>
  }
  message?: string
}

// ==================== 流式切块类型定义 ====================

export type ChunkStreamEventType = 'progress' | 'done' | 'error'

export interface ChunkStreamProgressEvent {
  type: 'progress'
  value: number
  message: string
}

export interface ChunkStreamDoneEvent {
  type: 'done'
  metadata: NonNullable<ChunkDocumentResponse['data']>['metadata']
  chunks: Array<{
    chunk_id: string
    content: string
    word_count: number
    schema: Record<string, unknown>
    chunk_level?: string
    parent_id?: string
  }>
  total: number
}

export interface ChunkStreamErrorEvent {
  type: 'error'
  message: string
}

export type ChunkStreamEvent = ChunkStreamProgressEvent | ChunkStreamDoneEvent | ChunkStreamErrorEvent

// ==================== API 函数 ====================

// ==================== 正则验证 ====================

export interface ValidateSeparatorResponse {
  success: boolean
  error?: string
  data?: {
    match_count: number
    segment_count: number
    total_chars: number
    preview: Array<{
      index: number
      char_count: number
      content_preview: string
    }>
  }
}

/**
 * 验证父层分隔符正则，预览切分结果
 */
export async function validateSeparator(
  fileId: string,
  parentSeparator: string,
  isSeparatorRegex: boolean = true,
  maxPreview: number = 5
): Promise<ValidateSeparatorResponse> {
  const formData = new FormData()
  formData.append('file_id', fileId)
  formData.append('parent_separator', parentSeparator)
  formData.append('is_separator_regex', String(isSeparatorRegex))
  formData.append('max_preview', String(maxPreview))

  const response = await api.post<ValidateSeparatorResponse>(
    '/api/v1/chunk-document/validate-separator',
    formData
  )
  return response
}

/**
 * 递归切块：用当前分隔符参数对文档开头实切，获取前 N 块示例
 */
export interface SeparatorPreviewResponse {
  success: boolean
  error?: string
  data?: {
    source_item_count: number
    sample_item_count: number
    sample_chunk_count: number
    sample_truncated: boolean
    examples: Array<{
      index: number
      char_count: number
      content: string
      content_truncated: boolean
    }>
  }
}

export async function previewSeparatorChunks(
  fileId: string,
  chunkStrategyParams: Record<string, any>,
  maxExamples: number = 2
): Promise<SeparatorPreviewResponse> {
  const formData = new FormData()
  formData.append('file_id', fileId)
  formData.append('chunk_strategy_params', JSON.stringify(chunkStrategyParams ?? {}))
  formData.append('max_examples', String(maxExamples))

  const response = await api.post<SeparatorPreviewResponse>(
    '/api/v1/chunk-document/preview-separators',
    formData
  )
  return response
}

/**
 * 开始切块文档
 */
export async function chunkDocument(
  request: ChunkDocumentRequest
): Promise<ChunkDocumentResponse> {
  const formData = new FormData()
  formData.append('file_id', request.file_id)
  formData.append('chunk_strategy', request.chunk_strategy)
  
  if (request.chunk_strategy_params) {
    formData.append('chunk_strategy_params', JSON.stringify(request.chunk_strategy_params))
  }

  const response = await api.post<ChunkDocumentResponse>(
    '/api/v1/chunk-document/start',
    formData
  )
  return response
}

/**
 * 流式切块文档（SSE）
 * @param request 切块请求
 * @param signal AbortSignal，组件卸载时用于中止请求
 * @returns AsyncGenerator，每次 yield 一个 ChunkStreamEvent
 */
export async function* chunkDocumentStream(
  request: ChunkDocumentRequest,
  signal?: AbortSignal
): AsyncGenerator<ChunkStreamEvent, void, unknown> {
  const formData = new FormData()
  formData.append('file_id', request.file_id)
  formData.append('chunk_strategy', request.chunk_strategy)
  if (request.chunk_strategy_params) {
    formData.append('chunk_strategy_params', JSON.stringify(request.chunk_strategy_params))
  }
  try {
    const job = await submitPipelineJob('chunk', formData)
    for await (const event of watchPipelineJob<ChunkStreamEvent>(job.id, signal)) {
      if ((event as { type?: string }).type === 'snapshot') continue
      if (event.type === 'done' || event.type === 'error') markJobFinished('chunk')
      yield event
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '提交切块任务失败',
    }
  }
}

