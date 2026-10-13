/**
 * E2E ①（续）问答停止：SSE 长流保持打开 → 停止按钮 → 「已停止」态。
 */
import { expect, test } from '@playwright/test'
import { fixtures, mockApi, pageOf, sseBody } from './helpers'

const session = { id: 7, title: '长问题', pinned: false, created_at: '', updated_at: '', message_count: 1 }

function chatRoutes() {
  return [
    { url: '/api/v1/qa/sessions', method: 'POST', json: session },
    { url: '/api/v1/qa/sessions', json: pageOf([session]) },
    { url: '/api/v1/qa/sessions/7', json: { ...session, message_count: 2, messages: [] } },
    { url: '/api/v1/qa/presets', json: [] },
    { url: '/api/v1/qa/config', json: { id: 1, name: '默认', knowledge_base: { provider: 'milvus', db: 'prod' } } },
    { url: '/api/v1/llm/configs', json: pageOf([fixtures.llmConfig()]) },
    { url: '/api/v1/vector/stores', json: pageOf([fixtures.vectorStore()]) },
    { url: /\/api\/v1\/vector\/stores\/.+\/collections/, json: pageOf([fixtures.collection()]) },
  ]
}

test('问答：生成中出现停止按钮，点击后进入停止态', async ({ page }) => {
  await mockApi(page, chatRoutes())
  // 字符串体一次性回放 progress + delta（无 done 帧 → 页面保持 streaming 态，停止按钮可见）
  await page.route('**/api/v1/qa/answers', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: sseBody([
        { event: 'progress', data: { stage: '向量检索', percent: 30 } },
        { event: 'delta', data: { text: '部分回答' } },
      ]),
    }),
  )

  await page.goto('/workbench/chat')
  await page.selectOption('[aria-label="知识库"]', { label: 'kb-demo · 混合 · 图谱' })
  await page.fill('#q-input', '长问题')
  await page.click('#q-send')

  await expect(page.locator('.msg.ai').first()).toContainText('部分回答', { timeout: 10_000 })
  // 生成中显示停止按钮（composer 右下 id=q-stop）
  const stop = page.locator('#q-stop')
  await expect(stop).toBeVisible()
  await stop.click()
  await expect(page.locator('.msg.ai').first()).toContainText('已停止')
})
