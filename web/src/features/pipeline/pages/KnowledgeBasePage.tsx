import { Link, useNavigate, useParams } from 'react-router'
import {
  ArrowRight,
  ChevronLeft,
  Cpu,
  Eye,
  FileText,
  History,
  Layers,
  Moon,
  Network,
  Plus,
  RefreshCw,
  Sun,
  Trash2,
  Upload,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { DocumentStatus } from '@/api/generated/model'
import {
  useListKnowledgeBases,
  useListPipelineDocuments,
  useListPipelineJobs,
} from '@/api/generated/pipeline/pipeline'
import { useTheme } from '@/app/layout/ThemeProvider'
import { apiErrorMessage } from '@/lib/apiError'
import { formatDate } from '@/lib/format'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { cn } from '@/lib/utils'
import { PipelineDeleteDocDialog } from '@/features/pipeline/components/PipelineDeleteDocDialog'
import { PipelineExtChip, PipelineStatusCell } from '@/features/pipeline/components/PipelineDocStatus'
import { PipelineJobTable } from '@/features/pipeline/components/PipelineJobTable'
import { PipelinePager } from '@/features/pipeline/components/PipelinePager'
import { PipelineRerunDrawer } from '@/features/pipeline/components/PipelineRerunDrawer'
import { PipelineUploadDrawer } from '@/features/pipeline/components/PipelineUploadDrawer'
import { useJobPolling } from '@/features/pipeline/hooks/useJobPolling'
import { usePipelineVectorTarget } from '@/features/pipeline/hooks/usePipelineVectorTarget'
import {
  KnowledgeBaseLightCreateDialog,
} from '@/features/pipeline/components/KnowledgeBaseRuntime'
import { KBSettingsDialog } from '@/features/pipeline/components/KBSettingsDialog'
import {
  LIFECYCLE_TABS,
  asDocuments,
  detailTabOf,
  lifecycleMatch,
  type LifecycleFilter,
} from '@/features/pipeline/constants'
import '@/features/pipeline/pipeline.css'


/** LibraryRef → ref_key（provider::db::collection）。 */
function refKeyOf(r: { provider?: string; db?: string; collection: string }): string {
  return `${r.provider ?? ''}::${r.db ?? ''}::${r.collection}`
}

/** 知识库页（原型 knowledge-base.html 两态）：
 * 态 1 /pipeline/libraries —— 逻辑知识库卡片网格；
 * 态 2 /pipeline/libraries/:id —— 库内文档分页表格（16/页，R5 到达态 + 瞬时执行中覆盖）。
 *
 * 契约口径：
 * - 列表只以 knowledge_bases 为业务主键；Collection 是知识库运行时的物理资产，
 *   不在此页单独展示，避免同一资产被重复计数或把 GraphRAG 派生 Collection 误认为知识库。
 * - 兼容历史直链的 :id 仍使用 ref_key（provider::db::collection）；该页只承担存量
 *   文档处理入口，provider/db 只用于上传时定位实际物理资源。 */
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
  const { theme, toggle } = useTheme()

  const [createOpen, setCreateOpen] = useState(false)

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
        <LogicalKnowledgeBaseSection onCreateClick={() => setCreateOpen(true)} />
      </main>

      {/* 新建知识库（Weknora 直配：创建即同一套设置侧栏） */}
      <KBSettingsDialog open={createOpen} onClose={() => setCreateOpen(false)} />

    </>
  )
}


/* ================= 态 2 · 库内文档分页表格 ================= */

