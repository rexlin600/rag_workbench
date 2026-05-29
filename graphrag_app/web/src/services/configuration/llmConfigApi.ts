import api from '../axios'

export interface LLMConfig {
  id: number
  provider: string
  provider_display_name: string
  model_name: string
  model_display_name: string
  model_type: string
  description: string | null
  base_url: string | null
  supports_streaming: boolean
  context_window: number | null
  max_output_tokens: number | null
  default_parameters: Record<string, unknown>
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export async function getLLMConfigs(): Promise<LLMConfig[]> {
  const res = await api.get<{ success: boolean; data: LLMConfig[] }>('/api/v1/llm-configs')
  return res.data ?? []
}
