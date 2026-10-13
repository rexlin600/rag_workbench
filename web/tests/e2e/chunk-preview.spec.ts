/**
 * E2E ④ 切块预览（策略对比）：previews mock → old/new diff 渲染。
 * 入口：知识库详情页（/pipeline/libraries/kb-demo）→ 文档详情「策略对比」按钮。
 */
import { expect, test } from '@playwright/test'
import { fixtures, mockApi, pageOf } from './helpers'

const doc = {
  id: 1,
  file_name: 'demo.pdf',
  file_type: 'pdf',
  size_bytes: 1024,
  page_count: 3,
  status: 'chunked',
  chunk_count: 12,
  vector_count: 12,
  entity_count: 3,
  collection: 'kb-demo',
  created_at: '2026-10-13T00:00:00Z',
  library: { provider: 'milvus', db: 'prod', collection: 'kb-demo' },
}

test('切块策略对比：previews mock → old/new diff 渲染', async ({ page }) => {
  await mockApi(page, [
    { url: '/api/v1/vector/stores', json: pageOf([fixtures.vectorStore()]) },
    { url: /\/api\/v1\/vector\/stores\/.+\/collections/, json: pageOf([fixtures.collection()]) },
    { url: '/api/v1/pipeline/documents', json: pageOf([doc]) },
    { url: '/api/v1/pipeline/jobs', json: pageOf([]) },
    // loaders / 分块策略（抽屉与预填）
    { url: '/api/v1/loaders', json: pageOf([{ loader_code: 'pdf', display_name: 'PDF 解析器', class_path: 'x', enabled: true, parameters: [] }]) },
    { url: '/api/v1/chunk-strategies', json: pageOf([{ strategy_code: 'recursive', display_name: '递归分块', class_path: 'x', parameters: [] }]) },
    { url: '/api/v1/loaders/file-types', json: ['pdf'] },
    { url: '/api/v1/llm/configs', json: pageOf([]) },
    { url: '/api/v1/vector/stores/types', json: [] },
    // 实体预览（图谱 tab）
    { url: /\/api\/v1\/graph\//, json: { entities: [], relations: [] } },
  ])
  // 策略对比预览（两次 POST /chunk/strategies/previews：old=overlap128 / new=默认）
  await page.route('**/api/v1/chunk/strategies/previews', async (route) => {
    const body = route.request().postDataJSON() as { chunk_strategy_params?: { overlap?: number } }
    const isNew = body?.chunk_strategy_params?.overlap !== 128
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        chunks: [isNew ? '完整句子的边界。' : '被截断的半句话，没有结尾'],
        total: isNew ? 6 : 12,
        warnings: [],
      }),
    })
  })

  // 直达 chunks 深链（策略对比按钮位于分块列表 toolbar）
  await page.goto('/pipeline/documents/1#tab=chunks')
  await expect(page.locator('h1')).toContainText('demo.pdf', { timeout: 10_000 })

  await page.getByRole('button', { name: '策略对比' }).click()
  await expect(page.getByText('策略对比预览')).toBeVisible()
  // old/new 两栏各自渲染预览文本 + 边界标注
  await expect(page.getByText('被截断的半句话，没有结尾')).toBeVisible({ timeout: 10_000 })
  await expect(page.getByText('完整句子的边界。')).toBeVisible()
  await expect(page.getByText(/块数 12 → 6/)).toBeVisible()
})
