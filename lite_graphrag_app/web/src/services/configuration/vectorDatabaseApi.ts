import platformApi from '../platformApi'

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
  const res = await platformApi.get<{ items: VectorDatabase[] }>('/api/v1/configuration/vector-databases')
  return res.items ?? []
}
