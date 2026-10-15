/**
 * 网络搜索 Tab（数据与扩展 · 扩展引擎）：列表 + 启停/删除 + 编辑抽屉入口。
 */
import { Pencil, Plus, Power, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useDeleteWebSearchConfig,
  useListWebSearchConfigs,
  useUpdateWebSearchConfig,
} from '@/api/generated/model-management/model-management'
import type { WebSearchConfigView } from '@/api/generated/model'
import { confirmDelete, EnabledBadge, OpLink, ToolbarSearch } from '@/components/mgmt-bits'
import { ModelMgmtPager } from '@/features/model-management/components/ModelMgmtPager'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'

export function WebSearchTab({
  onOpenDrawer,
}: {
  onOpenDrawer: (editing: WebSearchConfigView | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')

  const list = useListWebSearchConfigs({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const del = useDeleteWebSearchConfig()
  const update = useUpdateWebSearchConfig()

  const filtered = rows.filter((r) => !q || `${r.config_name} ${r.provider}`.toLowerCase().includes(q.toLowerCase()))

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按服务名筛选" />
        <span className="spacer" />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          新建搜索配置
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>服务</th>
              <th>地区</th>
              <th className="num">每次条数</th>
              <th>语言</th>
              <th>状态</th>
              <th style={{ width: 210 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => {
              const langLabel = r.parameters?.language === 'zh' ? '中文' : r.parameters?.language === 'en' ? 'English' : '自动'
              return (
                <tr key={r.id}>
                  <td>
                    <div className="cell-main">{r.config_name}</div>
                    <div className="cell-sub mono truncate" style={{ maxWidth: 230 }}>
                      {r.credential_id != null ? `${r.provider} · 已绑定凭据 #${r.credential_id}` : r.provider}
                    </div>
                  </td>
                  <td>{String(r.parameters?.region ?? '全球')}</td>
                  <td className="num">{r.parameters?.count != null ? String(r.parameters.count) : '—'}</td>
                  <td>{langLabel}</td>
                  <td>
                    <EnabledBadge on={r.is_enabled !== false} />
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={() => onOpenDrawer(r)} />
                      <OpLink
                        title={r.is_enabled === false ? '启用' : '停用'}
                        icon={<Power className="ic ic-sm" />}
                        label={r.is_enabled === false ? '启用' : '停用'}
                        disabled={update.isPending}
                        onClick={() =>
                          update.mutate(
                            {
                              id: r.id,
                              data: {
                                provider: r.provider,
                                provider_display_name: r.provider_display_name,
                                config_name: r.config_name,
                                credential_id: r.credential_id ?? null,
                                base_url: r.base_url ?? null,
                                parameters: r.parameters ?? {},
                                is_enabled: r.is_enabled === false,
                                description: r.description ?? null,
                              },
                            },
                            {
                              onSuccess: () => {
                                toast.success(`已${r.is_enabled === false ? '启用' : '停用'}：${r.config_name}`)
                                void queryClient.invalidateQueries({ queryKey: ['/api/v1/web-search/configs'] })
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
                          if (!confirmDelete(r.config_name)) return
                          del.mutate({ id: r.id }, {
                            onSuccess: () => {
                              toast.success(`已删除：${r.config_name}`)
                              void queryClient.invalidateQueries({ queryKey: ['/api/v1/web-search/configs'] })
                            },
                          })
                        }}
                      />
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {filtered.length === 0 ? (
          <div className="empty">
            <div className="e-ic">
              <Search className="ic" />
            </div>
            <div className="e-t">无匹配的搜索配置</div>
            <p>可调整筛选条件，或新建一个搜索配置。</p>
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
