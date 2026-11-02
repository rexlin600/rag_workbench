/**
 * E2E ⑦ 数据与扩展 · 新建文件存储实例：类型目录 mock → 表单 → 提交 mutation mock
 * → 列表出现新行。覆盖「数据与扩展 → 数据存储 → 文件存储」新目录流。
 */
import { expect, test } from '@playwright/test'
import { mockApi, pageOf } from './helpers'

const fileStorageRow = (over: Record<string, unknown> = {}) => ({
  id: 9,
  storage_type: 'minio',
  storage_name: 'E2E 文档桶',
  display_name: 'E2E 文档桶',
  description: null,
  connection_config: { endpoint: 'http://127.0.0.1:19000', bucket: 'docs' },
  credential_id: null,
  is_builtin: false,
  enabled: true,
  created_at: null,
  updated_at: null,
  ...over,
})

test('新建文件存储实例：类型选择 → 保存 → 列表出现新行', async ({ page }) => {
  await mockApi(page, [
    // 三 Tab 计数（size=1 轻查询）+ 文件存储列表
    { url: '/api/v1/vector/stores', json: pageOf([], 0, 1, 1) },
    { url: '/api/v1/graph-stores', json: pageOf([], 0, 1, 1) },
    { url: '/api/v1/file-storages', json: ({ url }: { url: URL }) => {
        const size = Number(url.searchParams.get('size') ?? 20)
        return size === 1
          ? { items: [], total: 1, page: 1, size }
          : pageOf([fileStorageRow({ storage_name: '本地磁盘', storage_type: 'local', is_builtin: true })])
      } },
    // 类型目录（表单 schema 驱动；同页挂载的向量/图抽屉也需要各自的类型目录）
    { url: '/api/v1/vector/stores/types', json: [] },
    { url: '/api/v1/graph-stores/types', json: [] },
    { url: '/api/v1/file-storages/types', json: [
        { type: 'local', display_name: '本地磁盘', connection_fields: [] },
        { type: 'minio', display_name: 'MinIO', connection_fields: [
            { name: 'endpoint', type: 'string', required: true, default: 'http://127.0.0.1:19000' },
            { name: 'bucket', type: 'string', required: true },
            { name: 'access_key', type: 'string', required: false, sensitive: true },
            { name: 'secret_key', type: 'string', required: false, sensitive: true },
          ] },
      ] },
  ])
  // 创建 mutation（连接测试按钮不触发保存，无需 mock connection-tests）
  await page.route('**/api/v1/file-storages', async (route) => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON()
      return route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(fileStorageRow(body)) })
    }
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(pageOf([fileStorageRow()])) })
  })

  await page.goto('/data/storages/file')
  await expect(page.locator('h1')).toContainText('数据存储', { timeout: 10_000 })
  await page.getByRole('button', { name: '新建存储实例' }).click()

  // 抽屉表单：实例名 + 类型（弹层下拉）→ 敏感字段不出现在表单
  await page.fill('input[placeholder="如：生产文档桶 / 备份桶"]', 'E2E 文档桶')
  await page.getByRole('button', { name: '存储类型' }).click()
  await page.getByRole('option', { name: 'MinIO' }).click()
  await expect(page.getByText('「access_key」')).toBeVisible()
  await page.fill('input[placeholder="http://127.0.0.1:19000"]', 'http://127.0.0.1:19000')

  await page.getByRole('button', { name: '保存', exact: true }).click()

  // 保存成功 toast + 列表出现新行
  await expect(page.getByText('已创建：E2E 文档桶')).toBeVisible({ timeout: 10_000 })
  await expect(page.locator('table').first()).toContainText('E2E 文档桶')
})
