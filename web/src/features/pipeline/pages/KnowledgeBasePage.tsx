import { Link, useNavigate, useParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  ArrowRight,
  ChevronLeft,
  Download,
  Eye,
  FileText,
  History,
  Layers,
  Moon,
  Network,
  Pencil,
  Plus,
  RefreshCw,
  Sun,
  Trash2,
  Upload,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { DocumentStatus, VectorCollectionView } from '@/api/generated/model'
import {
  getListVectorCollectionsQueryKey,
  useCreateVectorCollection,
  useDeleteVectorCollection,
  useListPipelineDocuments,
  useListPipelineJobs,
  useListVectorCollections,
} from '@/api/generated/pipeline/pipeline'
import { useTheme } from '@/app/layout/ThemeProvider'
import { formatDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import { PipelineDeleteDocDialog } from '@/features/pipeline/components/PipelineDeleteDocDialog'
import { PipelineExtChip, PipelineStatusCell } from '@/features/pipeline/components/PipelineDocStatus'
import { PipelineJobTable } from '@/features/pipeline/components/PipelineJobTable'
import { PipelinePager } from '@/features/pipeline/components/PipelinePager'
import { PipelineRerunDrawer } from '@/features/pipeline/components/PipelineRerunDrawer'
import { PipelineDialog, PipelineDropdown } from '@/features/pipeline/components/PipelineShell'
import { PipelineUploadDrawer } from '@/features/pipeline/components/PipelineUploadDrawer'
import { useJobPolling } from '@/features/pipeline/hooks/useJobPolling'
import { usePipelineVectorTarget } from '@/features/pipeline/hooks/usePipelineVectorTarget'
import {
  LIFECYCLE_TABS,
  asDocuments,
  detailTabOf,
  lifecycleMatch,
  type LifecycleFilter,
} from '@/features/pipeline/constants'
import '@/features/pipeline/pipeline.css'


/** LibraryRef → ref_key（provider::db::collection；空 provider/db 收敛为内置 pgvector）。 */
const DEFAULT_REF = { provider: '', db: 'default' }
function refKeyOf(r: { provider?: string; db?: string; collection: string }): string {
  return `${r.provider ?? ''}::${r.db ?? ''}::${r.collection}`
}

/** 知识库页（原型 knowledge-base.html 两态）：
 * 态 1 /pipeline/libraries —— 库卡片网格（vector collection 为主键，12/页）；
 * 态 2 /pipeline/libraries/:id —— 库内文档分页表格（16/页，R5 到达态 + 瞬时执行中覆盖）。
 *
 * 契约口径（contract-first，迭代 3 联调校准）：
 * - 「知识库」= vector collection；态 1 经 useListVectorCollections 取列表，
 *   provider/db 由 /vector/stores 首个实例解析（兜底 milvus/default）。
 * - :id 传 ref_key（provider::db::collection，契约 R2 LibraryRef 组合标识）；
 *   文档列表按 provider/db/collection 三 query 服务端过滤（16/页服务端分页）。
 * - 卡片统计（文档/分块/实体）契约无 per-collection 聚合端点，前端按
 *   DocumentStatus.collection 聚合最近 100 条文档。 */
export function Component() {
  const { id } = useParams()
  return (
    <div className="pl app-page">
      {id ? <LibraryDocsView libId={id} /> : <LibraryListView />}
    </div>
  )
}

/* ================= 态 1 · 知识库卡片网格 ================= */

function LibraryListView() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { theme, toggle } = useTheme()
  const { provider, db } = usePipelineVectorTarget()

  const [page, setPage] = useState(1)
  const pageSize = 12
  const collections = useListVectorCollections(provider, db, { page, size: pageSize })
  const items = collections.data?.data?.items ?? []
  const total = collections.data?.data?.total ?? 0

  // 卡片统计：按 collection 名称聚合文档（契约无聚合端点）
  const docs = useListPipelineDocuments({ page: 1, size: 100 })
  const stats = new Map<string, { docs: number; chunks: number; entities: number }>()
  for (const doc of docs.data?.data?.items ?? []) {
    if (!doc.collection) continue
    const s = stats.get(doc.collection) ?? { docs: 0, chunks: 0, entities: 0 }
    s.docs += 1
    s.chunks += doc.chunk_count
    s.entities += doc.entity_count
    stats.set(doc.collection, s)
  }

  const refreshList = () => {
    void queryClient.invalidateQueries({ queryKey: getListVectorCollectionsQueryKey(provider, db) })
  }

  /* 新建 */
  const [createOpen, setCreateOpen] = useState(false)
  const createMutation = useCreateVectorCollection()

  /* 重命名：契约无集合更新端点 → 仅更新本地缓存（toast 说明） */
  const [renaming, setRenaming] = useState<string | null>(null)

  const commitRename = (oldName: string, nextName: string) => {
    setRenaming(null)
    const name = nextName.trim()
    if (!name || name === oldName) return
    queryClient.setQueryData(
      getListVectorCollectionsQueryKey(provider, db, { page, size: pageSize }),
      (prev: { data?: { items?: VectorCollectionView[] } } | undefined) => {
        if (!prev?.data) return prev
        return {
          ...prev,
          data: {
            ...prev.data,
            items: (prev.data.items ?? []).map((c) => (c.name === oldName ? { ...c, name } : c)),
          },
        }
      },
    )
    toast.info(`已重命名：${name}（本地生效 · 契约 v0.2 暂无集合重命名接口，刷新后还原）`)
  }

  /* 删除 */
  const [deleteTarget, setDeleteTarget] = useState<VectorCollectionView | null>(null)
  const deleteMutation = useDeleteVectorCollection()

  const exportCsv = () => {
    const rows = [
      ['name', 'description', 'dimension', 'metric_type', 'provider', 'db'],
      ...items.map((c) => [
        c.name,
        c.description ?? '',
        String(c.dimension),
        c.metric_type ?? '',
        c.provider ?? provider,
        c.db ?? db,
      ]),
    ]
    const csv = rows.map((r) => r.map((v) => `"${v.replaceAll('"', '""')}"`).join(',')).join('\n')
    const blob = new Blob([`\ufeff${csv}`], { type: 'text/csv;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = 'kb-export.csv'
    a.click()
    a.remove()
    toast.success(`知识库清单已导出 → kb-export.csv（${items.length} 个）`)
  }

  return (
    <>
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>知识加工</span>
              <span>/</span>知识库
            </div>
            <h1>知识库</h1>
          </div>
          <div className="actions">
            <button className="btn primary" onClick={() => setCreateOpen(true)}>
              <Plus className="ic-sm ic" />
              新建知识库
            </button>
            <button className="btn ghost icon" onClick={toggle} title="切换 Light / Dark">
              {theme === 'dark' ? <Sun className="ic" /> : <Moon className="ic" />}
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <section>
          <div className="kb-grid">
            {items.map((c) => {
              const s = stats.get(c.name)
              return (
                <article
                  className="card kb-card"
                  key={c.name}
                  title={`进入 ${c.name}`}
                  onClick={(e) => {
                    if (
                      e.target instanceof Element &&
                      e.target.closest("button, a, .dropdown, [contenteditable='true']")
                    )
                      return
                    navigate(`/pipeline/libraries/${encodeURIComponent(c.name)}`)
                  }}
                >
                  <div className="card-b">
                    <div className="spread">
                      <h3
                        className="truncate"
                        contentEditable={renaming === c.name}
                        suppressContentEditableWarning
                        onBlur={(e) => commitRename(c.name, e.currentTarget.textContent ?? '')}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault()
                            e.currentTarget.blur()
                          }
                          if (e.key === 'Escape') e.currentTarget.blur()
                        }}
                      >
                        {c.name}
                      </h3>
                      <span className="badge ok">
                        <span className="dot" />
                        已就绪
                      </span>
                    </div>
                    <div className="mini">
                      <span>
                        <FileText className="ic-sm ic" />
                        文档<b className="num">{s?.docs ?? 0}</b>
                      </span>
                      <span>
                        <Layers className="ic-sm ic" />
                        分块<b className="num">{(s?.chunks ?? 0).toLocaleString()}</b>
                      </span>
                      <span>
                        <Network className="ic-sm ic" />
                        实体<b className="num">{(s?.entities ?? 0).toLocaleString()}</b>
                      </span>
                    </div>
                  </div>
                  <div className="kb-foot">
                    <button
                      className="btn sm kb-enter"
                      onClick={() => navigate(`/pipeline/libraries/${encodeURIComponent(c.name)}`)}
                    >
                      <ArrowRight className="ic-sm ic" />
                      进入文档
                    </button>
                    <span className="flex1" />
                    <PipelineDropdown
                      button={<span aria-hidden>···</span>}
                      items={[
                        {
                          key: 'rename',
                          label: '重命名',
                          icon: <Pencil className="ic-sm ic" />,
                          onSelect: () => setRenaming(c.name),
                        },
                        {
                          key: 'export',
                          label: '导出清单',
                          icon: <Download className="ic-sm ic" />,
                          onSelect: exportCsv,
                        },
                        {
                          key: 'del',
                          label: '删除知识库',
                          icon: <Trash2 className="ic-sm ic" />,
                          danger: true,
                          sepBefore: true,
                          onSelect: () => setDeleteTarget(c),
                        },
                      ]}
                    />
                  </div>
                </article>
              )
            })}
            {items.length === 0 && !collections.isLoading && (
              <div className="empty" style={{ gridColumn: '1 / -1' }}>
                <div className="e-t">暂无知识库</div>
                <p>点击右上角「新建知识库」创建第一个 collection，随后上传文档开始加工</p>
              </div>
            )}
          </div>

          <PipelinePager page={page} size={pageSize} total={total} onPage={setPage} />
        </section>
      </main>

      {/* 新建知识库 */}
      <CreateLibraryDialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onSubmit={(data) =>
          createMutation.mutate(
            { provider, db, data },
            {
              onSuccess: (res) => {
                toast.success(`已创建知识库：${res.data.name} · 可通过「更多操作 → 重命名」改名`)
                setCreateOpen(false)
                refreshList()
              },
            },
          )
        }
        submitting={createMutation.isPending}
      />

      {/* 删除知识库（危险确认） */}
      <PipelineDialog
        open={deleteTarget != null}
        onClose={() => setDeleteTarget(null)}
        title="删除知识库"
        icon={<Trash2 className="ic-lg" style={{ color: 'var(--destructive)' }} />}
        footer={
          <>
            <button className="btn" onClick={() => setDeleteTarget(null)}>
              取消
            </button>
            <button
              className="btn danger"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (!deleteTarget) return
                deleteMutation.mutate(
                  { provider, db, name: deleteTarget.name },
                  {
                    onSuccess: () => {
                      toast.success(`已删除知识库：${deleteTarget.name}`)
                      setDeleteTarget(null)
                      refreshList()
                    },
                  },
                )
              }}
            >
              <Trash2 className="ic-sm ic" />
              确认删除
            </button>
          </>
        }
      >
        <p style={{ color: 'var(--foreground)' }}>
          将删除知识库 <b>{deleteTarget?.name}</b>（collection 及其向量数据）。此操作不可撤销，已入库文档的产出物需另行在文档列表清理。
        </p>
      </PipelineDialog>
    </>
  )
}

