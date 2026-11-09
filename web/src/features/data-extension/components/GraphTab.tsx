/**
 * 图数据库 Tab（数据与扩展 · 数据存储）：列表 + 行内连通测试 + 编辑抽屉入口。
 * 引擎类型列经 engineLabel 展示官方产品名（当前仅 Neo4j）。
 */
import { Pencil, PlugZap, Plus, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useDeleteGraphStore,
  useListGraphStores,
  useTestGraphStoreConnection,
} from '@/api/generated/model-management/model-management'
import type { GraphStoreView } from '@/api/generated/model'
import { confirmDelete, OpLink, ToolbarSearch, RefreshButton } from '@/components/mgmt-bits'
import { ModelMgmtPager } from '@/features/model-management/components/ModelMgmtPager'
import { ModelMgmtConnBadge } from '@/features/model-management/components/ModelMgmtPills'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { engineLabel } from '@/lib/terms'
import { refreshKbOptions } from '@/lib/kbCache'

export function GraphTab({
  connState,
  setConn,
  onOpenDrawer,
}: {
  connState: (key: string) => 'ok' | 'err' | 'untested' | 'testing'
  setConn: React.Dispatch<React.SetStateAction<Record<string, 'ok' | 'err' | 'testing'>>>
  onOpenDrawer: (editing: GraphStoreView | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')

  const list = useListGraphStores({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const del = useDeleteGraphStore()
  const test = useTestGraphStoreConnection()

  const filtered = rows.filter((r) => !q || `${r.name} ${r.uri}`.toLowerCase().includes(q.toLowerCase()))

  const runTest = (row: GraphStoreView) => {
    const key = `graph:${row.id}`
    setConn((c) => ({ ...c, [key]: 'testing' }))
    test.mutate({ id: row.id }, {
      onSuccess: (resp) => {
        const result = resp.data
        setConn((c) => ({ ...c, [key]: result.ok ? 'ok' : 'err' }))
        if (!result.ok) toast.error(`连接测试失败：${result.message}`)
      },
      onError: () => setConn((c) => ({ ...c, [key]: 'err' })),
    })
  }

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按连接名筛选" />
        <span className="spacer" />
        <RefreshButton queryKeys={['/api/v1/graph-stores']} />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          新建图数据库连接
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>连接</th>
              <th>引擎</th>
              <th>地址</th>
              <th>数据库</th>
              <th>凭据</th>
              <th>角色</th>
              <th>状态</th>
              <th style={{ width: 240 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => (
              <tr key={r.id}>
                <td>
                  <div className="cell-main">{r.name}</div>
                  <div className="cell-sub">{r.is_default ? '默认' : '—'}</div>
                </td>
                <td>
                  <span className="badge neutral mono">{engineLabel(r.engine_type ?? 'neo4j')}</span>
                </td>
                <td className="mono">{r.uri}</td>
                <td className="mono">{r.database || '—'}</td>
                <td>{r.credential_id != null ? `#${r.credential_id}` : <span className="muted">—</span>}</td>
                <td>{r.is_default ? <span className="badge ok">主</span> : <span className="badge neutral">备</span>}</td>
                <td>
                  <ModelMgmtConnBadge status={connState(`graph:${r.id}`)} />
                </td>
                <td>
                  <div className="row wrap" style={{ gap: 8 }}>
                    <OpLink
                      title="连接测试"
                      icon={<PlugZap className="ic ic-sm" />}
                      label="测试"
                      disabled={connState(`graph:${r.id}`) === 'testing'}
                      onClick={() => runTest(r)}
                    />
                    <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={() => onOpenDrawer(r)} />
                    <OpLink
                      danger
                      title="删除"
                      icon={<Trash2 className="ic ic-sm" />}
                      label="删除"
                      onClick={() => {
                        if (!confirmDelete(r.name)) return
                        del.mutate({ id: r.id }, {
                          onSuccess: () => {
                            void queryClient.invalidateQueries({ queryKey: ['/api/v1/graph-stores'] })
                            refreshKbOptions(queryClient)
                          },
                        })
                      }}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {filtered.length === 0 ? (
          <div className="empty">
            <div className="e-ic">
              <Search className="ic" />
            </div>
            <div className="e-t">无图数据库连接</div>
            <p>可新建一个 Neo4j / Memgraph 连接用于图谱构建。</p>
          </div>
        ) : null}
      </div>
      <ModelMgmtPager
        total={total}
        page={page}
        size={size}
        onPageChange={setPage}
        onSizeChange={(s) => { setSize(s); setPage(1) }}
      />
    </section>
  )
}
