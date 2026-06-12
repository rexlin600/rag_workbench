import api from '../axios'

export interface ChatSessionInfo {
  id: number
  user_id: number
  title: string
  summary?: string | null
  metadata?: Record<string, any>
  created_at: string
  updated_at: string
}

export interface ChatSessionListResponse {
  items: ChatSessionInfo[]
  total: number
}

export interface ChatSessionCreate {
  title?: string | null
}

export interface ChatSessionUpdate {
  title?: string | null
  summary?: string | null
  metadata?: Record<string, any> | null
}

export interface MessageInfo {
  id: number
  session_id: number
  client_message_id?: string | null
  role: string
  content: string
  thought_content?: string | null
  rating?: boolean | null
  total_tokens: number
  retrieval_refs: Record<string, any>[]
  statistics_data: Record<string, any>
  created_at: string
  updated_at: string
}

export interface MessageListResponse {
  items: MessageInfo[]
  total: number
  has_more?: boolean
  next_before_id?: number | null
}

export interface MessageCreate {
  client_message_id?: string
  role: string
  content: string
  thought_content?: string | null
  total_tokens?: number
  retrieval_refs?: Record<string, any>[]
  statistics_data?: Record<string, any>
}

export interface MessagePairCreate {
  user: MessageCreate
  assistant: MessageCreate
}

export interface MessageRetrievalDetail {
  id: number
  message_id: number
  doc_id?: string | null
  title?: string | null
  raw_content?: string | null
  score?: number | null
  chunk_level?: string | null
  parent_id?: string | null
  child_content?: string | null
  grading_label?: string | null
  grading_score?: number | null
  created_at: string
}

export interface QuestionInfo {
  id: number
  content: string
  created_at: string
}

export interface QuestionListResponse {
  items: QuestionInfo[]
  total: number
  has_more?: boolean
  next_before_id?: number | null
}

export async function listSessions(page = 1, pageSize = 20): Promise<ChatSessionListResponse> {
  return api.get('/api/v1/chat/sessions', { params: { page, page_size: pageSize } })
}

export async function createSession(payload: ChatSessionCreate): Promise<ChatSessionInfo> {
  return api.post('/api/v1/chat/sessions', payload)
}

export async function updateSession(sessionId: number, payload: ChatSessionUpdate): Promise<ChatSessionInfo> {
  return api.patch(`/api/v1/chat/sessions/${sessionId}`, payload)
}

export async function deleteSession(sessionId: number): Promise<{ success: boolean }>{
  return api.delete(`/api/v1/chat/sessions/${sessionId}`)
}

export async function listMessages(
  sessionId: number,
  page = 1,
  pageSize = 50,
  beforeId?: number | null
): Promise<MessageListResponse> {
  return api.get(`/api/v1/chat/sessions/${sessionId}/messages`, {
    params: { page, page_size: pageSize, before_id: beforeId ?? undefined }
  })
}

export async function appendMessagePair(sessionId: number, payload: MessagePairCreate): Promise<{ success: boolean }>{
  return api.post(`/api/v1/chat/sessions/${sessionId}/messages`, payload)
}

export async function appendMessage(sessionId: number, payload: MessageCreate): Promise<MessageInfo> {
  return api.post(`/api/v1/chat/sessions/${sessionId}/messages/single`, payload)
}

export async function getMessageRetrievalDetails(
  sessionId: number,
  messageId: number
): Promise<MessageRetrievalDetail[]> {
  return api.get(`/api/v1/chat/sessions/${sessionId}/messages/${messageId}/retrieval-details`)
}

export async function listQuestions(
  sessionId: number,
  pageSize = 200,
  beforeId?: number | null
): Promise<QuestionListResponse> {
  return api.get(`/api/v1/chat/sessions/${sessionId}/questions`, {
    params: { page_size: pageSize, before_id: beforeId ?? undefined }
  })
}

export async function updateMessageRating(
  sessionId: number,
  messageId: number,
  rating: boolean | null
): Promise<{ success: boolean }> {
  return api.patch(`/api/v1/chat/sessions/${sessionId}/messages/${messageId}/rating`, { rating })
}
