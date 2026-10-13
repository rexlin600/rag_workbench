// R2-D: Tab 轮子已迁移 shadcn 标准件
/**
 * ConfigsPage — /models/configs/:kind（kind ∈ llm·embedding·rerank·vector·web-search·graph）。
 * 原型 model-configs.html：六类 Tab 一页切换（路由参数驱动），每 Tab CRUD 表格 +
 * 新建/编辑抽屉；厂商/模型目录为同步数据（sync_* 表），不在页面暴露同步台账。
 */
import '@/features/model-management/model-mgmt.css'
import { Eye, Pencil, PlugZap, Plus, Power, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useDeleteEmbeddingConfig,
  useDeleteLlmConfig,
  useDeleteRerankConfig,
  useDeleteVectorStore,
  useDeleteGraphStore,
  useDeleteWebSearchConfig,
  useListEmbeddingConfigs,
  useListGraphStores,
  useListLlmConfigs,
  useListRerankConfigs,
  useListVectorStores,
  useListWebSearchConfigs,
  useTestGraphStoreConnection,
  useSetEmbeddingConfigStatus,
  useSetLlmConfigStatus,
  useSetRerankConfigStatus,
  useSetVectorStoreStatus,
  useTestLlmConfigConnection,
  useTestVectorStoreConnection,
  useUpdateWebSearchConfig,
  listModels,
  getListModelsQueryKey,
} from '@/api/generated/model-management/model-management'
import { useStableQuery } from '@/hooks/useStableQuery'
import { useListVectorCollections } from '@/api/generated/pipeline/pipeline'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type {
  EmbeddingConfigView,
  GraphStoreView,
  LLMConfigView,
  RerankConfigView,
  VectorStoreView,
  WebSearchConfigView,
} from '@/api/generated/model'
import { formatPricePerMillion } from '@/lib/format'
import { formatTokenCount, matchCatalogModel, providerLabel } from '../lib/catalog'
import {
  ModelMgmtModelConfigDrawer,
  embeddingRowToInitial,
  llmRowToInitial,
  rerankRowToInitial,
  type ModelConfigInitial,
  type ModelConfigKind,
} from '../components/ModelMgmtModelConfigDrawer'
import { ModelMgmtSnapshotDrawer } from '../components/ModelMgmtSnapshotDrawer'
import type { SnapshotCard } from '../components/ModelMgmtCatalogPicker'
import { ModelMgmtVectorDrawer, vectorParamsToRecord, vectorUri } from '../components/ModelMgmtVectorDrawer'
import { ModelMgmtWebSearchDrawer } from '../components/ModelMgmtWebSearchDrawer'
import { ModelMgmtVectorCollectionsDrawer } from '../components/ModelMgmtVectorCollectionsDrawer'
import { ModelMgmtGraphStoreDrawer } from '../components/ModelMgmtGraphStoreDrawer'
import { ModelMgmtConnBadge, ModelMgmtCapabilityPills, ModelMgmtPill } from '../components/ModelMgmtPills'
import { ModelMgmtPager } from '../components/ModelMgmtPager'
import { ModelMgmtProviderIcon } from '../components/ModelMgmtProviderIcon'
type PageKind = 'llm' | 'embedding' | 'rerank' | 'vector' | 'web-search' | 'graph'

const KIND_TABS: Array<{ kind: PageKind; label: string; create: string }> = [
  { kind: 'llm', label: '大模型', create: '新建大模型' },
  { kind: 'embedding', label: '嵌入模型', create: '新建嵌入模型' },
  { kind: 'rerank', label: '重排序模型', create: '新建重排模型' },
  { kind: 'vector', label: '向量库', create: '新建向量库' },
  { kind: 'web-search', label: '网络搜索', create: '新建搜索配置' },
  { kind: 'graph', label: '图数据库', create: '新建图数据库连接' },
]

type ConnState = 'ok' | 'err' | 'untested' | 'testing'

