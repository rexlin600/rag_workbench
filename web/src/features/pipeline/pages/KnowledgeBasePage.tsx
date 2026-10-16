import { Link, useNavigate, useParams } from 'react-router'
import {
  ArrowRight,
  ChevronLeft,
  Eye,
  History,
  Moon,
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
import { useJobPolling } from '@/features/pipeline/hooks/useJobPolling'
import { usePipelineVectorTarget } from '@/features/pipeline/hooks/usePipelineVectorTarget'
import { KBSettingsDialog } from '@/features/pipeline/components/KBSettingsDialog'
import { KnowledgeBaseLightCreateDialog } from '@/features/pipeline/components/KnowledgeBaseRuntime'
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
  const navigate = useNavigate()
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
            <p className="sub">知识库是文档、索引和加工配置的业务边界；资源在知识库设置中按需绑定。</p>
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
        <LogicalKnowledgeBaseSection />
      </main>

      <KnowledgeBaseLightCreateDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onCreated={(kbId) => navigate(`/pipeline/kb/${kbId}`)}
      />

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
            <button className="btn primary" onClick={() => navigate('/pipeline/libraries')} title="上传已迁移至知识库工作台">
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
                      <button className="op-link" title="重跑（知识库工作台）" onClick={() => navigate('/pipeline/libraries')}>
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

      <PipelineDeleteDocDialog
        open={deleteDoc != null}
        onClose={() => setDeleteDoc(null)}
        doc={deleteDoc}
      />
    </>
  )
}


/** 知识库分页查询页：以知识库为业务边界展示状态、资源摘要与数据资产，
 * 不暴露连接详情。筛选条件和页码直接传给服务端。 */
