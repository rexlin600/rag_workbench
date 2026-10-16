// Tab 与评测任务页同款下划线样式（tokens.css .tabs/.tab/.cnt）
/**
 * ConfigsPage — /models/configs/:kind（kind ∈ llm·embedding·rerank）。
 * 「模型管理 → 模型配置」：三类模型 Tab 一页切换（路由参数驱动），每 Tab CRUD 表格 +
 * 新建/编辑抽屉；厂商/模型目录为同步数据（sync_* 表），不在页面暴露同步台账。
 * 连通测试不在列表暴露（无测试按钮/连通状态列）；模型以 is_enabled 启停，
 * LLM 禁用被业务引用时后端 409 → 弹窗列出占用位置（ModelMgmtRefsDialog）。
 * 向量库 / 图数据库 / 文件存储 / 解析引擎 / 网络搜索已迁移至「数据与扩展」
 * （/data/storages/:kind · /data/engines/:kind，旧路由 301 兼容跳转）。
 */
import '@/features/model-management/model-mgmt.css'
import { Pencil, Plus, Power, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useDeleteEmbeddingConfig,
  useDeleteLlmConfig,
  useDeleteRerankConfig,
  useListEmbeddingConfigs,
  useListLlmConfigs,
  useListMediaModels,
  useListRerankConfigs,
  useSetEmbeddingConfigStatus,
  useSetLlmConfigStatus,
  useSetRerankConfigStatus,
  listModels,
  getListModelsQueryKey,
} from '@/api/generated/model-management/model-management'
import { useStableQuery } from '@/hooks/useStableQuery'
import { cn } from '@/lib/utils'
import { confirmDelete, EnabledBadge, OpLink, ToolbarSearch } from '@/components/mgmt-bits'
import type {
  EmbeddingConfigView,
  LLMConfigView,
  RerankConfigView,
} from '@/api/generated/model'
import { formatPricePerMillion } from '@/lib/format'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { formatTokenCount, matchCatalogModel, providerLabel } from '../lib/catalog'
import {
  ModelMgmtModelConfigDrawer,
  embeddingRowToInitial,
  llmRowToInitial,
  rerankRowToInitial,
  type ModelConfigInitial,
  type ModelConfigKind,
} from '../components/ModelMgmtModelConfigDrawer'
import { ModelMgmtCapabilityPills } from '../components/ModelMgmtPills'
import { ModelMgmtRefsDialog, extractModelReferences, type ModelReferenceItem } from '../components/ModelMgmtRefsDialog'
import { ModelMgmtPager } from '../components/ModelMgmtPager'
import { ModelMgmtProviderIcon, ProviderIconSelect } from '../components/ModelMgmtProviderIcon'
import { MediaModelTab } from '../components/MediaModelTab'

type PageKind = 'llm' | 'embedding' | 'rerank' | 'media'

const KIND_TABS: Array<{ kind: PageKind; label: string; create: string }> = [
  { kind: 'llm', label: '大模型', create: '新建大模型' },
  { kind: 'embedding', label: '嵌入模型', create: '新建嵌入模型' },
  { kind: 'rerank', label: '重排序模型', create: '新建重排模型' },
  { kind: 'media', label: '媒体模型', create: '新建媒体模型' },
]

