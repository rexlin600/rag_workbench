/**
 * 向量数据库 Tab（数据与扩展 · 数据存储）：列表 + 启停/删除 + 编辑抽屉入口。
 * 集合数为轻量查询（useListVectorCollections size=1 取 total）。
 */
import { Pencil, Plus, Power, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  useDeleteVectorStore,
  useListVectorStores,
  useSetVectorStoreStatus,
} from '@/api/generated/model-management/model-management'
import { useListVectorCollections } from '@/api/generated/pipeline/pipeline'
import type { VectorStoreView } from '@/api/generated/model'
import { confirmDelete, OpLink, ToolbarSearch, RefreshButton } from '@/components/mgmt-bits'
import { ModelMgmtPager } from '@/features/model-management/components/ModelMgmtPager'
import { ModelMgmtPill } from '@/features/model-management/components/ModelMgmtPills'
import { ModelMgmtProviderIcon, ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { engineLabel } from '@/lib/terms'
import { vectorIndexLabel, vectorParamsToRecord, vectorUri } from './VectorDrawer'
import { refreshKbOptions, refreshVectorCollections } from '@/lib/kbCache'

function EnabledBadge({ on }: { on: boolean }) {
  return on ? (
    <span className="badge ok">
      <span className="dot" />
      启用中
    </span>
  ) : (
    <span className="badge neutral">已停用</span>
  )
}

export function VectorTab({
  onOpenDrawer,
}: {
  onOpenDrawer: (editing: VectorStoreView | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')
  const [type, setType] = useState('all')

  const list = useListVectorStores({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const del = useDeleteVectorStore()
  const setEnabled = useSetVectorStoreStatus()

  const types = useMemo(() => Array.from(new Set(rows.map((r) => r.provider))), [rows])
  const filtered = rows.filter((r) => {
    if (q && !`${r.vector_db_display_name} ${r.vector_db_name}`.toLowerCase().includes(q.toLowerCase())) return false
    if (type !== 'all' && r.provider !== type) return false
    return true
  })

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按实例名筛选" />
        <div style={{ width: 150 }}>
          <ProviderIconSelect
            ariaLabel="类型筛选"
            value={type}
            onValueChange={setType}
            options={[{ value: 'all', label: '全部类型', iconProvider: null }, ...types.map((t) => ({ value: t, label: engineLabel(t) }))]}
          />
        </div>
        <span className="spacer" />
        <RefreshButton queryKeys={['/api/v1/vector/stores']} />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          新建向量库
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>实例</th>
              <th>类型</th>
              <th className="num">集合</th>
              <th>索引</th>
              <th>角色</th>
              <th>状态</th>
              <th style={{ width: 190 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => (
              <VectorRow
                key={`${r.provider}/${r.vector_db_name}`}
                row={r}
                onEdit={() => onOpenDrawer(r)}
                onToggle={() =>
                  setEnabled.mutate(
                    { provider: r.provider, db: r.vector_db_name, data: { enabled: r.enable === false } },
                    {
                      onSuccess: () => {
                        void queryClient.invalidateQueries({ queryKey: ['/api/v1/vector/stores'] })
                        refreshKbOptions(queryClient)
                        refreshVectorCollections(queryClient)
                      },
                    },
                  )
                }
                onDelete={() => {
                  if (!confirmDelete(r.vector_db_display_name)) return
                  del.mutate(
                    { provider: r.provider, db: r.vector_db_name },
                    {
                      onSuccess: () => {
                        void queryClient.invalidateQueries({ queryKey: ['/api/v1/vector/stores'] })
                        refreshKbOptions(queryClient)
                        refreshVectorCollections(queryClient)
                      },
                    },
                  )
                }}
              />
            ))}
          </tbody>
        </table>
        {filtered.length === 0 ? (
          <div className="empty">
            <div className="e-ic">
              <Search className="ic" />
            </div>
            <div className="e-t">无匹配的向量库</div>
            <p>可调整筛选条件，或新建一个向量库配置。</p>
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

/** 向量库行（含集合数轻量查询 useListVectorCollections size=1 取 total）。 */
function VectorRow({
  row,
  onEdit,
  onToggle,
  onDelete,
}: {
  row: VectorStoreView
  onEdit: () => void
  onToggle: () => void
  onDelete: () => void
}) {
  const collections = useListVectorCollections(row.provider, row.vector_db_name, { page: 1, size: 1 })
  const count = collections.data?.data?.total
  const params = vectorParamsToRecord(row.parameters)
  const indexLabel = vectorIndexLabel(params)
  return (
    <tr>
      <td>
        <div className="cell-main">{row.vector_db_display_name}</div>
        <div className="cell-sub mono truncate" style={{ maxWidth: 230 }}>
          {vectorUri(row.parameters)}
        </div>
      </td>
      <td>
        <span className="row" style={{ gap: 6 }}>
          <ModelMgmtProviderIcon provider={row.provider} size="sm" />
          <ModelMgmtPill cls="violet" mono>
            {engineLabel(row.provider)}
          </ModelMgmtPill>
        </span>
      </td>
      <td className="num">{count != null ? count : '…'}</td>
      <td>
        {indexLabel ? <span className="badge neutral">{indexLabel}</span> : <span className="muted">—</span>}
      </td>
      <td>
        {params.role === 'primary' ? (
          <span className="badge ok">主</span>
        ) : params.role === 'backup' ? (
          <span className="badge neutral">备</span>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
      <td>
        <EnabledBadge on={row.enable !== false} />
      </td>
      <td>
        <div className="row wrap" style={{ gap: 8 }}>
          <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={onEdit} />
          <OpLink title={row.enable === false ? '启用' : '停用'} icon={<Power className="ic ic-sm" />} label={row.enable === false ? '启用' : '停用'} onClick={onToggle} />
          <OpLink danger title="删除" icon={<Trash2 className="ic ic-sm" />} label="删除" onClick={onDelete} />
        </div>
      </td>
    </tr>
  )
}
