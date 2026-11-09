/**
 * E2E ② 新建 LLM 配置：厂商下拉（厂商管理表）→ 模型名手输 → 表单 → 提交 mutation mock → 列表出现新行。
 */
import { expect, test } from '@playwright/test'
import { fixtures, mockApi, pageOf } from './helpers'

test('新建 LLM 配置：厂商选择与模型手输 → 保存 → 列表出现新行', async ({ page }) => {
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
    // 厂商选项（厂商管理表）+ 各引擎类型目录
    { url: '/api/v1/models/providers/options', json: [fixtures.providerOption()] },
    { url: '/api/v1/vector/stores/types', json: [] },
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
  // CatalogPicker（ProviderCombobox 弹层下拉）：点开厂商触发器 → 选中 openai
  //（厂商选项 mock）；模型名按新口径手动输入
  await page.getByRole('button', { name: '模型厂商' }).click()
  // 图标首字母并入可访问名（"O OpenAI"），锚定避免命中「自定义（OpenAI兼容）」
  await page.getByRole('option', { name: /O\sOpenAI$/ }).click()
  await page.fill('input[placeholder="如 gpt-4o / qwen-plus / my-model-v1"]', 'gpt-4o-mini')
  await page.getByRole('button', { name: '测试并保存' }).click()

  // 保存成功 toast + 列表出现新行
  await expect(page.getByText('已创建：GPT-4o mini E2E')).toBeVisible({ timeout: 10_000 })
  await expect(page.locator('table').first()).toContainText('gpt-4o-mini')
})
