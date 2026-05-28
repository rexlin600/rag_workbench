import platformApi from '../platformApi'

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
  created_at: string
  updated_at: string
}

export async function getLLMConfigs(): Promise<LLMConfig[]> {
  const res = await platformApi.get<{ items: LLMConfig[] }>('/api/v1/configuration/llm-configs')
  return res.items ?? []
}
