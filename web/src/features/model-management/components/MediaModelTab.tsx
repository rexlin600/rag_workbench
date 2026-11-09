/**
 * 媒体模型 Tab（模型配置第 4 个 Tab · /models/configs/media）。
 * ai_media_model_configs CRUD 表格：类别筛选（vision/asr）+ 新建/编辑抽屉；
 * 作为知识库直配媒体配置（图像/音频处理）的绑定目标。
 */
import { Pencil, Plus, Power, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  useDeleteMediaModel,
  useListMediaModels,
  useSetMediaModelStatus,
} from '@/api/generated/model-management/model-management'
import type { MediaModelView } from '@/api/generated/model'
import { confirmDelete, EnabledBadge, OpLink, RefreshButton, ToolbarSearch } from '@/components/mgmt-bits'
import { ModelMgmtPager } from '@/features/model-management/components/ModelMgmtPager'
import { ModelMgmtProviderIcon, ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { providerLabel } from '../lib/catalog'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { refreshKbOptions } from '@/lib/kbCache'
import { MediaModelDrawer } from './MediaModelDrawer'

const KIND_LABEL: Record<string, string> = { vision: '视觉理解', asr: '语音识别' }

export function MediaModelTab() {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')
  const [kindFilter, setKindFilter] = useState('all')
  const [drawer, setDrawer] = useState<{ open: boolean; editing: MediaModelView | null } | null>(null)

  const list = useListMediaModels({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const setEnabled = useSetMediaModelStatus()
  const del = useDeleteMediaModel()

  const filtered = rows.filter((r) => {
    if (q && !`${r.model_name} ${r.model_display_name}`.toLowerCase().includes(q.toLowerCase())) return false
    if (kindFilter !== 'all' && r.model_kind !== kindFilter) return false
    return true
  })

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按模型名筛选" />
        <div style={{ width: 150 }}>
          <ProviderIconSelect
            ariaLabel="模型类别筛选"
            value={kindFilter}
            onValueChange={(v) => { setKindFilter(v); setPage(1) }}
            options={[
              { value: 'all', label: '全部类别', iconProvider: null, noValueHint: true },
              { value: 'vision', label: '视觉理解', iconProvider: null, noValueHint: true },
              { value: 'asr', label: '语音识别', iconProvider: null, noValueHint: true },
            ]}
          />
        </div>
        <span className="spacer" />
        <RefreshButton queryKeys={['/api/v1/media-models']} />
        <button type="button" className="btn primary" onClick={() => setDrawer({ open: true, editing: null })}>
          <Plus className="ic ic-sm" />
          新建媒体模型
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>模型</th>
              <th>类别</th>
              <th>接入点</th>
              <th>凭据</th>
              <th>状态</th>
              <th style={{ width: 190 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r: MediaModelView) => (
              <tr key={r.id}>
                <td>
                  <div className="cell-main mono">{r.model_name}</div>
                  <div className="cell-sub">
                    <span className="row" style={{ gap: 5 }}>
                      <ModelMgmtProviderIcon provider={r.provider} displayName={r.provider_display_name} size="sm" />
                      {providerLabel(r.provider, r.provider_display_name)}
                    </span>
                  </div>
                </td>
                <td>{KIND_LABEL[r.model_kind] ?? r.model_kind}</td>
                <td className="mono" style={{ fontSize: 12 }}>{r.base_url || '—'}</td>
                <td>{r.credential_id != null ? `#${r.credential_id}` : <span style={{ color: 'var(--muted)' }}>未绑定</span>}</td>
                <td>
                  <EnabledBadge on={r.is_enabled !== false} />
                </td>
                <td>
                  <div className="row wrap" style={{ gap: 8 }}>
                    <OpLink
                      title="编辑"
                      icon={<Pencil className="ic ic-sm" />}
                      label="编辑"
                      onClick={() => setDrawer({ open: true, editing: r })}
                    />
                    <OpLink
                      title={r.is_enabled === false ? '启用' : '停用'}
                      icon={<Power className="ic ic-sm" />}
                      label={r.is_enabled === false ? '启用' : '停用'}
                      disabled={setEnabled.isPending}
                      onClick={() =>
                        setEnabled.mutate(
                          { configId: r.id, data: { enabled: r.is_enabled === false } },
                          {
                            onSuccess: () => {
                              void queryClient.invalidateQueries({ queryKey: ['/api/v1/media-models'] })
                              refreshKbOptions(queryClient)
                            },
                          },
                        )
                      }
                    />
                    <OpLink
                      danger
                      title="删除"
                      icon={<Trash2 className="ic ic-sm" />}
                      label="删除"
                      onClick={() => {
                        if (!confirmDelete(r.model_display_name)) return
                        del.mutate({ configId: r.id }, {
                          onSuccess: () => {
                            void queryClient.invalidateQueries({ queryKey: ['/api/v1/media-models'] })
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
            <div className="e-t">无媒体模型</div>
            <p>视觉（VLM）/ 语音（ASR）模型在知识库开启图像或音频处理时绑定；请先创建。</p>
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

      <MediaModelDrawer
        open={drawer?.open ?? false}
        editing={drawer?.editing ?? null}
        onClose={() => setDrawer(null)}
      />
    </section>
  )
}
