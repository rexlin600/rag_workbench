// Tab 与评测任务页同款下划线样式（tokens.css .tabs/.tab/.cnt）
/**
 * DataStoragesPage — /data/storages/:kind（kind ∈ vector·graph·file）。
 * 「数据与扩展 → 数据存储」：向量数据库 / 图数据库 / 文件存储 三 Tab，
 * 路由参数驱动切换；每 Tab 复用与模型配置页同源的 CRUD 表格 + 抽屉。
 */
import '@/features/model-management/model-mgmt.css'
import { useState } from 'react'
import {
  useListFileStorages,
  useListGraphStores,
  useListVectorStores,
} from '@/api/generated/model-management/model-management'
import { cn } from '@/lib/utils'
import type { FileStorageView, GraphStoreView, VectorStoreView } from '@/api/generated/model'
import { FileStorageDrawer } from '../components/FileStorageDrawer'
import { FileStorageTab } from '../components/FileStorageTab'
import { GraphStoreDrawer } from '../components/GraphStoreDrawer'
import { GraphTab } from '../components/GraphTab'
import { VectorDrawer } from '../components/VectorDrawer'
import { VectorTab } from '../components/VectorTab'

type PageKind = 'vector' | 'graph' | 'file'

const KIND_TABS: Array<{ kind: PageKind; label: string; create: string }> = [
  { kind: 'vector', label: '向量数据库', create: '新建向量库' },
  { kind: 'graph', label: '图数据库', create: '新建图数据库连接' },
  { kind: 'file', label: '文件存储', create: '新建存储实例' },
]

export function DataStoragesPage({ kind: kindProp = 'vector', onKindChange }: {
  kind?: PageKind
  onKindChange?: (kind: PageKind) => void
}) {
  const active = (KIND_TABS.some((t) => t.kind === kindProp) ? kindProp : 'vector') as PageKind

  /* Tab 计数（轻量 size=1 查询） */
  const vectorCount = useListVectorStores({ page: 1, size: 1 }).data?.data?.total
  const graphCount = useListGraphStores({ page: 1, size: 1 }).data?.data?.total
  const fileCount = useListFileStorages({ page: 1, size: 1 }).data?.data?.total
  const counts: Record<PageKind, number | undefined> = {
    vector: vectorCount,
    graph: graphCount,
    file: fileCount,
  }

  /* 连通测试结果（graph:id → ok/err；默认未测试）——图数据库 Tab 行内测试 */
  const [conn, setConn] = useState<Record<string, 'ok' | 'err' | 'testing'>>({})
  const connState = (key: string): 'ok' | 'err' | 'untested' | 'testing' => conn[key] ?? 'untested'

  /* 抽屉状态 */
  const [vectorDrawer, setVectorDrawer] = useState<{ editing: VectorStoreView | null } | null>(null)
  const [graphDrawer, setGraphDrawer] = useState<{ editing: GraphStoreView | null } | null>(null)
  const [fileDrawer, setFileDrawer] = useState<{ editing: FileStorageView | null } | null>(null)

  return (
    <>
        <div className="toolbar">
          <div className="tabs seg2" role="tablist" aria-label="按存储类型切换">
            {KIND_TABS.map((t) => (
              <button
                key={t.kind}
                type="button"
                role="tab"
                aria-selected={active === t.kind}
                className={cn('tab', active === t.kind && 'active')}
                onClick={() => onKindChange?.(t.kind)}
              >
                {t.label}
                <span className="cnt">{counts[t.kind] ?? '—'}</span>
              </button>
            ))}
          </div>
        </div>

        {active === 'vector' ? <VectorTab onOpenDrawer={(editing) => setVectorDrawer({ editing })} /> : null}
        {active === 'graph' ? (
          <GraphTab connState={connState} setConn={setConn} onOpenDrawer={(editing) => setGraphDrawer({ editing })} />
        ) : null}
        {active === 'file' ? <FileStorageTab onOpenDrawer={(editing) => setFileDrawer({ editing })} /> : null}

      <VectorDrawer
        open={!!vectorDrawer}
        editing={vectorDrawer?.editing ?? null}
        onClose={() => setVectorDrawer(null)}
      />
      <GraphStoreDrawer
        open={!!graphDrawer}
        editing={graphDrawer?.editing ?? null}
        onClose={() => setGraphDrawer(null)}
      />
      <FileStorageDrawer
        open={!!fileDrawer}
        editing={fileDrawer?.editing ?? null}
        onClose={() => setFileDrawer(null)}
      />
    </>
  )
}