function LogicalKnowledgeBaseSection() {
  const navigate = useNavigate()
  const [manageId, setManageId] = useState<number | null>(null)
  const [keyword, setKeyword] = useState('')
  const [status, setStatus] = useState('all')
  const [kbType, setKbType] = useState('all')
  const [query, setQuery] = useState({ keyword: '', status: 'all', kbType: 'all' })
  const [page, setPage] = useState(1)
  const pageSize = 12
  const knowledgeBases = useListKnowledgeBases({
    page,
    size: pageSize,
    keyword: query.keyword.trim() || undefined,
    status: query.status === 'all' ? undefined : query.status,
    kb_type: query.kbType === 'all' ? undefined : query.kbType,
  })
  const pageData = knowledgeBases.data?.data
  const rows = pageData?.items ?? []
  const total = pageData?.total ?? 0
  const currentPage = pageData?.page ?? page
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const readyCount = rows.filter((kb) => kb.status === 'ready').length
  const queryableDocuments = rows
    .filter((kb) => kb.status === 'ready')
    .reduce((sum, kb) => sum + (kb.document_count ?? 0), 0)
  const health = rows.length ? `${((readyCount / rows.length) * 100).toFixed(1)}%` : '—'
  const applyQuery = () => {
    setQuery({ keyword, status, kbType })
    setPage(1)
  }

  const statusMeta = (value: string) => {
    if (value === 'ready') return { label: '就绪', tone: 'ok' }
    if (value === 'provisioning') return { label: '资源准备中', tone: 'info' }
    if (value === 'migrating') return { label: '迁移中', tone: 'warn' }
    if (value === 'draft') return { label: '待配置', tone: 'neutral' }
    if (value === 'error') return { label: '需处理', tone: 'err' }
    return { label: value || '未知', tone: 'neutral' }
  }

  if (knowledgeBases.isLoading) {
    return (
      <section>
        <div className="card"><div className="card-b">加载逻辑知识库…</div></div>
      </section>
    )
  }
  return (
    <section>
      <div className="kb-hero" aria-label="知识库统计">
        <div className="kb-hero-intro">
          <b>知识库工作台</b>
          <p>统一查看库级配置、文档状态和索引迁移，不展示物理连接信息。</p>
        </div>
        <div className="kb-hero-stat"><b>{total}</b><span>{query.status === 'all' ? '活跃知识库' : '匹配知识库'}</span></div>
        <div className="kb-hero-stat"><b>{queryableDocuments.toLocaleString()}</b><span>本页可查询文档</span></div>
        <div className="kb-hero-stat"><b>{health}</b><span>本页资源就绪率</span></div>
      </div>

      <div className="kb-filterbar" role="search" aria-label="知识库筛选">
        <input
          className="input"
          aria-label="搜索知识库"
          placeholder="搜索名称、标签或描述"
          value={keyword}
          onChange={(event) => setKeyword(event.target.value)}
          onKeyDown={(event) => { if (event.key === 'Enter') applyQuery() }}
        />
        <select className="select" aria-label="筛选知识库状态" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="all">全部状态</option>
          <option value="ready">就绪</option>
          <option value="draft">待配置</option>
          <option value="provisioning">资源准备中</option>
          <option value="migrating">迁移中</option>
          <option value="error">需处理</option>
        </select>
        <select className="select" aria-label="筛选知识库类型" value={kbType} onChange={(event) => setKbType(event.target.value)}>
          <option value="all">全部类型</option>
          <option value="rag">RAG 检索</option>
        </select>
        <button type="button" className="btn" onClick={applyQuery}>筛选</button>
        <span className="kb-filter-result">共 {total} 个结果</span>
      </div>

      <div className="kb-grid">
        {rows.map((kb) => {
          const state = statusMeta(kb.status)
          const vectorAndEmbedding = [kb.embedding_model, kb.vector_store_name].filter(Boolean).join(' · ') || '待配置'
          const storageAndGraph = [kb.storage_name, kb.graph_store_name].filter(Boolean).join(' · ') || '待配置'
          return (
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
                <span className={cn('badge', state.tone)}><span className="dot" />{state.label}</span>
              </div>
              <div className="kb-tags">
                <span>RAG 检索</span>
                {kb.index_strategy === 'rag_hybrid' ? <span>混合检索</span> : null}
                {kb.graph_store_name ? <span>知识图谱</span> : null}
                {kb.status === 'draft' ? <span>待配置</span> : null}
              </div>
              <div className="kb-rule" />
              <dl className="kb-summary">
                <div><dt>嵌入 / 向量库</dt><dd title={vectorAndEmbedding}>{vectorAndEmbedding}</dd></div>
                <div><dt>文件 / 图数据库</dt><dd title={storageAndGraph}>{storageAndGraph}</dd></div>
                <div><dt>文档 / 可查询</dt><dd>{kb.document_count ?? 0} / {kb.status === 'ready' ? kb.document_count ?? 0 : 0}</dd></div>
              </dl>
            </div>
            <div className="kb-foot">
              <button className="btn sm" onClick={() => navigate(`/pipeline/kb/${kb.id}`)}>
                <ArrowRight className="ic-sm ic" />进入工作台
              </button>
              <button className="btn sm" onClick={() => setManageId(kb.id)}>管理配置</button>
            </div>
          </article>
          )
        })}
        {knowledgeBases.isError ? (
          <div className="empty kb-grid-message">
            <div className="e-t">知识库列表加载失败</div>
            <p>{apiErrorMessage(knowledgeBases.error)}</p>
            <button className="btn sm" onClick={() => void knowledgeBases.refetch()}><RefreshCw className="ic-sm ic" />重试</button>
          </div>
        ) : null}
        {!knowledgeBases.isError && total === 0 && !knowledgeBases.isLoading ? (
          <div className="empty kb-grid-message">
            <div className="e-t">暂无知识库</div>
            <p>先创建知识库，再到工作台的「管理知识库配置」绑定资源；首个可索引文档进入时懒建物理 Collection。</p>
          </div>
        ) : null}
      </div>

      {!knowledgeBases.isError && total > 0 ? (
        <PipelinePager
          page={currentPage}
          size={pageSize}
          total={total}
          onPage={setPage}
          info={`第 ${currentPage} / ${totalPages} 页 · 共 ${total} 个知识库`}
        />
      ) : null}

      {manageId != null ? (
        <KBSettingsDialog open onClose={() => setManageId(null)} kbId={manageId} />
      ) : null}
    </section>
  )
}
