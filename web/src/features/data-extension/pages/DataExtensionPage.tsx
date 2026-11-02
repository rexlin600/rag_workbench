/**
 * DataExtensionPage — /data（配置中心 · 数据与扩展合并页）。
 * Nebula 布局：单页两段页签（数据存储 / 扩展引擎），嵌入原有两个内容组件
 * （各自再带子页签：向量/图/文件 与 解析/网络搜索）；旧路由 /data/storages/:kind、
 * /data/engines/:kind 重定向至本页并携带 ?tab=&kind= 参数。
 */
import { useSearchParams } from 'react-router'
import { useListFileStorages, useListGraphStores, useListParsingEngines, useListVectorStores, useListWebSearchConfigs } from '@/api/generated/model-management/model-management'
import { cn } from '@/lib/utils'
import { DataStoragesPage } from './DataStoragesPage'
import { ExtensionEnginesPage } from './ExtensionEnginesPage'

type DataTab = 'storages' | 'engines'

const TABS: Array<{ key: DataTab; label: string }> = [
  { key: 'storages', label: '数据存储' },
  { key: 'engines', label: '扩展引擎' },
]

const isTab = (v: string | null): v is DataTab => v === 'storages' || v === 'engines'

export function Component() {
  const [params, setParams] = useSearchParams()
  const tabParam = params.get('tab')
  const tab: DataTab = isTab(tabParam) ? tabParam : 'storages'
  const kindParam = params.get('kind') ?? undefined

  const setTab = (next: DataTab) => {
    setParams((prev) => {
      const q = new URLSearchParams(prev)
      q.set('tab', next)
      return q
    }, { replace: true })
  }

  const setKind = (kind: string) => {
    setParams((prev) => {
      const q = new URLSearchParams(prev)
      q.set('kind', kind)
      return q
    }, { replace: true })
  }

  /* 页签计数（轻量 size=1 查询） */
  const vectorCount = useListVectorStores({ page: 1, size: 1 }).data?.data?.total
  const graphCount = useListGraphStores({ page: 1, size: 1 }).data?.data?.total
  const fileCount = useListFileStorages({ page: 1, size: 1 }).data?.data?.total
  const parseCount = useListParsingEngines({ page: 1, size: 1 }).data?.data?.total
  const webCount = useListWebSearchConfigs({ page: 1, size: 1 }).data?.data?.total
  const counts: Record<DataTab, number | undefined> = {
    storages: (vectorCount ?? 0) + (graphCount ?? 0) + (fileCount ?? 0),
    engines: (parseCount ?? 0) + (webCount ?? 0),
  }

  /* 子页签以 URL kind 为单一事实源（浏览器前进后退可用）；不在白名单时回落默认 */
  const storagesKind = kindParam === 'graph' || kindParam === 'file' ? kindParam : 'vector'
  const enginesKind = kindParam === 'web-search' ? kindParam : 'parsing'

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <h1>数据与扩展</h1>
            <p className="sub">向量库 / 图数据库 / 文件存储 / 解析引擎 / 网络搜索，统一连接管理。</p>
          </div>
        </div>
      </header>

      <main className="content">
        {/* 一级分区页签独立成行；二级 Tab 与筛选项在各内容组件内分层 */}
        <div className="lvl1" role="tablist" aria-label="数据与扩展分区">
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

        {tab === 'storages' ? (
          <DataStoragesPage kind={storagesKind} onKindChange={setKind} />
        ) : null}
        {tab === 'engines' ? (
          <ExtensionEnginesPage kind={enginesKind} onKindChange={setKind} />
        ) : null}
      </main>
    </div>
  )
}
