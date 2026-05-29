import api from '../axios'

export interface CollectionInfo {
  name: string
  description: string | null
  parameters: Record<string, unknown>
  dimension: number
  metric_type: string | null
  vector_type?: string | null
  status: string | null
  count: number | null
  created_at: string | null
  embedding_provider?: string | null
  embedding_model?: string | null
}

export async function listCollections(): Promise<CollectionInfo[]> {
  const res = await api.get<CollectionInfo[]>('/api/v1/search-configs')
  return res ?? []
}
