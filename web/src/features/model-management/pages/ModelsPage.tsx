/**
 * ModelsPage — /models（配置中心 · 模型管理合并页）。
 * Nebula 布局：单页两段页签（模型配置 / 提示词模板），嵌入原有内容组件
 * （无页头受控形态）；凭据库已拆分为独立页 /credentials（配置中心首项，
 * R5 改造），旧路由 /models/credentials 重定向至独立页，/models?tab=credentials
 * 深链同样转发；旧路由 /models/configs/:kind、/models/prompts 重定向至本页。
 */
import { useState } from 'react'
import { Navigate, useSearchParams } from 'react-router'
import { useListEmbeddingConfigs, useListLlmConfigs, useListMediaModels, useListPrompts, useListRerankConfigs } from '@/api/generated/model-management/model-management'
import { cn } from '@/lib/utils'
import { ConfigsPage } from './ConfigsPage'
import { PromptsPage } from './PromptsPage'

type ModelsTab = 'configs' | 'prompts'

const TABS: Array<{ key: ModelsTab; label: string }> = [
  { key: 'configs', label: '模型配置' },
  { key: 'prompts', label: '提示词模板' },
]

const isTab = (v: string | null): v is ModelsTab => v === 'configs' || v === 'prompts'

export function Component() {
  const [params, setParams] = useSearchParams()
  const tabParam = params.get('tab')
  /* 凭据库 Tab 已拆独立页：旧深链原地转发（保持书签/收藏可用） */
  if (tabParam === 'credentials') return <Navigate to="/credentials" replace />
  const tab: ModelsTab = isTab(tabParam) ? tabParam : 'configs'

  const setTab = (next: ModelsTab) => {
    setParams((prev) => {
      const q = new URLSearchParams(prev)
      q.set('tab', next)
      return q
    }, { replace: true })
  }

  /* 页签计数（轻量 size=1 查询；模型配置为四类之和） */
  const llm = useListLlmConfigs({ page: 1, size: 1 }).data?.data?.total ?? 0
  const embed = useListEmbeddingConfigs({ page: 1, size: 1 }).data?.data?.total ?? 0
  const rerank = useListRerankConfigs({ page: 1, size: 1 }).data?.data?.total ?? 0
  const media = useListMediaModels({ page: 1, size: 1 }).data?.data?.total ?? 0
  const promptCount = useListPrompts({ page: 1, size: 1 }).data?.data?.total
  const counts: Record<ModelsTab, number | undefined> = {
    configs: llm + embed + rerank + media,
    prompts: promptCount,
  }

  const [configsKind, setConfigsKind] = useState<'llm' | 'embedding' | 'rerank' | 'media'>('llm')

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <h1>模型管理</h1>
            <p className="sub">模型配置 · 提示词模板；凭据统一在「凭据库」建档与绑定。</p>
          </div>
        </div>
      </header>

      <main className="content">
        {/* 一级分区页签独立成行；二级 Tab 与筛选项在各内容组件内按「二级 Tab → 筛选(左) / 动作(右)」分层 */}
        <div className="lvl1" role="tablist" aria-label="模型管理分区">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              className={cn(tab === t.key && 'on')}
              onClick={() => setTab(t.key)}
            >
              {t.label}
              <span className="cnt">{counts[t.key] ?? '—'}</span>
            </button>
          ))}
        </div>

        {tab === 'configs' ? (
          <ConfigsPage kind={configsKind} onKindChange={setConfigsKind} />
        ) : null}
        {tab === 'prompts' ? <PromptsPage /> : null}
      </main>
    </div>
  )
}