export function Component() {
  const { kind } = useParams()
  const navigate = useNavigate()
  const active = (KIND_TABS.some((t) => t.kind === kind) ? kind : 'llm') as PageKind

  /* Tab 计数（轻量 size=1 查询） */
  const llmCount = useListLlmConfigs({ page: 1, size: 1 }).data?.data?.total
  const embedCount = useListEmbeddingConfigs({ page: 1, size: 1 }).data?.data?.total
  const rerankCount = useListRerankConfigs({ page: 1, size: 1 }).data?.data?.total
  const vectorCount = useListVectorStores({ page: 1, size: 1 }).data?.data?.total
  const webCount = useListWebSearchConfigs({ page: 1, size: 1 }).data?.data?.total
  const graphCount = useListGraphStores({ page: 1, size: 1 }).data?.data?.total
  const counts: Record<PageKind, number | undefined> = {
    llm: llmCount,
    embedding: embedCount,
    rerank: rerankCount,
    vector: vectorCount,
    'web-search': webCount,
    graph: graphCount,
  }

  /* 目录索引（LLM/嵌入/重排 表格价格列 + 行详情快照兜底匹配）——目录快照为稳定公共数据，
     走 localStorage SWR；size=100 服务端单页上限，分页拉全量改为按需游标（价格列兜底匹配即可）。 */
  const catalogQ = useStableQuery(
    getListModelsQueryKey({ page: 1, size: 100 }),
    ({ signal }) => listModels({ page: 1, size: 100 }, { signal }),
  )
  const catalogModels = catalogQ.data?.data?.items ?? []

  /* 连通测试结果（kind:id → ok/err；默认未测试） */
  const [conn, setConn] = useState<Record<string, 'ok' | 'err' | 'testing'>>({})
  const connState = (key: string): ConnState => conn[key] ?? 'untested'

  /* 抽屉状态 */
  const [modelDrawer, setModelDrawer] = useState<{ kind: ModelConfigKind; initial: ModelConfigInitial | null } | null>(null)
  const [vectorDrawer, setVectorDrawer] = useState<{ editing: VectorStoreView | null } | null>(null)
  const [webDrawer, setWebDrawer] = useState<{ editing: WebSearchConfigView | null } | null>(null)
  const [graphDrawer, setGraphDrawer] = useState<{ editing: GraphStoreView | null } | null>(null)
  const [snapshot, setSnapshot] = useState<{ mode: ModelConfigKind; modelKey?: string; fallback: SnapshotCard } | null>(null)
  const [collections, setCollections] = useState<{ provider: string; db: string; displayName: string } | null>(null)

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
        {/* R2-D: Tab 轮子换 shadcn Tabs（路由参数驱动 value） */}
        <Tabs value={active} onValueChange={(v) => navigate(`/models/configs/${v}`)}>
          <TabsList className="tabs h-auto w-full justify-start gap-0.5 rounded-none border-b border-border bg-transparent p-0">
            {KIND_TABS.map((t) => (
              <TabsTrigger
                key={t.kind}
                value={t.kind}
                className="tab rounded-b-none border-0 border-b-2 border-transparent px-3 py-2 text-[13px] font-medium text-muted-foreground shadow-none data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:text-primary"
              >
                {t.label}
                <span className="cnt ml-1.5 rounded-full bg-muted px-1.5 text-[11px] text-muted-foreground">
                  {counts[t.kind] ?? '—'}
                </span>
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>

        {active === 'llm' ? (
          <LlmTab
            catalogModels={catalogModels}
            connState={connState}
            setConn={setConn}
            onOpenDrawer={(initial) => setModelDrawer({ kind: 'llm', initial })}
            onSnapshot={(modelKey, fallback) => setSnapshot({ mode: 'llm', modelKey, fallback })}
          />
        ) : null}
        {active === 'embedding' ? (
          <EmbeddingTab
            catalogModels={catalogModels}
            connState={connState}
            onOpenDrawer={(initial) => setModelDrawer({ kind: 'embedding', initial })}
            onSnapshot={(modelKey, fallback) => setSnapshot({ mode: 'embedding', modelKey, fallback })}
          />
        ) : null}
        {active === 'rerank' ? (
          <RerankTab
            catalogModels={catalogModels}
            connState={connState}
            onOpenDrawer={(initial) => setModelDrawer({ kind: 'rerank', initial })}
            onSnapshot={(modelKey, fallback) => setSnapshot({ mode: 'rerank', modelKey, fallback })}
          />
        ) : null}
        {active === 'vector' ? (
          <VectorTab
            connState={connState}
            setConn={setConn}
            onOpenDrawer={(editing) => setVectorDrawer({ editing })}
            onBrowse={(provider, db, displayName) => setCollections({ provider, db, displayName })}
          />
        ) : null}
        {active === 'web-search' ? (
          <WebSearchTab onOpenDrawer={(editing) => setWebDrawer({ editing })} />
        ) : null}
        {active === 'graph' ? (
          <GraphTab
            connState={connState}
            setConn={setConn}
            onOpenDrawer={(editing) => setGraphDrawer({ editing })}
          />
        ) : null}
      </main>

      <ModelMgmtModelConfigDrawer
        open={!!modelDrawer}
        kind={modelDrawer?.kind ?? 'llm'}
        initial={modelDrawer?.initial ?? null}
        onClose={() => setModelDrawer(null)}
      />
      <ModelMgmtVectorDrawer
        open={!!vectorDrawer}
        editing={vectorDrawer?.editing ?? null}
        onClose={() => setVectorDrawer(null)}
      />
      <ModelMgmtWebSearchDrawer
        open={!!webDrawer}
        editing={webDrawer?.editing ?? null}
        onClose={() => setWebDrawer(null)}
      />
      <ModelMgmtGraphStoreDrawer
        open={!!graphDrawer}
        editing={graphDrawer?.editing ?? null}
        onClose={() => setGraphDrawer(null)}
      />
      <ModelMgmtSnapshotDrawer
        open={!!snapshot}
        mode={snapshot?.mode ?? 'llm'}
        modelKey={snapshot?.modelKey}
        fallback={snapshot?.fallback ?? { modelKey: '', title: '', from: '', kvs: [], params: [] }}
        onClose={() => setSnapshot(null)}
      />
      {collections ? (
        <ModelMgmtVectorCollectionsDrawer
          open
          onClose={() => setCollections(null)}
          provider={collections.provider}
          db={collections.db}
          displayName={collections.displayName}
        />
      ) : null}
    </div>
  )
}

/* ================= 公共小组件 ================= */

function ToolbarSearch({ value, onChange, placeholder, width = 220 }: { value: string; onChange: (v: string) => void; placeholder: string; width?: number }) {
  return (
    <div className="search-wrap" style={{ width }}>
      <Search className="ic" />
      <input className="input with-ic" placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

function OpLink({
  onClick,
  title,
  icon,
  label,
  danger,
  disabled,
}: {
  onClick: () => void
  title: string
  icon: React.ReactNode
  label: string
  danger?: boolean
  disabled?: boolean
}) {
  return (
    <button type="button" className={`op-link${danger ? ' danger' : ''}`} title={title} onClick={onClick} disabled={disabled}>
      {icon}
      <span>{label}</span>
    </button>
  )
}

function DefaultBadge({ on }: { on: boolean }) {
  return on ? <span className="badge neutral">默认</span> : <span className="muted">—</span>
}

function confirmDelete(name: string): boolean {
  return window.confirm(`确认删除「${name}」？该操作不可恢复。`)
}

/* ================= 大模型 Tab ================= */

function LlmTab({
  catalogModels,
  connState,
  setConn,
  onOpenDrawer,
  onSnapshot,
}: {
  catalogModels: import('@/api/generated/model').CatalogModel[]
  connState: (key: string) => ConnState
  setConn: React.Dispatch<React.SetStateAction<Record<string, 'ok' | 'err' | 'testing'>>>
  onOpenDrawer: (initial: ModelConfigInitial | null) => void
  onSnapshot: (modelKey: string | undefined, fallback: SnapshotCard) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [vendor, setVendor] = useState('all')
  const [status, setStatus] = useState('all')

  const list = useListLlmConfigs({ page, size: 20 })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const setEnabled = useSetLlmConfigStatus()
  const del = useDeleteLlmConfig()
  const test = useTestLlmConfigConnection()

  const vendors = useMemo(() => Array.from(new Set(rows.map((r) => r.provider))), [rows])
  const filtered = rows.filter((r) => {
    if (q && !`${r.model_name} ${r.model_display_name}`.toLowerCase().includes(q.toLowerCase())) return false
    if (vendor !== 'all' && r.provider !== vendor) return false
    if (status !== 'all') {
      const cs = connState(`llm:${r.id}`)
      if (status === 'ok' && cs !== 'ok') return false
      if (status === 'err' && cs !== 'err') return false
      if (status === 'untested' && cs !== 'untested') return false
    }
    return true
  })
  const firstEnabled = filtered.find((r) => r.is_enabled !== false)?.id

  const runTest = (row: LLMConfigView) => {
    setConn((c) => ({ ...c, [`llm:${row.id}`]: 'testing' }))
    test.mutate({ id: row.id }, {
      onSuccess: (resp) => {
        const result = resp.data
        setConn((c) => ({ ...c, [`llm:${row.id}`]: result.ok ? 'ok' : 'err' }))
        if (result.ok) toast.success(`连接测试通过${result.latency_ms != null ? ` · 延迟 ${result.latency_ms}ms` : ''}`)
        else toast.error(`连接测试失败：${result.message}`)
      },
      onError: () => setConn((c) => ({ ...c, [`llm:${row.id}`]: 'err' })),
    })
  }

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按模型名筛选" />
        <select className="select" style={{ width: 150 }} aria-label="厂商筛选" value={vendor} onChange={(e) => setVendor(e.target.value)}>
          <option value="all">全部厂商</option>
          {vendors.map((v) => (
            <option key={v} value={v}>
              {providerLabel(v)}
            </option>
          ))}
        </select>
        <select className="select" style={{ width: 130 }} aria-label="状态筛选" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="all">全部状态</option>
          <option value="ok">已连通</option>
          <option value="err">连接失败</option>
          <option value="untested">未测试</option>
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
              <th>endpoint</th>
              <th className="num">最大输入</th>
              <th className="num">最大输出</th>
              <th className="num">输入价</th>
              <th className="num">输出价</th>
              <th>默认</th>
              <th>连通状态</th>
              <th style={{ width: 240 }}>操作</th>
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
                        <ModelMgmtProviderIcon provider={r.provider} displayName={r.provider_display_name} size="xs" />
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
                  <td>
                    <ModelMgmtPill cls="blue" mono>
                      {r.provider} · 对话
                    </ModelMgmtPill>
                  </td>
                  <td className="num nowrap">{formatTokenCount(r.max_input_tokens ?? r.context_window ?? null)}</td>
                  <td className="num nowrap">{formatTokenCount(r.max_output_tokens ?? null)}</td>
                  <td className="num">{formatPricePerMillion(inputPer1m)}</td>
                  <td className="num">{formatPricePerMillion(outputPer1m)}</td>
                  <td>
                    <DefaultBadge on={r.id === firstEnabled} />
                  </td>
                  <td>
                    <ModelMgmtConnBadge status={connState(`llm:${r.id}`)} />
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <OpLink
                        title="连接测试"
                        icon={<PlugZap className="ic ic-sm" />}
                        label="测试"
                        disabled={connState(`llm:${r.id}`) === 'testing'}
                        onClick={() => runTest(r)}
                      />
                      <OpLink
                        title="目录快照详情"
                        icon={<Eye className="ic ic-sm" />}
                        label="详情"
                        onClick={() =>
                          onSnapshot(
                            `${r.provider}/${r.model_name}`,
                            catalog
                              ? {
                                  modelKey: catalog.model_key,
                                  title: catalog.id || catalog.name,
                                  from: '来自目录快照',
                                  kvs: [
                                    { k: '最大输入', v: formatTokenCount(r.max_input_tokens ?? r.context_window ?? null) },
                                    { k: '最大输出', v: formatTokenCount(r.max_output_tokens ?? null) },
                                    { k: '输入价', v: formatPricePerMillion(inputPer1m) },
                                    { k: '输出价', v: formatPricePerMillion(outputPer1m) },
                                  ],
                                  costNote: '价格 $/1M tokens（契约单源直出）',
                                  capabilityFlags: { vision: !!r.supports_vision, reasoning: !!r.supports_reasoning, json: !!(r.provider_extra as Record<string, unknown>)?.supports_json_output, func: !!r.supports_function },
                                  params: Object.keys(r.default_parameters ?? {}),
                                }
                              : {
                                  modelKey: `${r.provider}/${r.model_name}`,
                                  title: r.model_name,
                                  from: '本地配置（目录无命中）',
                                  kvs: [
                                    { k: '最大输入', v: formatTokenCount(r.max_input_tokens ?? r.context_window ?? null) },
                                    { k: '最大输出', v: formatTokenCount(r.max_output_tokens ?? null) },
                                    { k: '输入价', v: '—' },
                                    { k: '输出价', v: '—' },
                                  ],
                                  capabilityFlags: { vision: !!r.supports_vision, reasoning: !!r.supports_reasoning, json: !!(r.provider_extra as Record<string, unknown>)?.supports_json_output, func: !!r.supports_function },
                                  params: Object.keys(r.default_parameters ?? {}),
                                },
                          )
                        }
                      />
                      <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={() => onOpenDrawer(llmRowToInitial(r))} />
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
                                void queryClient.invalidateQueries({ queryKey: ['/api/v1/llm/configs'] })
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
      <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
    </section>
  )
}

/* ================= 嵌入模型 Tab ================= */

function EmbeddingTab({
  catalogModels,
  connState,
  onOpenDrawer,
  onSnapshot,
}: {
  catalogModels: import('@/api/generated/model').CatalogModel[]
  connState: (key: string) => ConnState
  onOpenDrawer: (initial: ModelConfigInitial | null) => void
  onSnapshot: (modelKey: string | undefined, fallback: SnapshotCard) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [vendor, setVendor] = useState('all')

  const list = useListEmbeddingConfigs({ page, size: 20 })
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
  const firstEnabled = filtered.find((r) => r.is_enabled !== false)?.id

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按模型名筛选" />
        <select className="select" style={{ width: 150 }} aria-label="厂商筛选" value={vendor} onChange={(e) => setVendor(e.target.value)}>
          <option value="all">全部厂商</option>
          {vendors.map((v) => (
            <option key={v} value={v}>
              {providerLabel(v)}
            </option>
          ))}
        </select>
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
              <th>endpoint</th>
              <th>默认</th>
              <th>连通状态</th>
              <th style={{ width: 210 }}>操作</th>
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
                        <ModelMgmtProviderIcon provider={r.provider} displayName={r.provider_display_name} size="xs" />
                        {providerLabel(r.provider, r.provider_display_name)}
                      </span>
                    </div>
                  </td>
                  <td className="num">{r.dimensions?.length ? r.dimensions.join(' / ') : '—'}</td>
                  <td className="num nowrap">{formatTokenCount(r.max_input_length ?? null)}</td>
                  <td className="num">{formatPricePerMillion(inputPer1m)}</td>
                  <td>
                    <ModelMgmtPill cls="cyan" mono>
                      向量化
                    </ModelMgmtPill>
                  </td>
                  <td>
                    <DefaultBadge on={r.id === firstEnabled} />
                  </td>
                  <td>
                    <ModelMgmtConnBadge status={connState(`embedding:${r.id}`)} />
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <OpLink
                        title="查看目录快照"
                        icon={<Eye className="ic ic-sm" />}
                        label="详情"
                        onClick={() =>
                          onSnapshot(
                            `${r.provider}/${r.model_name}`,
                            {
                              modelKey: `${r.provider}/${r.model_name}`,
                              title: r.model_name,
                              from: catalog ? '来自目录快照' : '本地配置（目录无命中）',
                              kvs: [
                                { k: '维度', v: r.dimensions?.[0] != null ? String(r.dimensions[0]) : '—' },
                                { k: '最大输入', v: formatTokenCount(r.max_input_length ?? null) },
                                { k: '输入价', v: formatPricePerMillion(inputPer1m) },
                              ],
                              costNote: '价格 $/1M tokens（契约单源直出）',
                              params: ['dimensions', 'encoding_format'],
                            },
                          )
                        }
                      />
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
      <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
    </section>
  )
}

/* ================= 重排序模型 Tab ================= */

function RerankTab({
  catalogModels,
  connState,
  onOpenDrawer,
  onSnapshot,
}: {
  catalogModels: import('@/api/generated/model').CatalogModel[]
  connState: (key: string) => ConnState
  onOpenDrawer: (initial: ModelConfigInitial | null) => void
  onSnapshot: (modelKey: string | undefined, fallback: SnapshotCard) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')

  const list = useListRerankConfigs({ page, size: 20 })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const setEnabled = useSetRerankConfigStatus()
  const del = useDeleteRerankConfig()

  const filtered = rows.filter((r) => !q || `${r.model_name} ${r.model_display_name}`.toLowerCase().includes(q.toLowerCase()))
  const firstEnabled = filtered.find((r) => r.is_enabled !== false)?.id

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
              <th>endpoint</th>
              <th>默认</th>
              <th>连通状态</th>
              <th style={{ width: 210 }}>操作</th>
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
                        <ModelMgmtProviderIcon provider={r.provider} displayName={r.provider_display_name} size="xs" />
                        {providerLabel(r.provider, r.provider_display_name)}
                      </span>
                    </div>
                  </td>
                  <td className="num">{r.parameters?.top_n != null ? String(r.parameters.top_n) : '—'}</td>
                  <td className="num">{formatPricePerMillion(inputPer1m)}</td>
                  <td className="num nowrap">—</td>
                  <td>
                    <ModelMgmtPill cls="rose" mono>
                      重排
                    </ModelMgmtPill>
                  </td>
                  <td>
                    <DefaultBadge on={r.id === firstEnabled} />
                  </td>
                  <td>
                    <ModelMgmtConnBadge status={connState(`rerank:${r.id}`)} />
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <OpLink
                        title="查看目录快照"
                        icon={<Eye className="ic ic-sm" />}
                        label="详情"
                        onClick={() =>
                          onSnapshot(
                            `${r.provider}/${r.model_name}`,
                            {
                              modelKey: `${r.provider}/${r.model_name}`,
                              title: r.model_name,
                              from: catalog ? '来自目录快照' : '本地配置（目录无命中）',
                              kvs: [
                                { k: '默认 top_n', v: r.parameters?.top_n != null ? String(r.parameters.top_n) : '—' },
                                { k: '输入价', v: formatPricePerMillion(inputPer1m) },
                                { k: '最大输入', v: '—' },
                              ],
                              costNote: '价格 $/1M tokens（契约单源直出）',
                              params: ['top_n', 'return_documents'],
                            },
                          )
                        }
                      />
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
      <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
    </section>
  )
}

/* ================= 向量库 Tab ================= */

function VectorTab({
  connState,
  setConn,
  onOpenDrawer,
  onBrowse,
}: {
  connState: (key: string) => ConnState
  setConn: React.Dispatch<React.SetStateAction<Record<string, 'ok' | 'err' | 'testing'>>>
  onOpenDrawer: (editing: VectorStoreView | null) => void
  onBrowse: (provider: string, db: string, displayName: string) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [type, setType] = useState('all')

  const list = useListVectorStores({ page, size: 20 })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const del = useDeleteVectorStore()
  const setEnabled = useSetVectorStoreStatus()
  const test = useTestVectorStoreConnection()

  const types = useMemo(() => Array.from(new Set(rows.map((r) => r.provider))), [rows])
  const filtered = rows.filter((r) => {
    if (q && !`${r.vector_db_display_name} ${r.vector_db_name}`.toLowerCase().includes(q.toLowerCase())) return false
    if (type !== 'all' && r.provider !== type) return false
    return true
  })

  const runTest = (row: VectorStoreView) => {
    const key = `vector:${row.provider}/${row.vector_db_name}`
    setConn((c) => ({ ...c, [key]: 'testing' }))
    test.mutate(
      {
        data: {
          type: row.provider,
          parameters: vectorParamsToRecord(row.parameters),
        },
      },
      {
        onSuccess: (resp) => {
          const result = resp.data
          setConn((c) => ({ ...c, [key]: result.ok ? 'ok' : 'err' }))
          if (result.ok) toast.success(`${row.vector_db_display_name} 连接测试通过${result.latency_ms != null ? ` · 延迟 ${result.latency_ms}ms` : ''}`)
          else toast.error(`连接测试失败：${result.message}`)
        },
        onError: () => setConn((c) => ({ ...c, [key]: 'err' })),
      },
    )
  }

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按实例名筛选" />
        <select className="select" style={{ width: 150 }} aria-label="类型筛选" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="all">全部类型</option>
          {types.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <span className="spacer" />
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
              <th>连通状态</th>
              <th style={{ width: 260 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => (
              <VectorRow
                key={`${r.provider}/${r.vector_db_name}`}
                row={r}
                conn={connState(`vector:${r.provider}/${r.vector_db_name}`)}
                onTest={() => runTest(r)}
                onEdit={() => onOpenDrawer(r)}
                onBrowse={() => onBrowse(r.provider, r.vector_db_name, r.vector_db_display_name)}
                onToggle={() =>
                  setEnabled.mutate(
                    { provider: r.provider, db: r.vector_db_name, data: { enabled: r.enable === false } },
                    {
                      onSuccess: () => {
                        toast.success(`已${r.enable === false ? '启用' : '停用'}：${r.vector_db_display_name}`)
                        void queryClient.invalidateQueries({ queryKey: ['/api/v1/vector/stores'] })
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
                        toast.success(`已删除：${r.vector_db_display_name}`)
                        void queryClient.invalidateQueries({ queryKey: ['/api/v1/vector/stores'] })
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
      <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
    </section>
  )
}

/** 向量库行（含集合数轻量查询 useListVectorCollections size=1 取 total）。 */
function VectorRow({
  row,
  conn,
  onTest,
  onEdit,
  onBrowse,
  onToggle,
  onDelete,
}: {
  row: VectorStoreView
  conn: ConnState
  onTest: () => void
  onEdit: () => void
  onBrowse: () => void
  onToggle: () => void
  onDelete: () => void
}) {
  const collections = useListVectorCollections(row.provider, row.vector_db_name, { page: 1, size: 1 })
  const count = collections.data?.data?.total
  const params = vectorParamsToRecord(row.parameters)
  return (
    <tr>
      <td>
        <div className="cell-main">{row.vector_db_display_name}</div>
        <div className="cell-sub mono truncate" style={{ maxWidth: 230 }}>
          {vectorUri(row.parameters)}
        </div>
      </td>
      <td>
        <ModelMgmtPill cls="violet" mono>
          {row.provider}
        </ModelMgmtPill>
      </td>
      <td className="num">{count != null ? count : '…'}</td>
      <td>
        <span className="badge neutral">{String(params.index_type ?? 'HNSW')}</span>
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
        <ModelMgmtConnBadge status={conn} />
      </td>
      <td>
        <div className="row wrap" style={{ gap: 8 }}>
          <OpLink title="连接测试" icon={<PlugZap className="ic ic-sm" />} label="测试" disabled={conn === 'testing'} onClick={onTest} />
          <OpLink title="集合浏览" icon={<Eye className="ic ic-sm" />} label="详情" onClick={onBrowse} />
          <OpLink title="编辑" icon={<Pencil className="ic ic-sm" />} label="编辑" onClick={onEdit} />
          <OpLink title={row.enable === false ? '启用' : '停用'} icon={<Power className="ic ic-sm" />} label={row.enable === false ? '启用' : '停用'} onClick={onToggle} />
          <OpLink danger title="删除" icon={<Trash2 className="ic ic-sm" />} label="删除" onClick={onDelete} />
        </div>
      </td>
    </tr>
  )
}

/* ================= 网络搜索 Tab ================= */

function WebSearchTab({ onOpenDrawer }: { onOpenDrawer: (editing: WebSearchConfigView | null) => void }) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')

  const list = useListWebSearchConfigs({ page, size: 20 })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])
  const total = list.data?.data?.total ?? 0

  const del = useDeleteWebSearchConfig()
  const update = useUpdateWebSearchConfig()

  const filtered = rows.filter((r) => !q || `${r.config_name} ${r.provider}`.toLowerCase().includes(q.toLowerCase()))
  const firstEnabled = filtered.find((r) => r.is_enabled !== false)?.id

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
              <th>endpoint</th>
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
                      {r.provider && r.api_key_env ? `${r.provider} · ${r.api_key_env}` : r.api_key_env}
                    </div>
                  </td>
                  <td>
                    <ModelMgmtPill cls="orange" mono>
                      {r.provider} · 网页搜索
                    </ModelMgmtPill>
                  </td>
                  <td>{String(r.parameters?.region ?? '全球')}</td>
                  <td className="num">{r.parameters?.count != null ? String(r.parameters.count) : '—'}</td>
                  <td>{langLabel}</td>
                  <td>
                    {r.is_enabled === false ? (
                      <span className="badge neutral">已停用</span>
                    ) : (
                      <span className="badge ok">
                        <span className="dot" />
                        启用中
                      </span>
                    )}
                    {r.id === firstEnabled ? <span style={{ marginLeft: 4 }}><span className="badge neutral">默认</span></span> : null}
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
                                api_key_env: r.api_key_env,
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
      <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
    </section>
  )
}

/* ================= 图数据库 Tab ================= */

function GraphTab({
  connState,
  setConn,
  onOpenDrawer,
}: {
  connState: (key: string) => ConnState
  setConn: React.Dispatch<React.SetStateAction<Record<string, 'ok' | 'err' | 'testing'>>>
  onOpenDrawer: (editing: GraphStoreView | null) => void
}) {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')

  const list = useListGraphStores({ page, size: 20 })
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
        if (result.ok) toast.success(`连接测试通过${result.latency_ms != null ? ` · 延迟 ${result.latency_ms}ms` : ''}`)
        else toast.error(`连接测试失败：${result.message}`)
      },
      onError: () => setConn((c) => ({ ...c, [key]: 'err' })),
    })
  }

  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <ToolbarSearch value={q} onChange={(v) => { setQ(v); setPage(1) }} placeholder="按连接名筛选" />
        <span className="spacer" />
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
              <th>地址</th>
              <th>数据库</th>
              <th>角色</th>
              <th>连通状态</th>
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
                <td className="mono">{r.uri}</td>
                <td className="mono">{r.database || '—'}</td>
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
                            toast.success(`已删除：${r.name}`)
                            void queryClient.invalidateQueries({ queryKey: ['/api/v1/graph-stores'] })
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
            <p>可新建一个 Neo4j 连接用于图谱构建。</p>
          </div>
        ) : null}
      </div>
      <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
    </section>
  )
}
