/**
 * Web Search 配置 API
 */
import api from '../axios'

export interface WebSearchConfigItem {
  id: number
  provider: string
  provider_display_name: string
  config_name: string
  api_key_env: string
  base_url?: string | null
  parameters: Record<string, unknown>
  is_enabled: boolean
  description?: string | null
  created_at?: string
  updated_at?: string
}

export async function fetchWebSearchConfigs(provider?: string): Promise<WebSearchConfigItem[]> {
  const params = provider ? { provider } : {}
  const res = await api.get<{ data: WebSearchConfigItem[] }>('/api/v1/web-search-configs', { params })
  return res?.data ?? []
}