export function Component() {
  const { kind } = useParams()
  const navigate = useNavigate()
  const active = (KIND_TABS.some((t) => t.kind === kind) ? kind : 'llm') as PageKind

  /* Tab 计数（轻量 size=1 查询） */
  const llmCount = useListLlmConfigs({ page: 1, size: 1 }).data?.data?.total
  const embedCount = useListEmbeddingConfigs({ page: 1, size: 1 }).data?.data?.total
  const rerankCount = useListRerankConfigs({ page: 1, size: 1 }).data?.data?.total
  const mediaCount = useListMediaModels({ page: 1, size: 1 }).data?.data?.total
  const counts: Record<PageKind, number | undefined> = {
    llm: llmCount,
    embedding: embedCount,
    rerank: rerankCount,
    media: mediaCount,
  }

  /* 目录索引（LLM/嵌入/重排 表格价格列 + 行详情快照兜底匹配）——目录快照为稳定公共数据，
     走 localStorage SWR；size=100 服务端单页上限，分页拉全量改为按需游标（价格列兜底匹配即可）。 */
  const catalogQ = useStableQuery(
    getListModelsQueryKey({ page: 1, size: 100 }),
    ({ signal }) => listModels({ page: 1, size: 100 }, { signal }),
  )
  const catalogModels = catalogQ.data?.data?.items ?? []

  /* 抽屉状态 */
  const [modelDrawer, setModelDrawer] = useState<{ kind: ModelConfigKind; initial: ModelConfigInitial | null } | null>(null)

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>模型管理</span>
              <span>/</span>模型配置
            </div>
            <h1>模型配置</h1>
          </div>
        </div>
      </header>

      <main className="content">
        {/* Tab 与评测任务页同款：tokens.css 原生 .tabs/.tab/.cnt（主色下划线 -1px
            贴合底线、计数徽标统一灰底）；路由参数驱动 value */}
        <div className="toolbar">
          <div className="tabs" role="tablist" aria-label="按模型类型切换">
            {KIND_TABS.map((t) => (
              <button
                key={t.kind}
                type="button"
                role="tab"
                aria-selected={active === t.kind}
                className={cn('tab', active === t.kind && 'active')}
                onClick={() => navigate(`/models/configs/${t.kind}`)}
              >
                {t.label}
                <span className="cnt">{counts[t.kind] ?? '—'}</span>
              </button>
            ))}
          </div>
        </div>

        {active === 'llm' ? (
          <LlmTab
            catalogModels={catalogModels}
            onOpenDrawer={(initial) => setModelDrawer({ kind: 'llm', initial })}
          />
        ) : null}
        {active === 'embedding' ? (
          <EmbeddingTab
            catalogModels={catalogModels}
            onOpenDrawer={(initial) => setModelDrawer({ kind: 'embedding', initial })}
          />
        ) : null}
        {active === 'rerank' ? (
          <RerankTab
            catalogModels={catalogModels}
            onOpenDrawer={(initial) => setModelDrawer({ kind: 'rerank', initial })}
          />
        ) : null}
        {active === 'media' ? <MediaModelTab /> : null}
      </main>

      <ModelMgmtModelConfigDrawer
        open={!!modelDrawer}
        kind={modelDrawer?.kind ?? 'llm'}
        initial={modelDrawer?.initial ?? null}
        catalogModels={catalogModels}
        onClose={() => setModelDrawer(null)}
      />
    </div>
  )
}

/* ================= 大模型 Tab ================= */

