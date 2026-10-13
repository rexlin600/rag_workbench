/**
 * E2E ① 问答发送：route mock SSE 流式帧（progress → delta → done），
 * 断言用户/助手消息渲染。
 */
import { expect, test } from '@playwright/test'
import { fixtures, mockApi, pageOf, sseBody } from './helpers'

const session = { id: 7, title: '什么是 RAG', pinned: false, created_at: '', updated_at: '', message_count: 1 }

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

test('问答：发送消息 → SSE 流式渲染 → 完成', async ({ page }) => {
  await mockApi(page, chatRoutes())
  // SSE：POST /api/v1/qa/answers → text/event-stream（progress → delta → done）
  await page.route('**/api/v1/qa/answers', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: sseBody([
        { event: 'progress', data: { stage: '向量检索', percent: 40 } },
        { event: 'delta', data: { text: 'RAG 是' } },
        { event: 'delta', data: { text: '检索增强生成。' } },
        { event: 'done', data: { answer_id: 1, session_id: 7, citations: [] } },
      ]),
    }),
  )

  await page.goto('/workbench/chat')

  // 选知识库（composer 底部 select，发送前必选）
  await page.selectOption('[aria-label="知识库"]', { label: 'kb-demo · 混合 · 图谱' })
  await page.fill('#q-input', '什么是 RAG')
  await page.click('#q-send')

  // 用户消息渲染
  await expect(page.locator('.msg.user')).toContainText('什么是 RAG')
  // 流式助手消息：delta 文本聚合落位
  await expect(page.locator('.msg.ai').first()).toContainText('RAG 是检索增强生成。', { timeout: 10_000 })
})
