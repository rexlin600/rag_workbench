/**
 * 文件存储 Tab（数据与扩展 · 数据存储）：存储实例列表 + 启停/删除 + 编辑抽屉入口。
 * 内置本地磁盘实例不可停用或删除；同一存储类型可注册多个实例。
 */
import { Pencil, Plus, Power, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  useDeleteFileStorage,
  useListFileStorages,
  useSetFileStorageStatus,
} from '@/api/generated/model-management/model-management'
import type { FileStorageView } from '@/api/generated/model'
import { confirmDelete, EnabledBadge, OpLink, ToolbarSearch, RefreshButton } from '@/components/mgmt-bits'
import { ModelMgmtPager } from '@/features/model-management/components/ModelMgmtPager'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { engineLabel } from '@/lib/terms'
import { refreshKbOptions } from '@/lib/kbCache'

/** connection_config 中拼一个可读的连接摘要（endpoint/bucket/root_path 优先）。 */
function connSummary(config: Record<string, unknown> | undefined): string {
  if (!config) return ''
  for (const k of ['endpoint', 'root_path', 'region']) {
    const v = config[k]
    if (typeof v === 'string' && v) return v
  }
  const bucket = config.bucket
  const region = config.region
  if (typeof bucket === 'string' && bucket) return region ? `${bucket} (${region})` : String(bucket)
  return ''
}

/** 存储类型的内部标识只用于接口与筛选值，界面使用可读名称。 */
function storageTypeLabel(type: string): string {
  return engineLabel(type)
}

export function FileStorageTab({
  onOpenDrawer,
}: {
  onOpenDrawer: (editing: FileStorageView | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')
  const [type, setType] = useState('all')

  const list = useListFileStorages({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const del = useDeleteFileStorage()
  const setEnabled = useSetFileStorageStatus()

  const types = useMemo(() => Array.from(new Set(rows.map((r) => r.storage_type))), [rows])
  const filtered = rows.filter((r) => {
    if (q && !`${r.storage_name} ${r.display_name ?? ''}`.toLowerCase().includes(q.toLowerCase())) return false
    if (type !== 'all' && r.storage_type !== type) return false
    return true
  })

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按实例名筛选" />
        <div style={{ width: 150 }}>
          <ProviderIconSelect
            ariaLabel="存储类型筛选"
            value={type}
            onValueChange={setType}
            options={[
              { value: 'all', label: '全部类型', iconProvider: null, noValueHint: true },
              ...types.map((t) => ({ value: t, label: storageTypeLabel(t), noValueHint: true })),
            ]}
          />
        </div>
        <span className="spacer" />
        <RefreshButton queryKeys={['/api/v1/file-storages']} />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          新建存储实例
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>实例</th>
              <th>类型</th>
              <th>连接</th>
              <th>凭据</th>
              <th>状态</th>
              <th style={{ width: 190 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => (
              <tr key={r.id}>
                <td>
                  <div className="cell-main">
                    {r.display_name || r.storage_name}
                    {r.is_builtin ? <span className="badge neutral" style={{ marginLeft: 6 }}>内置</span> : null}
                  </div>
                  <div className="cell-sub mono truncate" style={{ maxWidth: 230 }}>{r.storage_name}</div>
                </td>
                <td>
                  <span className="badge neutral">{storageTypeLabel(r.storage_type)}</span>
                </td>
                <td className="mono truncate" style={{ maxWidth: 230 }}>
                  {connSummary(r.connection_config) || '—'}
                </td>
                <td>{r.credential_id != null ? `#${r.credential_id}` : <span className="muted">—</span>}</td>
                <td>
                  <EnabledBadge on={r.enabled !== false} />
                </td>
                <td>
                  <div className="row wrap" style={{ gap: 8 }}>
                    <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={() => onOpenDrawer(r)} />
                    {r.is_builtin ? null : (
                      <OpLink
                        title={r.enabled === false ? '启用' : '停用'}
                        icon={<Power className="ic ic-sm" />}
                        label={r.enabled === false ? '启用' : '停用'}
                        disabled={setEnabled.isPending}
                        onClick={() =>
                          setEnabled.mutate(
                            { id: r.id, data: { enabled: r.enabled === false } },
                            {
                              onSuccess: () => {
                                void queryClient.invalidateQueries({ queryKey: ['/api/v1/file-storages'] })
                                refreshKbOptions(queryClient)
                              },
                            },
                          )
                        }
                      />
                    )}
                    {r.is_builtin ? null : (
                      <OpLink
                        danger
                        title="删除"
                        icon={<Trash2 className="ic ic-sm" />}
                        label="删除"
                        onClick={() => {
                          if (!confirmDelete(r.storage_name)) return
                          del.mutate({ id: r.id }, {
                            onSuccess: () => {
                              void queryClient.invalidateQueries({ queryKey: ['/api/v1/file-storages'] })
                              refreshKbOptions(queryClient)
                            },
                          })
                        }}
                      />
                    )}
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
            <div className="e-t">无匹配的存储实例</div>
            <p>可调整筛选条件，或新建一个文件存储实例（同一类型可配多个）。</p>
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
