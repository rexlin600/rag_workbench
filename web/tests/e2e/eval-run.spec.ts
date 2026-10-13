/**
 * E2E ⑤ 新建评测：数据集 picker mock → 提交 → 13 列表出现 run 行。
 */
import { expect, test } from '@playwright/test'
import { fixtures, mockApi, pageOf } from './helpers'

const run = {
  id: 3,
  eval_set_id: 2,
  name: 'E2E-混合评测',
  llm_config_id: null,
  judge_llm_parameters: null,
  judge_prompt_template_id: null,
  collection_config: { provider: 'milvus', vector_db_name: 'prod', collection_name: 'kb-demo', embedding_provider: 'siliconflow', embedding_model: 'bge-m3', dimension: 1024 },
  sample_config: null,
  retrieval_snapshot: {},
  status: 'queued',
  priority: 0,
  total_items: 5,
  scored_items: 0,
  avg_faithfulness: null,
  avg_answer_relevancy: null,
  avg_context_precision: null,
  avg_context_recall: null,
  avg_ragas_score: null,
  p95_latency_ms: null,
  citation_coverage: null,
  qa_error_rate: null,
  eval_tokens_used: 0,
  error_message: null,
  started_at: null,
  finished_at: null,
  created_at: '2026-10-13T00:00:00Z',
  eval_set_name: 'E2E 数据集',
  retrieval_mode: 'hybrid',
  judge_model: null,
}

test('新建评测任务：选数据集 → 提交 → 列表出现 run 行', async ({ page }) => {
  let created = false
  await mockApi(page, [
    { url: '/api/v1/eval/sets', json: pageOf([{ id: 2, name: 'E2E 数据集', description: null, item_count: 5, created_at: '' }]) },
    { url: '/api/v1/qa/config', json: { id: 1, name: '默认', knowledge_base: { provider: 'milvus', db: 'prod' } } },
    { url: '/api/v1/llm/configs', json: pageOf([fixtures.llmConfig()]) },
    { url: /\/api\/v1\/vector\/stores\/.+\/collections/, json: pageOf([fixtures.collection()]) },
    {
      url: '/api/v1/eval/runs',
      json: ({ method }: { url: URL; method: string }) => (method === 'GET' ? pageOf(created ? [run] : [], created ? 1 : 0) : pageOf([], 0)),
    },
  ])
  await page.route('**/api/v1/eval/runs', async (route) => {
    const req = route.request()
    if (req.method() === 'POST') {
      created = true
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(run) })
    }
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(created ? pageOf([run], 1) : pageOf([], 0)) })
  })

  await page.goto('/eval/runs')
  await expect(page.getByRole('button', { name: '新建评测任务' })).toBeVisible({ timeout: 10_000 })
  await page.getByRole('button', { name: '新建评测任务' }).click()

  // 表单：运行名 + 数据集 picker（mock 目录）
  await page.fill('#ev-name', 'E2E-混合评测')
  await page.selectOption('#ev-ds', { label: 'E2E 数据集 · 5 条' })
  await page.getByRole('button', { name: '提交评测任务' }).click()

  await expect(page.getByText('已提交评测任务')).toBeVisible({ timeout: 10_000 })
  await expect(page.locator('table')).toContainText('E2E-混合评测')
})
