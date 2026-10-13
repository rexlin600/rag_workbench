/**
 * E2E ② 新建 LLM 配置：CatalogPicker mock 目录 → 表单 → 提交 mutation mock → 列表出现新行。
 */
import { expect, test } from '@playwright/test'
import { fixtures, mockApi, pageOf } from './helpers'

test('新建 LLM 配置：目录选择 → 保存 → 列表出现新行', async ({ page }) => {
  await mockApi(page, [
    // Tab 计数（size=1 轻查询）+ 列表
    { url: '/api/v1/llm/configs', json: ({ url }: { url: URL }) => {
        const size = Number(url.searchParams.get('size') ?? 20)
        const rows = [fixtures.llmConfig()]
        return size === 1 ? { items: [], total: rows.length, page: 1, size } : pageOf(rows)
      } },
    { url: '/api/v1/embedding/configs', json: pageOf([], 0, 1, 1) },
    { url: '/api/v1/rerank/configs', json: pageOf([], 0, 1, 1) },
    { url: '/api/v1/vector/stores', json: pageOf([], 0, 1, 1) },
    { url: '/api/v1/web-search/configs', json: pageOf([], 0, 1, 1) },
    { url: '/api/v1/graph-stores', json: pageOf([], 0, 1, 1) },
    // 目录（厂商 + 模型）
    { url: '/api/v1/models/providers', json: [fixtures.catalogProvider()] },
    { url: '/api/v1/vector/stores/types', json: [] },
    { url: '/api/v1/models', json: pageOf([{ id: 'openai/gpt-4o-mini', name: 'gpt-4o-mini', model_key: 'openai/gpt-4o-mini', provider: 'openai', mode: 'llm', source: 'litellm', cost: { input_per_1m: 2.5, output_per_1m: 10, cache_read_per_1m: 1.25 } }]) },
    // 凭据（保存前置校验必选）
    { url: '/api/v1/credentials', json: { items: [{ id: 5, name: 'OpenAI Key', provider: 'openai', credential_type: 'api_key', api_key_masked: 'sk-***', status: 'active', created_at: '' }], total: 1, page: 1, size: 100 } },
    { url: /\/api\/v1\/credentials\/\d+\/bindings/, json: { credential_id: 5, items: [] } },
  ])
  // 连接测试（保存前自动触发）+ 创建 mutation
  await page.route('**/api/v1/llm/configs', async (route) => {
    const req = route.request()
    if (req.method() === 'POST') {
      const body = req.postDataJSON()
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(fixtures.llmConfig({ model_display_name: body.model_display_name })) })
    }
    if (req.method() === 'GET') {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(pageOf([fixtures.llmConfig({ model_display_name: 'GPT-4o mini E2E' })])) })
    }
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(fixtures.llmConfig()) })
  })
  await page.route('**/connection-tests', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, latency_ms: 88, message: 'ok' }) }),
  )

  await page.goto('/models/configs/llm')
  await expect(page.locator('h1')).toContainText('模型', { timeout: 10_000 })
  await page.getByRole('button', { name: '新建大模型' }).click()

  // 抽屉表单
  await page.fill('input[placeholder="如：OpenAI 生产主力"]', 'GPT-4o mini E2E')
  // CatalogPicker：显式选中目录模型（mock 目录返回 openai/gpt-4o-mini）+ 选择凭据
  await page.selectOption('[aria-label="从目录选择大模型（仅展示模型名）"]', 'openai/gpt-4o-mini')
  await page.selectOption('[aria-label="凭据"]', { label: 'OpenAI Key' })
  await page.getByRole('button', { name: '测试并保存' }).click()

  // 保存成功 toast + 列表出现新行
  await expect(page.getByText('已创建：GPT-4o mini E2E')).toBeVisible({ timeout: 10_000 })
  await expect(page.locator('table').first()).toContainText('gpt-4o-mini')
})