function LlmTab({
  catalogModels,
  onOpenDrawer,
}: {
  catalogModels: import('@/api/generated/model').CatalogModel[]
  onOpenDrawer: (initial: ModelConfigInitial | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')
  const [vendor, setVendor] = useState('all')
  const [status, setStatus] = useState('all')
  /* 禁用被引用模型被 409 拦截 → 弹窗列出占用位置 */
  const [blocked, setBlocked] = useState<{ name: string; refs: ModelReferenceItem[] } | null>(null)

  const list = useListLlmConfigs({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const setEnabled = useSetLlmConfigStatus()
  const del = useDeleteLlmConfig()

  const vendors = useMemo(() => Array.from(new Set(rows.map((r) => r.provider))), [rows])
  const filtered = rows.filter((r) => {
    if (q && !`${r.model_name} ${r.model_display_name}`.toLowerCase().includes(q.toLowerCase())) return false
    if (vendor !== 'all' && r.provider !== vendor) return false
    if (status === 'on' && r.is_enabled === false) return false
    if (status === 'off' && r.is_enabled !== false) return false
    return true
  })

  const toggle = (row: LLMConfigView) => {
    const enabling = row.is_enabled === false
    setEnabled.mutate(
      { id: row.id, data: { enabled: enabling } },
      {
        onSuccess: () => {
          toast.success(`已${enabling ? '启用' : '停用'}：${row.model_display_name}`)
          void queryClient.invalidateQueries({ queryKey: ['/api/v1/llm/configs'] })
        },
        onError: (err) => {
          const refs = extractModelReferences(err)
          if (refs.length) setBlocked({ name: row.model_display_name, refs })
        },
      },
    )
  }

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按模型名筛选" />
        <div style={{ width: 225 }}>
          <ProviderIconSelect
            ariaLabel="厂商筛选"
            value={vendor}
            onValueChange={setVendor}
            options={[{ value: 'all', label: '全部厂商', iconProvider: null }, ...vendors.map((v) => ({ value: v, label: providerLabel(v) }))]}
          />
        </div>
        <select className="select" style={{ width: 130 }} aria-label="状态筛选" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="all">全部状态</option>
          <option value="on">启用中</option>
          <option value="off">已停用</option>
        </select>
        <span className="spacer" />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          新建大模型
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>模型</th>
              <th>特性</th>
              <th className="num">最大输入</th>
              <th className="num">最大输出</th>
              <th className="num">输入价</th>
              <th className="num">输出价</th>
              <th>状态</th>
              <th style={{ width: 190 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => {
              const catalog = matchCatalogModel(catalogModels, r.provider, r.model_name)
              const inputPer1m = catalog?.cost?.input_per_1m ?? null
              const outputPer1m = catalog?.cost?.output_per_1m ?? null
              return (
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
                  <td>
                    <ModelMgmtCapabilityPills
                      vision={!!r.supports_vision}
                      reasoning={!!r.supports_reasoning}
                      json={!!(r.provider_extra as Record<string, unknown> | undefined)?.supports_json_output}
                      func={!!r.supports_function}
                    />
                  </td>
                  <td className="num nowrap">{formatTokenCount(r.max_input_tokens ?? r.context_window ?? null)}</td>
                  <td className="num nowrap">{formatTokenCount(r.max_output_tokens ?? null)}</td>
                  <td className="num">{formatPricePerMillion(inputPer1m, catalog?.cost?.currency)}</td>
                  <td className="num">{formatPricePerMillion(outputPer1m, catalog?.cost?.currency)}</td>
                  <td>
                    <EnabledBadge on={r.is_enabled !== false} />
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={() => onOpenDrawer(llmRowToInitial(r))} />
                      <OpLink
                        title={r.is_enabled === false ? '启用' : '停用'}
                        icon={<Power className="ic ic-sm" />}
                        label={r.is_enabled === false ? '启用' : '停用'}
                        disabled={setEnabled.isPending}
                        onClick={() => toggle(r)}
                      />
                      <OpLink
                        danger
                        title="删除"
                        icon={<Trash2 className="ic ic-sm" />}
                        label="删除"
                        onClick={() => {
                          if (!confirmDelete(r.model_display_name)) return
                          del.mutate({ id: r.id }, {
                            onSuccess: () => {
                              toast.success(`已删除：${r.model_display_name}`)
                              void queryClient.invalidateQueries({ queryKey: ['/api/v1/llm/configs'] })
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
            <div className="e-t">无匹配的模型配置</div>
            <p>可调整筛选条件，或新建一个大模型配置。</p>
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

      <ModelMgmtRefsDialog
        open={!!blocked}
        onClose={() => setBlocked(null)}
        title={blocked?.name ?? ''}
        references={blocked?.refs ?? []}
      />
    </section>
  )
}

/* ================= 嵌入模型 Tab ================= */

function EmbeddingTab({
  catalogModels,
  onOpenDrawer,
}: {
  catalogModels: import('@/api/generated/model').CatalogModel[]
  onOpenDrawer: (initial: ModelConfigInitial | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')
  const [vendor, setVendor] = useState('all')

  const list = useListEmbeddingConfigs({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const setEnabled = useSetEmbeddingConfigStatus()
  const del = useDeleteEmbeddingConfig()

  const vendors = useMemo(() => Array.from(new Set(rows.map((r) => r.provider))), [rows])
  const filtered = rows.filter((r) => {
    if (q && !`${r.model_name} ${r.model_display_name}`.toLowerCase().includes(q.toLowerCase())) return false
    if (vendor !== 'all' && r.provider !== vendor) return false
    return true
  })

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按模型名筛选" />
        <div style={{ width: 225 }}>
          <ProviderIconSelect
            ariaLabel="厂商筛选"
            value={vendor}
            onValueChange={setVendor}
            options={[{ value: 'all', label: '全部厂商', iconProvider: null }, ...vendors.map((v) => ({ value: v, label: providerLabel(v) }))]}
          />
        </div>
        <span className="spacer" />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          新建嵌入模型
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>模型</th>
              <th className="num">维度</th>
              <th className="num">最大输入</th>
              <th className="num">输入价</th>
              <th>状态</th>
              <th style={{ width: 190 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r: EmbeddingConfigView) => {
              const catalog = matchCatalogModel(catalogModels, r.provider, r.model_name)
              const inputPer1m = catalog?.cost?.input_per_1m ?? null
              return (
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
                  <td className="num">{r.dimensions?.length ? [...r.dimensions].sort((a, b) => b - a).join(' / ') : '—'}</td>
                  <td className="num nowrap">{formatTokenCount(r.max_input_length ?? null)}</td>
                  <td className="num">{formatPricePerMillion(inputPer1m, catalog?.cost?.currency)}</td>
                  <td>
                    <EnabledBadge on={r.is_enabled !== false} />
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={() => onOpenDrawer(embeddingRowToInitial(r))} />
                      <OpLink
                        title={r.is_enabled === false ? '启用' : '停用'}
                        icon={<Power className="ic ic-sm" />}
                        label={r.is_enabled === false ? '启用' : '停用'}
                        disabled={setEnabled.isPending}
                        onClick={() =>
                          setEnabled.mutate(
                            { id: r.id, data: { enabled: r.is_enabled === false } },
                            {
                              onSuccess: () => {
                                toast.success(`已${r.is_enabled === false ? '启用' : '停用'}：${r.model_display_name}`)
                                void queryClient.invalidateQueries({ queryKey: ['/api/v1/embedding/configs'] })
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
                          del.mutate({ id: r.id }, {
                            onSuccess: () => {
                              toast.success(`已删除：${r.model_display_name}`)
                              void queryClient.invalidateQueries({ queryKey: ['/api/v1/embedding/configs'] })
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
            <div className="e-t">无匹配的嵌入模型</div>
            <p>可调整筛选条件，或新建一个嵌入模型配置。</p>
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

/* ================= 重排序模型 Tab ================= */

function RerankTab({
  catalogModels,
  onOpenDrawer,
}: {
  catalogModels: import('@/api/generated/model').CatalogModel[]
  onOpenDrawer: (initial: ModelConfigInitial | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [q, setQ] = useState('')

  const list = useListRerankConfigs({ page, size })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const setEnabled = useSetRerankConfigStatus()
  const del = useDeleteRerankConfig()

  const filtered = rows.filter((r) => !q || `${r.model_name} ${r.model_display_name}`.toLowerCase().includes(q.toLowerCase()))

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按模型名筛选" />
        <span className="spacer" />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          新建重排模型
        </button>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>模型</th>
              <th className="num">默认 top_n</th>
              <th className="num">输入价</th>
              <th className="num">最大输入</th>
              <th>状态</th>
              <th style={{ width: 190 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r: RerankConfigView) => {
              const catalog = matchCatalogModel(catalogModels, r.provider, r.model_name)
              const inputPer1m = catalog?.cost?.input_per_1m ?? null
              return (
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
                  <td className="num">{r.parameters?.top_n != null ? String(r.parameters.top_n) : '—'}</td>
                  <td className="num">{formatPricePerMillion(inputPer1m, catalog?.cost?.currency)}</td>
                  <td className="num nowrap">—</td>
                  <td>
                    <EnabledBadge on={r.is_enabled !== false} />
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={() => onOpenDrawer(rerankRowToInitial(r))} />
                      <OpLink
                        title={r.is_enabled === false ? '启用' : '停用'}
                        icon={<Power className="ic ic-sm" />}
                        label={r.is_enabled === false ? '启用' : '停用'}
                        disabled={setEnabled.isPending}
                        onClick={() =>
                          setEnabled.mutate(
                            { id: r.id, data: { enabled: r.is_enabled === false } },
                            {
                              onSuccess: () => {
                                toast.success(`已${r.is_enabled === false ? '启用' : '停用'}：${r.model_display_name}`)
                                void queryClient.invalidateQueries({ queryKey: ['/api/v1/rerank/configs'] })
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
                          del.mutate({ id: r.id }, {
                            onSuccess: () => {
                              toast.success(`已删除：${r.model_display_name}`)
                              void queryClient.invalidateQueries({ queryKey: ['/api/v1/rerank/configs'] })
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
            <div className="e-t">无匹配的重排模型</div>
            <p>可调整筛选条件，或新建一个重排模型配置。</p>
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