function LibraryDocsView({ libId }: { libId: string }) {
  const navigate = useNavigate()
  const { theme, toggle } = useTheme()

  // 态 2 :id = ref_key（provider::db::collection）；旧 collection-only / 缺
  // provider·db 的链接回落到当前解析的向量库实例（不再用 ''/'default' 猜测值）
  const { provider: resolvedProvider, db: resolvedDb } = usePipelineVectorTarget()
  const rawKey = decodeURIComponent(libId)
  const parts = rawKey.split('::')
  const legacy = parts.length !== 3 || !parts[0] || !parts[1]
  const refProvider = legacy ? resolvedProvider : parts[0]
  const refDb = legacy ? resolvedDb : parts[1]
  const refCollection = parts.length === 3 ? parts[2] : rawKey
  const libraryName = refCollection

  const [filter, setFilter] = useState<LifecycleFilter>('all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE)

  /* 瞬时进度轮询（1s→10s 退避 + 页面隐藏暂停）：
   * activeFlag 由上一帧数据推导（useEffect 回写），refetchInterval 随之联动。 */
  const [activeFlag, setActiveFlag] = useState(false)
  const poll = useJobPolling(activeFlag)

  // 文档列表仅按 collection 服务端过滤（provider 命名漂移容错，见文件头契约口径）
  const docsQuery = useListPipelineDocuments(
    { page, size: pageSize, collection: refCollection },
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
                {docsQuery.isError && (
                  <tr>
                    <td colSpan={8}>
                      <div className="empty">
                        <div className="e-t">文档列表加载失败</div>
                        <p>{apiErrorMessage(docsQuery.error)}</p>
                        <button className="btn sm" onClick={() => void docsQuery.refetch()}>
                          <RefreshCw className="ic-sm ic" />
                          重试
                        </button>
                      </div>
                    </td>
                  </tr>
                )}
                {!docsQuery.isError && visible.length === 0 && !docsQuery.isLoading && (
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
            onSize={(s) => { setPageSize(s); setPage(1) }}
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


/** 逻辑知识库区（资源绑定改造）：每张卡 = knowledge_bases 行——
 * 加工运行时（嵌入模型/向量存储实例）、图谱运行时（未启用显示「未配置」）、
 * 数据资产概要。连接实例仅显示业务名称，不展示 host/密码等连接细节。 */
function LogicalKnowledgeBaseSection({ onCreateClick }: { onCreateClick: () => void }) {
  const navigate = useNavigate()
  const [manageId, setManageId] = useState<number | null>(null)
  const knowledgeBases = useListKnowledgeBases()
  const rows = knowledgeBases.data?.data ?? []

  if (knowledgeBases.isLoading) {
    return (
      <section>
        <div className="card"><div className="card-b">加载逻辑知识库…</div></div>
      </section>
    )
  }
  return (
    <section>
      <div className="spread" style={{ marginBottom: 8 }}>
        <h2 style={{ fontSize: 15, fontWeight: 600 }}>逻辑知识库（运行时绑定）</h2>
      </div>
      <div className="kb-grid">
        {rows.map((kb) => (
          <article
            className="card kb-card"
            key={kb.id}
            onClick={(e) => {
              if (e.target instanceof Element && e.target.closest('button, a, .dropdown')) return
              navigate(`/pipeline/kb/${kb.id}`)
            }}
          >
            <div className="card-b">
              <div className="spread">
                <h3 className="truncate">{kb.name}</h3>
                <span className={kb.status === 'ready' ? 'badge ok' : 'badge'}>
                  <span className="dot" />
                  {kb.status === 'ready' ? '就绪' : kb.status === 'provisioning' ? '资源准备中' : kb.status}
                </span>
              </div>
              <div className="mini">
                <span>
                  <FileText className="ic-sm ic" />
                  文档<b className="num">{kb.document_count}</b>
                </span>
                <span>
                  <Layers className="ic-sm ic" />
                  分块<b className="num">{(kb.chunk_count ?? 0).toLocaleString()}</b>
                </span>
                <span>
                  <Cpu className="ic-sm ic" />
                  {kb.embedding_model ?? '未绑定嵌入'}
                </span>
              </div>
              <div className="mini">
                <span>嵌入 {kb.embedding_model ?? '—'}</span>
                <span>向量库 {kb.vector_store_name ?? '—'}</span>
              </div>
              <div className="mini">
                <span>
                  <Network className="ic-sm ic" />
                  图谱 {kb.graph_store_name ? kb.graph_store_name : '未配置'}
                </span>
              </div>
            </div>
            <div className="kb-foot row" style={{ gap: 8 }}>
              <button className="btn sm kb-enter" onClick={() => navigate(`/pipeline/kb/${kb.id}`)}>
                <ArrowRight className="ic-sm ic" />
                进入工作台
              </button>
              <button className="btn sm" onClick={() => setManageId(kb.id ?? 0)}>管理配置</button>
            </div>
          </article>
        ))}
        {knowledgeBases.isError ? (
          <div className="empty kb-grid-message">
            <div className="e-t">知识库列表加载失败</div>
            <p>{apiErrorMessage(knowledgeBases.error)}</p>
            <button className="btn sm" onClick={() => void knowledgeBases.refetch()}>
              <RefreshCw className="ic-sm ic" />
              重试
            </button>
          </div>
        ) : null}
        {!knowledgeBases.isError && rows.length === 0 ? (
          <div className="empty kb-grid-message">
            <div className="e-t">暂无逻辑知识库</div>
            <p>创建知识库时直配嵌入模型、向量库与解析规则；首个可索引文档进入时懒建物理 Collection。</p>
          </div>
        ) : null}
        <KBSettingsDialog open={manageId != null} onClose={() => setManageId(null)} kbId={manageId ?? undefined} />
        <article className="card kb-card kb-card-new" onClick={onCreateClick}>
          <div className="card-b" style={{ display: 'grid', placeItems: 'center', minHeight: 140 }}>
            <button className="btn ghost">
              <Plus className="ic-sm ic" />
              新建逻辑知识库
            </button>
          </div>
        </article>
      </div>
    </section>
  )
}
