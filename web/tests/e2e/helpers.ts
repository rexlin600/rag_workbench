/**
 * E2E 公共件：/api/** 全量 route 拦截（fixture 驱动，脱离后端独立跑）+ SSE 流式帧工具。
 */
import type { Page, Route } from '@playwright/test'

type Json = Record<string, unknown>

/** 分页响应（统一错误体/分页契约 D1-D9 口径） */
export function pageOf(items: unknown[], total = items.length, page = 1, size = 100): Json {
  return { items, total, page, size }
}

/** 注册路由：精确前缀匹配 + JSON 回放。 */
export async function mockApi(
  page: Page,
  routes: Array<{ method?: string; url: string | RegExp; json: Json | unknown[] | ((req: { url: URL; method: string; body?: unknown }) => Json | unknown[]) }>,
) {
  const table = routes.map((r) => ({ ...r, method: r.method ?? 'GET' }))
  // 仅拦截后端 API（/api/v1/**）；不能拦 /src/api/** 源码模块（MIME 会变 JSON 导致页面崩）
  await page.route('**/api/v1/**', (route: Route) => {
    const req = route.request()
    const url = new URL(req.url())
    for (const r of table) {
      if (req.method() !== r.method) continue
      const pathname = url.pathname
      if (r.url instanceof RegExp ? r.url.test(pathname) : pathname === r.url) {
        const out = typeof r.json === 'function' ? r.json({ url, method: req.method(), body: req.postDataJSON() }) : r.json
        return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(out) })
      }
    }
    // 未匹配的 API 一律 200 空分页（避免页面查询报错噪声）
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(pageOf([])) })
  })
}

/** SSE 流式帧（progress* → delta* → usage? → done，J1 冻结口径）。 */
export function sseBody(frames: Array<{ event: string; data: unknown }>): string {
  return frames.map((f) => `event: ${f.event}\ndata: ${JSON.stringify(f.data)}\n\n`).join('')
}

/** 常用 fixture 组装。 */
export const fixtures = {
  llmConfig: (over: Partial<Json> = {}): Json => ({
    id: 11,
    provider: 'openai',
    provider_display_name: 'OpenAI',
    model_name: 'gpt-4o-mini',
    model_display_name: 'GPT-4o mini E2E',
    model_type: 'chat',
    description: null,
    base_url: 'https://api.openai.com/v1',
    supports_reasoning: false,
    supports_streaming: true,
    supports_vision: false,
    supports_function: false,
    context_window: 128000,
    max_input_tokens: 128000,
    max_output_tokens: 4096,
    default_parameters: {},
    is_enabled: true,
    credential_id: null,
    created_at: '2026-10-13T00:00:00Z',
    updated_at: '2026-10-13T00:00:00Z',
    ...over,
  }),
  providerOption: (over: Partial<Json> = {}): Json => ({
    value: 'openai',
    label: 'OpenAI',
    name_zh: null,
    name_en: 'OpenAI',
    base_url: 'https://api.openai.com/v1',
    website: '',
    icon_url: undefined,
    credential_test_supported: true,
    credential_test_requires_endpoint: false,
    credential_test_note: '',
    ...over,
  }),
  vectorStore: (over: Partial<Json> = {}): Json => ({
    id: 1,
    provider: 'milvus',
    provider_display_name: 'Milvus',
    vector_db_name: 'prod',
    vector_db_display_name: '生产向量库',
    description: null,
    is_local: true,
    parameters: [],
    enable: true,
    hybrid_support: 'native',
    credential_id: null,
    created_at: '2026-10-13T00:00:00Z',
    updated_at: '2026-10-13T00:00:00Z',
    ...over,
  }),
  collection: (over: Partial<Json> = {}): Json => ({
    id: 101,
    name: 'kb-demo',
    description: null,
    dimension: 1024,
    vector_type: 'FLOAT',
    metric_type: 'COSINE',
    schema_fields: [],
    embedding_provider: 'siliconflow',
    embedding_model: 'bge-m3',
    enable_hybrid_search: true,
    enable_parent_child: false,
    provider: 'milvus',
    db: 'prod',
    graph_built: true,
    created_at: '2026-10-13T00:00:00Z',
    ...over,
  }),
}
