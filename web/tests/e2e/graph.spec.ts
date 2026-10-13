/**
 * E2E ⑥ 图谱探索：subgraph mock → G6 容器渲染 + 实体搜索过滤定位。
 */
import { expect, test } from '@playwright/test'
import { mockApi, pageOf } from './helpers'

const entities = [
  { id: 'e1', name: '检索增强生成', type: '技术', aliases: ['RAG'], description: '一种结合检索与生成的架构', sources: [] },
  { id: 'e2', name: '向量数据库', type: '技术', aliases: [], description: '存储向量', sources: [] },
  { id: 'e3', name: 'Milvus', type: '产品', aliases: [], description: '开源向量数据库', sources: [] },
]
const relations = [
  { id: 'r1', type: '依赖', from_entity_id: 'e1', to_entity_id: 'e2', from_name: '检索增强生成', to_name: '向量数据库', confidence: 0.9 },
  { id: 'r2', type: '实例', from_entity_id: 'e2', to_entity_id: 'e3', from_name: '向量数据库', to_name: 'Milvus', confidence: 0.8 },
]

test('图谱探索：subgraph 渲染 + 实体搜索定位', async ({ page }) => {
  await mockApi(page, [
    { url: '/api/v1/graph/status', json: { collection: 'kb-demo', ready: true, document_count: 1, entity_count: 3, relation_count: 2 } },
    { url: '/api/v1/graph/vocabulary', json: [
        { id: 1, collection_name: 'kb-demo', kind: 'entity', label: '技术', description: null, origin: 'seed', enabled: true, status: 'active', display_config: { color: '#2563eb', shape: 'circle' } },
        { id: 2, collection_name: 'kb-demo', kind: 'entity', label: '产品', description: null, origin: 'seed', enabled: true, status: 'active', display_config: { color: '#16a34a', shape: 'circle' } },
        { id: 3, collection_name: 'kb-demo', kind: 'relation', label: '依赖', description: null, origin: 'seed', enabled: true, status: 'active' },
      ] },
    { url: '/api/v1/graph/subgraph', json: { entities, relations } },
    { url: '/api/v1/graph/entities', json: ({ url }: { url: URL }) => {
        const q = url.searchParams.get('q') ?? ''
        return pageOf(entities.filter((e) => e.name.includes(q)))
      } },
    { url: /\/api\/v1\/graph\/entities\/.+/, json: { ...entities[0], relations: [] } },
  ])

  await page.goto('/graph/explore?collection=kb-demo')

  // HUD 显示节点/边计数 + G6 容器渲染（role=img aria-label）
  await expect(page.getByText(/节点 3 · 边 2/)).toBeVisible({ timeout: 15_000 })
  const canvas = page.locator('[aria-label="知识图谱画布：以选中实体为中心的关系图"]')
  await expect(canvas).toBeVisible()

  // 实体搜索：输入关键词（mock 过滤）→ Enter → 定位成功 toast
  await page.fill('[aria-label="搜索实体 / 关系，按 Enter 定位"]', 'Milvus')
  await page.press('[aria-label="搜索实体 / 关系，按 Enter 定位"]', 'Enter')
  await expect(page.getByText('已定位：Milvus')).toBeVisible({ timeout: 10_000 })
})