function CreateLibraryDialog({
  open,
  onClose,
  onSubmit,
  submitting,
}: {
  open: boolean
  onClose: () => void
  onSubmit: (data: {
    name: string
    description?: string | null
    dimension: number
    metric_type?: string
    embedding_model?: string
  }) => void
  submitting?: boolean
}) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [dimension, setDimension] = useState(1024)
  const [metric, setMetric] = useState('COSINE')
  const valid = /^[a-zA-Z0-9_-]{3,32}$/.test(name)

  return (
    <PipelineDialog
      open={open}
      onClose={onClose}
      title="新建知识库"
      icon={<Plus className="ic-lg" style={{ color: 'var(--primary)' }} />}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            取消
          </button>
          <button
            className="btn primary"
            disabled={!valid || submitting}
            onClick={() =>
              onSubmit({
                name,
                description: description || null,
                dimension,
                metric_type: metric,
                embedding_model: 'bge-m3',
              })
            }
          >
            <Plus className="ic-sm ic" />
            创建
          </button>
        </>
      }
    >
      <div className="field">
        <label className="label" htmlFor="kb-name">
          名称<span className="req">*</span>
        </label>
        <input
          id="kb-name"
          className={cn('input mono', name.length > 0 && !valid && 'err')}
          value={name}
          placeholder="如 kb_prod"
          onChange={(e) => setName(e.target.value)}
        />
        <span className="help">3-32 位字母 / 数字 / 下划线 / 中划线（collection 命名契约）</span>
      </div>
      <div className="form-2col">
        <div className="field">
          <label className="label" htmlFor="kb-dim">
            向量维度
          </label>
          <input
            id="kb-dim"
            className="input"
            type="number"
            value={dimension}
            onChange={(e) => setDimension(Number(e.target.value) || 0)}
          />
        </div>
        <div className="field">
          <label className="label" htmlFor="kb-metric">
            度量类型
          </label>
          <select
            id="kb-metric"
            className="select"
            value={metric}
            onChange={(e) => setMetric(e.target.value)}
          >
            <option>COSINE</option>
            <option>IP</option>
            <option>L2</option>
          </select>
        </div>
      </div>
      <div className="field">
        <label className="label" htmlFor="kb-desc">
          描述
        </label>
        <input
          id="kb-desc"
          className="input"
          value={description}
          placeholder="可选"
          onChange={(e) => setDescription(e.target.value)}
        />
      </div>
    </PipelineDialog>
  )
}

