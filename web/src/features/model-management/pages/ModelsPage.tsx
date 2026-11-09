/**
 * ModelsPage — /models（配置中心 · 模型管理页）。
 * Nebula 布局：页头 + 模型配置内容（四类模型 Tab 内嵌于 ConfigsPage）；
 * 提示词模板已拆分为独立页 /prompts（R6 改造，本页不再保留一级页签），
 * 凭据库亦为独立页 /credentials（配置中心首项，R5 改造）。
 * 旧深链 /models?tab=prompts 原地转发至 /prompts、?tab=credentials 转发至
 * /credentials（保持书签/收藏可用）；旧路由 /models/configs/:kind、/models/prompts
 * 在路由表重定向（见 router.tsx）。
 */
import { useState } from 'react'
import { Navigate, useSearchParams } from 'react-router'
import { ConfigsPage } from './ConfigsPage'

export function Component() {
  const [params] = useSearchParams()
  /* hooks 全部先于条件转发调用，保持渲染间 hooks 顺序稳定 */
  const [configsKind, setConfigsKind] = useState<'llm' | 'embedding' | 'rerank' | 'media'>('llm')

  /* 已拆分页的旧深链原地转发（保持书签/收藏可用） */
  const tabParam = params.get('tab')
  if (tabParam === 'credentials') return <Navigate to="/credentials" replace />
  if (tabParam === 'prompts') return <Navigate to="/prompts" replace />

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <h1>模型管理</h1>
            <p className="sub">大模型 / 嵌入 / 重排 / 媒体模型；凭据统一在「凭据库」建档与绑定，提示词模板见「提示词管理」。</p>
          </div>
        </div>
      </header>

      <main className="content">
        <ConfigsPage kind={configsKind} onKindChange={setConfigsKind} />
      </main>
    </div>
  )
}
