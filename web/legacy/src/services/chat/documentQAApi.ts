/** Stateless document QA client. Conversation and memory belong to the caller. */
import api, { API_BASE_URL } from '../axios'
import { createParser } from 'eventsource-parser'

export interface ConversationMessage { role: 'user' | 'assistant'; content: string }

export interface DocumentQARequest {
  provider: string; vector_db_name: string; collection_name: string; question: string
  /** 同租户多集合问答：附加集合并行召回 + RRF 融合 + 引用透传来源集合 */
  collection_names?: string[]
  embedding_provider: string; embedding_model: string; top_k: number
  threshold?: number; dimension?: number; conversation_history?: ConversationMessage[]
  /** Caller-provided context; never retrievable or citable knowledge. */
  memory_context?: string; response_instructions?: string
  include_references?: boolean; include_chunk_content?: boolean; max_references?: number
  trace_level?: 'none' | 'summary' | 'debug'
  filter_expression?: string; metric_type?: string; search_params?: Record<string, unknown>
  output_fields?: string[]; partition_names?: string[]; consistency_level?: string
  timeout?: number; offset?: number; rerank_provider?: string; rerank_model?: string
  recall_top_k?: number; rerank_top_n?: number; rerank_threshold?: number
  prompt_template_mode?: 'system'; prompt_template_id?: number; answer_llm_config_id?: number
  thinking_enabled?: boolean; llm_provider?: string; llm_model?: string
  llm_parameters?: Record<string, unknown>
}

export interface DocumentQAReference {
  reference_id: string; document_id?: string; score?: number; excerpt?: string; content?: string
  /** 来源集合（多集合问答时逐块透传） */
  collection_name?: string
}
export interface DocumentQAResponseData {
  answer: string; references?: DocumentQAReference[]; trace?: Record<string, unknown>
  usage?: Record<string, number>; latency_ms?: number
}
export interface DocumentQAResponse { success: boolean; message?: string; data?: DocumentQAResponseData }
export interface StreamChunk {
  type: 'search_result' | 'answer_chunk' | 'reasoning_chunk' | 'done' | 'error' | 'heartbeat' | string
  content?: string; data?: DocumentQAResponseData | Record<string, unknown>; error?: string
}

export async function documentQASearch(request: DocumentQARequest): Promise<DocumentQAResponse> {
  return api.post<DocumentQAResponse>('/api/v1/document-qa/search', request)
}

export async function* documentQAStream(request: DocumentQARequest, signal?: AbortSignal): AsyncGenerator<StreamChunk, void> {
  const response = await fetch(`${API_BASE_URL}/api/v1/document-qa/stream`, {
    method: 'POST', headers: { Accept: 'text/event-stream', 'Content-Type': 'application/json' },
    body: JSON.stringify(request), signal,
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}: ${await response.text()}`)
  if (!response.body) throw new Error('Response body is not readable')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  const pending: StreamChunk[] = []
  const parser = createParser({ onEvent(event) {
    try { const chunk = JSON.parse(event.data) as StreamChunk; if (chunk.type !== 'heartbeat') pending.push(chunk) } catch { /* ignore malformed SSE */ }
  } })
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) { const tail = decoder.decode(); if (tail) parser.feed(tail); yield* pending.splice(0); return }
      parser.feed(decoder.decode(value, { stream: true }))
      yield* pending.splice(0)
    }
  } finally { parser.reset(); reader.releaseLock() }
}