/* ================= 态 2 · 库内文档分页表格 ================= */

function LibraryDocsView({ libId }: { libId: string }) {
  const navigate = useNavigate()
  const { theme, toggle } = useTheme()

  // 态 2 :id = ref_key（provider::db::collection）；旧 collection-only 链接兜底为内置 pgvector
  const rawKey = decodeURIComponent(libId)
  const parts = rawKey.split('::')
  const [refProvider, refDb, refCollection] =
    parts.length === 3 ? parts : ([DEFAULT_REF.provider, DEFAULT_REF.db, rawKey] as const)
  const libraryName = refCollection

  const [filter, setFilter] = useState<LifecycleFilter>('all')
  const [page, setPage] = useState(1)
  const pageSize = 16

  /* 瞬时进度轮询（1s→10s 退避 + 页面隐藏暂停）：
   * activeFlag 由上一帧数据推导（useEffect 回写），refetchInterval 随之联动。 */
  const [activeFlag, setActiveFlag] = useState(false)
  const poll = useJobPolling(activeFlag)

  const docsQuery = useListPipelineDocuments(
    { page, size: pageSize, provider: refProvider, db: refDb, collection: refCollection },
    { query: { refetchInterval: poll } },
  )
  const allDocs = asDocuments(docsQuery.data?.data?.items as unknown[] | undefined)
  const anyDocActive = allDocs.some((d) => d.active_job_id != null)

  /* 任务表（useListPipelineJobs：心跳/进度/重试/取消） */
  const jobsQuery = useListPipelineJobs({ page: 1, size: 8 }, { query: { refetchInterval: poll } })
  const jobs = jobsQuery.data?.data?.items ?? []
  const anyJobActive = jobs.some((j) => j.status === 'running' || j.status === 'queued')

  useEffect(() => {
    setActiveFlag(anyDocActive || anyJobActive)
  }, [anyDocActive, anyJobActive])

  // 服务端按 provider/db/collection 过滤 + 分页
  const libraryDocs = allDocs
  const docsTotal = docsQuery.data?.data?.total ?? libraryDocs.length
  const pageDocs = libraryDocs

  const visible = pageDocs.filter((d) => lifecycleMatch(d, filter))
  const counts = Object.fromEntries(
    LIFECYCLE_TABS.map(({ key }) => [key, pageDocs.filter((d) => lifecycleMatch(d, key)).length]),
  ) as Record<LifecycleFilter, number>

  /* 抽屉 / 弹窗 */
  const [uploadOpen, setUploadOpen] = useState(false)
  const [rerunDoc, setRerunDoc] = useState<DocumentStatus | null>(null)
  const [deleteDoc, setDeleteDoc] = useState<DocumentStatus | null>(null)

  return (
    <>
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <button
                className="btn ghost sm"
                style={{ marginRight: 2 }}
                onClick={() => navigate('/pipeline/libraries')}
              >
                <ChevronLeft className="ic-sm ic" />
                返回
              </button>
              <span>知识加工</span>
              <span>/</span>
              <Link to="/pipeline/libraries">知识库</Link>
              <span>/</span>
              <b style={{ color: 'var(--foreground)' }}>{libraryName}</b>
            </div>
            <h1>{libraryName}</h1>
          </div>
          <div className="actions">
            <button className="btn primary" onClick={() => setUploadOpen(true)}>
              <Upload className="ic-sm ic" />
              上传文档
            </button>
            <button className="btn ghost icon" onClick={toggle} title="切换 Light / Dark">
              {theme === 'dark' ? <Sun className="ic" /> : <Moon className="ic" />}
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <section>
          <div className="tabs" id="doc-tabs" style={{ marginBottom: 12 }}>
            {LIFECYCLE_TABS.map((tab) => (
              <button
                key={tab.key}
                className={cn('tab', filter === tab.key && 'active')}
                onClick={() => {
                  setFilter(tab.key)
                  setPage(1)
                }}
              >
                {tab.label}
                <span className="cnt">{counts[tab.key]}</span>
              </button>
            ))}
          </div>

          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th>文档</th>
                  <th>状态</th>
                  <th className="num">分块</th>
                  <th className="num">向量</th>
                  <th className="num">实体</th>
                  <th>所属 collection</th>
                  <th>上传时间</th>
                  <th style={{ width: 250 }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((doc) => (
                  <tr key={doc.id} data-state={doc.status}>
                    <td>
                      <div className="cell-main">
                        <PipelineExtChip name={doc.file_name} />
                        <span className="fn">{doc.file_name}</span>
                      </div>
                      <div className="cell-sub">
                        {doc.size_bytes / 1024 / 1024 >= 0.1
                          ? `${(doc.size_bytes / 1024 / 1024).toFixed(1)} MB`
                          : `${Math.max(1, Math.round(doc.size_bytes / 1024))} KB`}
                        {doc.page_count != null ? ` · ${doc.page_count} 页` : ''}
                      </div>
                    </td>
                    <td>
                      <PipelineStatusCell doc={doc} />
                    </td>
                    <td className="num">{doc.chunk_count || <span className="muted">—</span>}</td>
                    <td className="num">{doc.vector_count || <span className="muted">—</span>}</td>
                    <td className="num">{doc.entity_count || <span className="muted">—</span>}</td>
                    <td className="coll">
                      <span className="mono" title={doc.library ? refKeyOf(doc.library) : undefined}>
                        {doc.library?.collection ?? doc.collection ?? '—'}
                      </span>
                    </td>
                    <td className="num nowrap">{formatDate(doc.created_at)}</td>
                    <td className="ops">
                      <Link
                        className="op-link"
                        to={`/pipeline/documents/${doc.id}/trace`}
                        title="链路分析"
                      >
                        <History className="ic ic-sm" />
                        链路分析
                      </Link>
                      <Link
                        className="op-link"
                        to={`/pipeline/documents/${doc.id}#tab=${detailTabOf(doc)}`}
                        title="详情"
                      >
                        <Eye className="ic ic-sm" />
                        详情
                      </Link>
                      <button className="op-link" title="重跑" onClick={() => setRerunDoc(doc)}>
                        <RefreshCw className="ic ic-sm" />
                        重跑
                      </button>
                      <button
                        className="op-link danger"
                        title="删除"
                        onClick={() => setDeleteDoc(doc)}
                      >
                        <Trash2 className="ic ic-sm" />
                        删除
                      </button>
                    </td>
                  </tr>
                ))}
                {visible.length === 0 && !docsQuery.isLoading && (
                  <tr>
                    <td colSpan={8}>
                      <div className="empty">
                        <div className="e-t">暂无文档</div>
                        <p>上传文档开始加工，或切换生命周期 tab 查看其他状态</p>
                      </div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <PipelinePager
            page={page}
            size={pageSize}
            total={docsTotal}
            onPage={setPage}
            info={`每页 ${pageSize} · 共 ${docsTotal} 个`}
          />
        </section>

        {/* 处理任务（心跳 / 进度 / 重试 / 取消） */}
        <section className="card" style={{ marginTop: 16 }}>
          <div className="card-h">
            <History className="ic-sm ic" />
            <h3>处理任务</h3>
            <span className="badge neutral">心跳轮询 1s→10s 退避</span>
            <span className="spacer" />
            <span className="muted" style={{ fontSize: 12 }}>
              取消 = DELETE /pipeline/jobs/:id · 重试 = 重新入队
            </span>
          </div>
          <div className="card-b">
            <PipelineJobTable jobs={jobs} />
          </div>
        </section>
      </main>

      <PipelineUploadDrawer
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        libraryName={libraryName}
        libraryRef={{ provider: refProvider, db: refDb, collection: refCollection }}
      />
      <PipelineRerunDrawer
        open={rerunDoc != null}
        onClose={() => setRerunDoc(null)}
        doc={rerunDoc}
      />
      <PipelineDeleteDocDialog
        open={deleteDoc != null}
        onClose={() => setDeleteDoc(null)}
        doc={deleteDoc}
      />
    </>
  )
}
