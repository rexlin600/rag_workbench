/**
 * ModelsPage — /models（配置中心 · 模型管理合并页）。
 * Nebula 布局：单页三段页签（凭据库 / 模型配置 / 提示词模板），嵌入原有
 * 三个内容组件（已改为无页头的受控形态）；旧路由 /models/credentials、
 * /models/configs/:kind、/models/prompts 重定向至本页并携带 ?tab= 参数。
 */
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { useListCredentials, useListEmbeddingConfigs, useListLlmConfigs, useListMediaModels, useListPrompts, useListRerankConfigs } from '@/api/generated/model-management/model-management'
import { cn } from '@/lib/utils'
import { ConfigsPage } from './ConfigsPage'
import { CredentialsPage } from './CredentialsPage'
import { PromptsPage } from './PromptsPage'

type ModelsTab = 'credentials' | 'configs' | 'prompts'

const TABS: Array<{ key: ModelsTab; label: string }> = [
  { key: 'configs', label: '模型配置' },
  { key: 'prompts', label: '提示词模板' },
  { key: 'credentials', label: '凭据库' },
]

const isTab = (v: string | null): v is ModelsTab =>
  v === 'credentials' || v === 'configs' || v === 'prompts'

export function Component() {
  const [params, setParams] = useSearchParams()
  const tabParam = params.get('tab')
  const tab: ModelsTab = isTab(tabParam) ? tabParam : 'configs'

  const setTab = (next: ModelsTab) => {
    setParams((prev) => {
      const q = new URLSearchParams(prev)
      q.set('tab', next)
      return q
    }, { replace: true })
  }

  /* 页签计数（轻量 size=1 查询；模型配置为四类之和） */
  const credCount = useListCredentials({ page: 1, size: 1 }).data?.data?.total
  const llm = useListLlmConfigs({ page: 1, size: 1 }).data?.data?.total ?? 0
  const embed = useListEmbeddingConfigs({ page: 1, size: 1 }).data?.data?.total ?? 0
  const rerank = useListRerankConfigs({ page: 1, size: 1 }).data?.data?.total ?? 0
  const media = useListMediaModels({ page: 1, size: 1 }).data?.data?.total ?? 0
  const promptCount = useListPrompts({ page: 1, size: 1 }).data?.data?.total
  const counts: Record<ModelsTab, number | undefined> = {
    credentials: credCount,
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
            <p className="sub">凭据 · 模型配置 · 提示词模板，统一在配置中心管理。</p>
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

        {tab === 'credentials' ? <CredentialsPage /> : null}
        {tab === 'configs' ? (
          <ConfigsPage kind={configsKind} onKindChange={setConfigsKind} />
        ) : null}
        {tab === 'prompts' ? <PromptsPage /> : null}
      </main>
    </div>
  )
}
