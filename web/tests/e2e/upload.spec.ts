/**
 * E2E ③ 知识库上传：upload route mock → 五步抽屉 → 创建任务 mock → JobTable 出现。
 */
import { expect, test } from '@playwright/test'
import { fixtures, mockApi, pageOf } from './helpers'

const doc = {
  id: 1,
  file_name: 'demo.pdf',
  file_type: 'pdf',
  size_bytes: 1024,
  page_count: 3,
  status: 'queued',
  chunk_count: 0,
  vector_count: 0,
  entity_count: 0,
  collection: 'kb-demo',
  created_at: '2026-10-13T00:00:00Z',
  library: { provider: 'milvus', db: 'prod', collection: 'kb-demo' },
}

test('知识库上传：五步抽屉提交 → 处理任务表出现 load 任务', async ({ page }) => {
  await mockApi(page, [
    { url: '/api/v1/vector/stores', json: pageOf([fixtures.vectorStore()]) },
    { url: /\/api\/v1\/vector\/stores\/.+\/collections/, json: pageOf([fixtures.collection()]) },
    // 库内文档（collection 名模式）
    { url: '/api/v1/pipeline/documents', json: pageOf([doc]) },
    // loaders / 分块策略 / 文件类型（稳定公共数据）
    { url: '/api/v1/loaders', json: pageOf([{ loader_code: 'pdf', display_name: 'PDF 解析器', class_path: 'x', enabled: true, parameters: [] }]) },
    { url: '/api/v1/chunk-strategies', json: pageOf([{ strategy_code: 'recursive', display_name: '递归分块', class_path: 'x', parameters: [] }]) },
    { url: '/api/v1/loaders/file-types', json: ['pdf', 'md', 'docx'] },
    // 任务表
    { url: '/api/v1/pipeline/jobs', json: pageOf([{
          id: 'job-12345678',
          job_type: 'load',
          label: 'demo.pdf',
          status: 'queued',
          progress: null,
          result: null,
          error: null,
          created_at: '2026-10-13T00:00:00Z',
          updated_at: '2026-10-13T00:00:00Z',
        }]) },
  ])

  await page.goto('/pipeline/libraries/kb-demo')
  await expect(page.locator('h1')).toHaveText('kb-demo', { timeout: 10_000 })
  await page.getByRole('button', { name: '上传文档' }).click()
  await expect(page.getByText('上传文档').first()).toBeVisible()

  // upload route mock：POST /pipeline/files/uploads → file_id + valid（须在选文件前注册）
  await page.route('**/api/v1/pipeline/files/uploads', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ file_id: 'file-abc', file_name: 'demo.pdf', file_type: 'pdf', size_bytes: 15, valid: true, reason: null }),
    }),
  )
  // ① 文件：直接向隐藏 input 注入文件
  await page.setInputFiles('input[type="file"]', {
    name: 'demo.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4 fake'),
  })
  await expect(page.getByText('demo.pdf').first()).toBeVisible({ timeout: 10_000 })

  // 提交任务（mutation mock）
  await page.route('**/api/v1/pipeline/jobs', (route) => {
    if (route.request().method() === 'POST') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ id: 'job-12345678', job_type: 'load', label: 'demo.pdf', status: 'queued', progress: null, result: null, error: null, created_at: '', updated_at: '' }),
      })
    }
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(pageOf([{ id: 'job-12345678', job_type: 'load', label: 'demo.pdf', status: 'queued', progress: null, result: null, error: null, created_at: '', updated_at: '' }])),
    })
  })

  await page.getByRole('button', { name: '开始处理' }).click()
  // 抽屉关闭 + 处理任务表出现 load 行
  await expect(page.getByText('已提交处理：demo.pdf')).toBeVisible({ timeout: 10_000 })
  await expect(page.getByText('处理任务')).toBeVisible()
  await expect(page.locator('table').first()).toContainText('demo.pdf')
})
