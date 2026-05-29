import api from '../axios'
import type { SearchConfig } from './searchConfigApi'

export interface VectorDatabase {
  id: number
  provider: string
  provider_display_name: string
  vector_db_name: string
  vector_db_display_name: string
  description: string | null
  is_local: boolean
  parameters: Array<Record<string, unknown>>
  enable: boolean
  created_at: string
  updated_at: string
}

export async function getVectorDatabases(): Promise<VectorDatabase[]> {
  const res = await api.get<{ success: boolean; data: SearchConfig[] }>('/api/v1/search-configs')
  return (res.data ?? []).map((cfg) => ({
    id: cfg.id,
    provider: cfg.vector_db_name,
    provider_display_name: cfg.vector_db_name,
    vector_db_name: cfg.vector_db_name,
    vector_db_display_name: cfg.name,
    description: cfg.description,
    is_local: false,
    parameters: [],
    enable: cfg.is_active,
    created_at: cfg.created_at,
    updated_at: cfg.updated_at,
  }))
}
