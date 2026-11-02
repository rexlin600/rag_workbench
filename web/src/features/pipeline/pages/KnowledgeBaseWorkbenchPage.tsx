/**
 * 知识库工作台（Workbench）：
 * 紧密围绕真实 API 数据流渲染，包含五个工作台 Tab：
 * 1. 概览：运行状态指标、资源就绪情况、当前生效配置摘要（模型/存储/图谱/解析）
 * 2. 文档：文档列表、到达态与索引进度、按条件筛选、文档操作（详情/重跑/取消/删除）
 * 3. 文档加工：当前 Attempt 事实上下文、执行流程 6 阶段、执行 Trace 时间轴
 * 4. 图谱构建：图谱批次管理、文档抽取与写入进度、当前图谱实体/关系概览
 * 5. 索引与迁移：Index Revision 历史、Active/Retiring 状态管理与迁移创建
 */
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  ExternalLink,
  GitBranch,
  Info,
  Layers,
  Network,
  Pause,
  Play,
  RotateCw,
  Settings2,
  SlidersHorizontal,
  Square,
  Upload,
  X,
  FileSearch, Scissors, Sparkles,
} from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { toast } from 'sonner'

import {
  useGetKnowledgeBase,
  useGetKnowledgeBaseConfig,
  useListKnowledgeBaseDocuments,
  useListKnowledgeBaseAttempts,
  useListKnowledgeBaseGraphBuilds,
  useStartKnowledgeBaseGraphBuild,
  usePauseKnowledgeBaseGraphBuild,
  useCancelKnowledgeBaseGraphBuild,
  useListKnowledgeBaseIndexRevisions,
  useUploadKnowledgeBaseDocument,
  useCancelKnowledgeBaseAttempt,
  useRetryKnowledgeBaseAttempt,
} from '@/api/generated/pipeline/pipeline'
import { apiErrorMessage } from '@/lib/apiError'
import { formatDate, formatDuration, formatRelativeTime } from '@/lib/format'
import { KBSettingsDialog } from '@/features/pipeline/components/KBSettingsDialog'
import { PipelinePager } from '@/features/pipeline/components/PipelinePager'
import { ToolbarSearch } from '@/components/mgmt-bits'
import { GraphExploreView } from '@/features/graph/pages/GraphExplorePage'
import '@/features/pipeline/pipeline.css'

const TABS = [
  { key: 'overview', label: '概览' },
  { key: 'documents', label: '文档' },
  { key: 'graph', label: '图谱构建' },
  { key: 'graph_explore', label: '图谱探索' },
  { key: 'indexes', label: '索引与迁移' },
] as const

const STAGE_LABEL_MAP: Record<string, string> = {
  source_stored: '文件落盘',
  parse: '解析',
  normalize: '标准化与分块',
  chunk: '标准化与分块',
  embed: '嵌入与向量写入',
  vector_index: '向量索引',
  queryable: '可查询',
  summary: '摘要生成',
  auto_tag: '自动标签',
  questions: '问题生成',
  graph_extract: '图谱实体抽取',
  graph_index: '图数据库写入',
}

export function Component() {
  const { id } = useParams()
  const kbId = Number(id)
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('overview')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [graphBuildOpen, setGraphBuildOpen] = useState(false)
  const [migrationOpen, setMigrationOpen] = useState(false)
  const [traceDoc, setTraceDoc] = useState<Record<string, any> | null>(null)

  // 核心数据获取
  const kbQuery = useGetKnowledgeBase(kbId, { query: { enabled: kbId > 0 } })
  const kbData = kbQuery.data?.data as Record<string, any> | undefined
  const configQuery = useGetKnowledgeBaseConfig(kbId, { query: { enabled: kbId > 0 } })
  const cfg = configQuery.data?.data as Record<string, any> | undefined

  const kbName = kbData?.name || `知识库 #${kbId}`
  const activeRev = cfg?.active_index_revision_id || kbData?.active_index_revision_id
  const activeRevText = activeRev ? `r${activeRev} active` : '未激活索引'
  const storageText = kbData?.storage_name || '本地存储'
  const kbTypeLabel = kbData?.kb_type === 'rag' || !kbData?.kb_type ? 'RAG 检索' : kbData.kb_type

  return (
    <div className="pl app-page">
      {/* 顶部面包屑与标题区 */}
      <header className="page-head" style={{ marginBottom: 16 }}>

        <div className="kb-head-card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, minWidth: 0 }}>
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: 10,
                background: 'color-mix(in oklab, var(--primary) 10%, var(--card))',
                border: '1px solid color-mix(in oklab, var(--primary) 22%, var(--border))',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--primary)',
                flexShrink: 0,
              }}
            >
              <Database style={{ width: 22, height: 22 }} />
            </div>

            <div style={{ minWidth: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <h1 style={{ margin: 0, fontSize: 20, fontWeight: 700, letterSpacing: '-0.02em', color: 'var(--foreground)' }}>
                  {kbName}
                </h1>
                {kbData?.status === 'ready' ? (
                  <span className="status ok" style={{ fontSize: 11.5, padding: '2px 8px' }}>就绪</span>
                ) : kbData?.status === 'draft' ? (
                  <span className="status warn" style={{ fontSize: 11.5, padding: '2px 8px' }}>草稿</span>
                ) : (
                  <span className="status" style={{ fontSize: 11.5, padding: '2px 8px' }}>{kbData?.status || '就绪'}</span>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 6, flexWrap: 'wrap' }}>
                <span className="kb-meta-chip">
                  <Cpu className="ic ic-xs" /> {kbTypeLabel}
                </span>
                <span className="kb-meta-chip">
                  <Layers className="ic ic-xs" /> {activeRev ? `活跃索引 r${activeRev}` : '未激活索引'}
                </span>
                <span className="kb-meta-chip">
                  <Database className="ic ic-xs" /> {storageText}
                </span>
                {kbData?.description && (
                  <span className="sub" style={{ fontSize: 12, marginLeft: 2 }} title={kbData.description}>
                    · {kbData.description}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="actions" style={{ flexShrink: 0, display: 'flex', gap: 10 }}>
            <button
              type="button"
              className="btn"
              onClick={() => setSettingsOpen(true)}
            >
              <Settings2 className="ic ic-sm" /> 知识库配置
            </button>
            <button
              type="button"
              className="btn primary"
              onClick={() => setUploadOpen(true)}
            >
              <Upload className="ic ic-sm" /> 上传文档
            </button>
          </div>
        </div>
      </header>

      {/* 工作台五标签页签导航 */}
      <nav className="work-nav" aria-label="知识库工作台标签">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            className={tab === t.key ? 'active' : ''}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {/* 主工作区视图 */}
      <main className="content kb-workbench-content">
        {tab === 'documents' && (
          <DocumentsTab
            kbId={kbId}
            onUpload={() => setUploadOpen(true)}
            onOpenTrace={(doc) => setTraceDoc(doc)}
          />
        )}
        {tab === 'graph' && (
          <GraphTab
            kbId={kbId}
            kbData={kbData}
            cfg={cfg}
            onOpenBuildDialog={() => setGraphBuildOpen(true)}
            onManage={() => setSettingsOpen(true)}
            onOpenTrace={(doc) => setTraceDoc(doc)}
            onUpload={() => setUploadOpen(true)}
            onSwitchToExplore={() => setTab('graph_explore')}
          />
        )}
        {tab === 'graph_explore' && (
          <GraphExploreView
            collection={cfg?.graph?.graph_namespace || kbData?.name || String(kbId)}
            libraryName={kbName}
            embedded
            onSwitchToBuild={() => setTab('graph')}
          />
        )}
        {tab === 'indexes' && (
          <IndexesTab
            kbId={kbId}
            kbData={kbData}
            onOpenMigrationDialog={() => setMigrationOpen(true)}
          />
        )}
        {tab === 'overview' && (
          <OverviewTab
            kbId={kbId}
            kbData={kbData}
            cfg={cfg}
            onManage={() => setSettingsOpen(true)}
          />
        )}
      </main>

      {/* 对话框与抽屉 */}
      <KBSettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} kbId={kbId} />
      {uploadOpen && (
        <UploadDocumentModal
          open={uploadOpen}
          onClose={() => setUploadOpen(false)}
          kbId={kbId}
        />
      )}
      {graphBuildOpen && (
        <GraphBuildModal
          open={graphBuildOpen}
          onClose={() => setGraphBuildOpen(false)}
          kbId={kbId}
        />
      )}
      {migrationOpen && (
        <MigrationModal
          open={migrationOpen}
          onClose={() => setMigrationOpen(false)}
          kbId={kbId}
          cfg={cfg}
        />
      )}
      <DocumentTraceDrawer
        open={!!traceDoc}
        onClose={() => setTraceDoc(null)}
        kbId={kbId}
        document={traceDoc}
      />
    </div>
  )
}

/* =========================================================================
   Tab 1: 概览 (Overview) - 真实数据驱动
   ========================================================================= */

function OverviewTab({
  kbId,
  kbData,
  cfg,
  onManage,
}: {
  kbId: number
  kbData: Record<string, any> | undefined
  cfg: Record<string, any> | undefined
  onManage: () => void
}) {
  const docsQuery = useListKnowledgeBaseDocuments(kbId)
  const docs = (docsQuery.data?.data ?? []) as Array<Record<string, any>>

  // 覆盖率与失败统计
  const queryableCount = docs.filter((d) => d.query_state === 'queryable').length
  const failedCount = docs.filter((d) => d.query_state === 'failed').length
  const totalCount = docs.length

  // 最近加工文档
  const sortedDocs = useMemo(() => {
    return [...docs].sort((a, b) => {
      const ta = new Date(a.updated_at || 0).getTime()
      const tb = new Date(b.updated_at || 0).getTime()
      return tb - ta
    })
  }, [docs])
  const latestDoc = sortedDocs[0]
  const latestDocTitle = latestDoc?.title || '暂无加工记录'
  const latestDocTime = latestDoc?.updated_at ? formatRelativeTime(latestDoc.updated_at) : '—'

  // 模型配置
  const modelBindings = (cfg?.model_bindings ?? []) as Array<{ role: string; model_key?: string }>
  const embedBinding = modelBindings.find((m) => m.role === 'embedding')
  const rerankBinding = modelBindings.find((m) => m.role === 'rerank' || m.role === 'reranker')
  const summaryBinding = modelBindings.find((m) => m.role === 'summary')

  const embedModel = embedBinding?.model_key || kbData?.embedding_model || null
  const rerankModel = rerankBinding?.model_key || null
  const summaryModel = summaryBinding?.model_key || null

  // 存储与图数据库
  const storageName = kbData?.storage_name || '本地存储'
  const vectorStoreName = kbData?.vector_store_name || null
  const primaryCollection = kbData?.primary_collection as { collection_name?: string } | undefined
  const distanceMetric = cfg?.index?.distance_metric || 'COSINE'
  const isHybrid = kbData?.index_strategy === 'rag_hybrid'

  const graphEnabled = !!cfg?.graph?.enabled
  const graphStoreName = kbData?.graph_store_name || (graphEnabled ? 'Neo4j 实例' : null)
  const graphNamespace = graphEnabled ? `kb_${kbId}_r${cfg?.active_index_revision_id || 1}_graph` : '—'

  // 解析与分块
  const chunkStrategy = cfg?.processing?.chunk_strategy_code || 'simple'
  const chunkSize = cfg?.processing?.chunk_params?.chunk_size ?? 800
  const chunkOverlap = cfg?.processing?.chunk_params?.chunk_overlap ?? 80

  const activeRev = cfg?.active_index_revision_id || kbData?.active_index_revision_id

  // 知识库运行状态
  const isReady = kbData?.status === 'ready'
  const isMigrating = kbData?.status === 'migrating'
  const statusLabel = isReady ? '就绪' : isMigrating ? '迁移中' : kbData?.status === 'draft' ? '草稿' : (kbData?.status || '正常')

  return (
    <div className="overview">
      {/* 运行指标卡 */}
      <section className="overview-hero">
        <div className="overview-hero-head">
          <h2>
            <Activity className="ic ic-sm" style={{ color: 'var(--primary)' }} />
            运行概览
          </h2>
          <span className={`status ${isReady ? 'ok' : isMigrating ? 'info' : 'warn'}`}>
            {statusLabel}
          </span>
        </div>

        <div className="stat-strip">
          <div className="stat-strip-item">
            <div className="stat-label">
              <Layers className="ic ic-sm" />
              当前活跃索引
            </div>
            <div className="stat-val">
              {activeRev ? `r${activeRev}` : '—'}
              <span style={{ fontSize: 13, fontWeight: 500, color: 'var(--muted-fg)', marginLeft: 6 }}>
                {activeRev ? '已激活' : '等待首个索引'}
              </span>
            </div>
            <div className="stat-hint">
              {cfg?.config_revision ? `配置代次 v${cfg.config_revision}` : '默认初始配置'}
            </div>
          </div>

          <div className="stat-strip-item">
            <div className="stat-label">
              <CheckCircle2 className="ic ic-sm" />
              可查询覆盖率
            </div>
            <div className="stat-val">
              {queryableCount}
              <span style={{ fontSize: 13, fontWeight: 500, color: 'var(--muted-fg)', marginLeft: 4 }}>
                / {totalCount} 文档
              </span>
            </div>
            <div className="stat-hint">
              {totalCount > 0 ? `${Math.round((queryableCount / totalCount) * 100)}% 文档可参与 RAG 问答` : '暂无文档入库'}
            </div>
          </div>

          <div className="stat-strip-item">
            <div className="stat-label">
              <Clock className="ic ic-sm" />
              最近加工文档
            </div>
            <div className="stat-val truncate" style={{ fontSize: 15 }} title={latestDocTitle}>
              {latestDocTitle}
            </div>
            <div className="stat-hint">
              {latestDoc ? `更新于 ${latestDocTime}` : '暂无加工记录'}
            </div>
          </div>

          <div className="stat-strip-item">
            <div className="stat-label">
              <AlertCircle className="ic ic-sm" style={{ color: failedCount > 0 ? 'var(--destructive)' : undefined }} />
              失败待处理
            </div>
            <div className="stat-val" style={{ color: failedCount > 0 ? 'var(--destructive)' : 'var(--foreground)' }}>
              {failedCount}
              <span style={{ fontSize: 13, fontWeight: 500, color: 'var(--muted-fg)', marginLeft: 4 }}>
                份文档
              </span>
            </div>
            <div className="stat-hint">
              {failedCount > 0 ? '需在文档列表重跑失败流程' : '全部加工流转顺畅'}
            </div>
          </div>
        </div>

        <div className="overview-notice">
          <Info className="ic ic-sm" style={{ color: 'var(--primary)', flexShrink: 0 }} />
          <span>文档主链索引完成后即进入可查询状态；摘要、标签与知识图谱抽取属于异步富化，不阻塞问答检索。</span>
        </div>
      </section>

      {/* 当前配置卡片 */}
      <section className="config-section">
        <div className="config-section-head">
          <div>
            <h2>
              <SlidersHorizontal className="ic ic-sm" style={{ color: 'var(--primary)' }} />
              当前配置
            </h2>
            <div className="sub">资源、解析、加工与图谱在同一页审阅；结构性变更可点击顶部「知识库配置」弹窗调整并走索引迁移。</div>
          </div>
        </div>

        <div className="config-quad">
          {/* 象限 1: 模型绑定 */}
          <div className="config-quad-cell">
            <div className="cell-title">
              <div className="cfg-cell-icon cfg-icon-purple">
                <Cpu className="ic ic-sm" />
              </div>
              <span>模型绑定</span>
              <span className="cfg-cell-tag cfg-cell-tag-purple">AI 模型驱动</span>
            </div>
            <div className="config-kv-list">
              <div className="config-kv-row">
                <span className="k">嵌入模型</span>
                <span className="v">
                  {embedModel ? (
                    <span className="cfg-pill cfg-pill-purple" title={embedModel}>
                      <code>{embedModel}</code>
                    </span>
                  ) : (
                    <span className="cfg-badge-muted">未绑定</span>
                  )}
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">重排模型</span>
                <span className="v">
                  {rerankModel ? (
                    <span className="cfg-pill cfg-pill-indigo" title={rerankModel}>
                      <code>{rerankModel}</code>
                    </span>
                  ) : (
                    <span className="cfg-badge-muted">未启用</span>
                  )}
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">摘要 / 抽取</span>
                <span className="v">
                  {summaryModel ? (
                    <span className="cfg-pill cfg-pill-fuchsia" title={summaryModel}>
                      <code>{summaryModel}</code>
                    </span>
                  ) : (
                    <span className="cfg-badge-muted">未绑定</span>
                  )}
                </span>
              </div>
            </div>
          </div>

          {/* 象限 2: 存储与索引 */}
          <div className="config-quad-cell">
            <div className="cell-title">
              <div className="cfg-cell-icon cfg-icon-blue">
                <Database className="ic ic-sm" />
              </div>
              <span>存储与索引</span>
              <span className="cfg-cell-tag cfg-cell-tag-blue">数据底座</span>
            </div>
            <div className="config-kv-list">
              <div className="config-kv-row">
                <span className="k">文件存储</span>
                <span className="v">
                  <span className="cfg-pill cfg-pill-sky">
                    <Database className="ic ic-xs" />
                    {storageName}
                  </span>
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">向量数据库</span>
                <span className="v">
                  {vectorStoreName ? (
                    <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                      <span className="cfg-pill cfg-pill-blue">{vectorStoreName}</span>
                      <span className="cfg-param-tag">{primaryCollection?.collection_name || '已生效'}</span>
                    </div>
                  ) : (
                    <span className="cfg-badge-muted">待配置</span>
                  )}
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">检索度量</span>
                <span className="v">
                  <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                    <span className="cfg-pill cfg-pill-cyan">{distanceMetric}</span>
                    <span className={`cfg-pill ${isHybrid ? 'cfg-pill-purple' : 'cfg-pill-blue'}`}>
                      {isHybrid ? '混合检索 (Hybrid)' : '向量检索 (Dense)'}
                    </span>
                  </div>
                </span>
              </div>
            </div>
          </div>

          {/* 象限 3: 图数据库绑定 */}
          <div className="config-quad-cell">
            <div className="cell-title">
              <div className="cfg-cell-icon cfg-icon-emerald">
                <Network className="ic ic-sm" />
              </div>
              <span>图数据库绑定</span>
              <span className="cfg-cell-tag cfg-cell-tag-emerald">拓扑图谱</span>
            </div>
            <div className="config-kv-list">
              <div className="config-kv-row">
                <span className="k">图数据库实例</span>
                <span className="v">
                  {graphStoreName ? (
                    <span className="cfg-pill cfg-pill-emerald">
                      <code>{graphStoreName}</code>
                    </span>
                  ) : (
                    <span className="cfg-badge-muted">未绑定</span>
                  )}
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">图命名空间</span>
                <span className="v">
                  {graphEnabled && graphNamespace !== '—' ? (
                    <span className="cfg-pill cfg-pill-teal">
                      <code>{graphNamespace}</code>
                    </span>
                  ) : (
                    <span className="cfg-badge-muted">—</span>
                  )}
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">实体关系抽取</span>
                <span className="v">
                  {graphEnabled ? (
                    <span className="cfg-pill cfg-pill-emerald">
                      <CheckCircle2 className="ic ic-xs" /> 已开启
                    </span>
                  ) : (
                    <span className="cfg-badge-muted">未启用</span>
                  )}
                </span>
              </div>
            </div>
          </div>

          {/* 象限 4: 解析路由与分块 */}
          <div className="config-quad-cell">
            <div className="cell-title">
              <div className="cfg-cell-icon cfg-icon-amber">
                <SlidersHorizontal className="ic ic-sm" />
              </div>
              <span>解析路由与分块</span>
              <span className="cfg-cell-tag cfg-cell-tag-amber">文本处理</span>
            </div>
            <div className="config-kv-list">
              <div className="config-kv-row">
                <span className="k">切块策略</span>
                <span className="v">
                  <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                    <span className="cfg-pill cfg-pill-amber">结构化长文 · {chunkStrategy}</span>
                    <span className="cfg-param-tag">{chunkSize} / {chunkOverlap}</span>
                  </div>
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">PDF 解析器</span>
                <span className="v">
                  <span className="cfg-pill cfg-pill-orange">
                    <code>pymupdf_loader</code>
                  </span>
                </span>
              </div>
              <div className="config-kv-row">
                <span className="k">表格解析器</span>
                <span className="v">
                  <span className="cfg-pill cfg-pill-rose">
                    <code>unstructured_excel_loader</code>
                  </span>
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}

/* =========================================================================
   Tab 2: 文档 (Documents) - 真实数据驱动
   ========================================================================= */

function DocumentsTab({
  kbId,
  onUpload,
  onOpenTrace,
}: {
  kbId: number
  onUpload: () => void
  onOpenTrace: (doc: Record<string, any>) => void
}) {
  const navigate = useNavigate()
  const docsQuery = useListKnowledgeBaseDocuments(kbId)
  const items = (docsQuery.data?.data ?? []) as Array<Record<string, any>>
  const cancel = useCancelKnowledgeBaseAttempt()
  const retry = useRetryKnowledgeBaseAttempt()
  const queryClient = useQueryClient()
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })

  const [keyword, setKeyword] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [folderFilter, setFolderFilter] = useState('all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)

  useEffect(() => {
    setPage(1)
  }, [keyword, statusFilter, folderFilter])

  // 提取可用文件夹
  const folders = useMemo(() => {
    const set = new Set<string>()
    items.forEach((item) => {
      if (item.folder_path) set.add(item.folder_path)
    })
    return Array.from(set)
  }, [items])

  const filtered = items.filter((d) => {
    if (keyword.trim()) {
      const match = String(d.title || '').toLowerCase().includes(keyword.toLowerCase()) ||
        String(d.folder_path || '').toLowerCase().includes(keyword.toLowerCase()) ||
        (Array.isArray(d.tags) && d.tags.some((t: string) => String(t).toLowerCase().includes(keyword.toLowerCase())))
      if (!match) return false
    }
    if (statusFilter !== 'all' && d.query_state !== statusFilter) return false
    if (folderFilter !== 'all' && d.folder_path !== folderFilter) return false
    return true
  })

  const paged = useMemo(() => {
    const start = (page - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, page, pageSize])

  return (
    <section>
      <div className="filterbar" style={{ display: 'flex', gap: 10, marginBottom: 14, flexWrap: 'wrap' }}>
        <ToolbarSearch
          value={keyword}
          onChange={setKeyword}
          placeholder="文件名、标签、来源"
          width={260}
        />
        <select
          className="select"
          style={{ width: 140 }}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="all">全部状态</option>
          <option value="queryable">可查询</option>
          <option value="building">加工中</option>
          <option value="failed">失败</option>
        </select>
        <select
          className="select"
          style={{ width: 140 }}
          value={folderFilter}
          onChange={(e) => setFolderFilter(e.target.value)}
        >
          <option value="all">全部文件夹</option>
          {folders.map((f) => (
            <option key={f} value={f}>{f}</option>
          ))}
        </select>
      </div>

      <div className="card table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>文档</th>
              <th>版本 / 来源</th>
              <th>索引状态</th>
              <th>图谱状态</th>
              <th>分块 / 向量</th>
              <th>最后活动</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {paged.map((d) => {
              const ext = String(d.file_extension || '').replace('.', '').toLowerCase() || 'txt'
              const tags = Array.isArray(d.tags) ? d.tags : []
              const isQueryable = d.query_state === 'queryable'
              const isBuilding = d.query_state === 'building'
              const isFailed = d.query_state === 'failed'

              return (
                <tr key={d.id}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <span className={`filetype ${ext}`}>
                        {ext.toUpperCase()}
                      </span>
                      <div>
                        <b>{d.title}</b>
                        <div className="sub" style={{ fontSize: 12, marginTop: 2 }}>
                          {d.folder_path || '/'} · 标签：{tags.length > 0 ? tags.join('、') : '通用'}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td>v{d.version_no ?? 1} · 本地上传</td>
                  <td>
                    {isQueryable ? (
                      <span className="status ok">可查询</span>
                    ) : isBuilding ? (
                      <div>
                        <span className="status info">加工中</span>
                        <div className="timeline active" style={{ width: 110, height: 4, marginTop: 6, borderRadius: 2 }}>
                          <i style={{ width: '60%', display: 'block', height: '100%', background: 'var(--primary)', borderRadius: 2 }} />
                        </div>
                      </div>
                    ) : isFailed ? (
                      <span className="status fail">解析失败</span>
                    ) : (
                      <span className="status">{d.query_state || '等待中'}</span>
                    )}
                  </td>
                  <td>
                    {d.graph_state === 'completed' ? (
                      <span className="status ok" style={{ fontSize: 11.5, padding: '2px 7px' }}>已构建</span>
                    ) : d.graph_state === 'running' ? (
                      <span className="status info" style={{ fontSize: 11.5, padding: '2px 7px' }}>抽取中</span>
                    ) : d.graph_state === 'failed' ? (
                      <span className="status fail" style={{ fontSize: 11.5, padding: '2px 7px' }}>失败</span>
                    ) : (
                      <span className="status" style={{ fontSize: 11.5, padding: '2px 7px' }}>未构建</span>
                    )}
                  </td>
                  <td>{d.chunk_count ?? 0} / {isQueryable ? d.chunk_count ?? 0 : '—'}</td>
                  <td>{formatRelativeTime(d.updated_at)}</td>
                  <td>
                    <div className="row-actions" style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                      <button
                        type="button"
                        className="btn small"
                        style={{ padding: '3px 8px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 4 }}
                        onClick={() => onOpenTrace(d)}
                        title="查看文档加工全流程与 Trace"
                      >
                        <Activity className="ic ic-xs" /> Trace
                      </button>

                      <button
                        type="button"
                        className="btn small ghost"
                        style={{ padding: '3px 8px', fontSize: 12 }}
                        onClick={() => navigate(`/pipeline/documents/${d.id}`)}
                      >
                        详情
                      </button>

                      {isBuilding && d.active_attempt_id && (
                        <button
                          type="button"
                          className="btn small danger"
                          style={{ padding: '3px 8px', fontSize: 12 }}
                          disabled={cancel.isPending}
                          onClick={() => {
                            cancel.mutate({ kbId, attemptId: d.active_attempt_id }, {
                              onSuccess: () => { toast.success('已取消加工'); refresh() },
                              onError: (e) => toast.error(apiErrorMessage(e)),
                            })
                          }}
                        >
                          取消
                        </button>
                      )}

                      {isFailed && d.active_attempt_id && (
                        <button
                          type="button"
                          className="btn small"
                          style={{ padding: '3px 8px', fontSize: 12 }}
                          disabled={retry.isPending}
                          onClick={() => {
                            retry.mutate({ kbId, attemptId: d.active_attempt_id, data: { from_stage: 'parse' } }, {
                              onSuccess: () => { toast.success('已从解析阶段重跑'); refresh() },
                              onError: (e) => toast.error(apiErrorMessage(e)),
                            })
                          }}
                        >
                          重跑
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>

        {items.length === 0 && (
          <div className="empty" style={{ padding: 48, textAlign: 'center' }}>
            <div className="e-t" style={{ fontSize: 16, fontWeight: 600 }}>暂无文档</div>
            <p className="sub" style={{ marginTop: 6 }}>上传第一个文档后将在此展示文档列表与分块状态。</p>
            <button type="button" className="btn primary" style={{ marginTop: 16 }} onClick={onUpload}>
              <Upload className="ic ic-sm" />立即上传文档
            </button>
          </div>
        )}

        {items.length > 0 && filtered.length === 0 && (
          <div className="empty" style={{ padding: 32, textAlign: 'center' }}>
            <div className="e-t">未找到符合筛选条件的文档</div>
            <p className="sub" style={{ marginTop: 4 }}>请清除或调整搜索关键字与过滤下拉选项。</p>
          </div>
        )}
      </div>

      {filtered.length > 0 && (
        <PipelinePager
          page={page}
          size={pageSize}
          total={filtered.length}
          onPage={setPage}
          onSize={setPageSize}
          info={`第 ${page} / ${Math.max(1, Math.ceil(filtered.length / pageSize))} 页 · 共 ${filtered.length} 篇文档`}
        />
      )}
    </section>
  )
}

/* =========================================================================
   抽屉组件: 文档加工全流程与 Trace (DocumentTraceDrawer)
   ========================================================================= */

function DocumentTraceDrawer({
  open,
  onClose,
  kbId,
  document,
}: {
  open: boolean
  onClose: () => void
  kbId: number
  document: Record<string, any> | null
}) {
  const attemptsQuery = useListKnowledgeBaseAttempts(kbId, { query: { enabled: open && kbId > 0 } })
  const attempts = (attemptsQuery.data?.data ?? []) as Array<Record<string, any>>
  const cancel = useCancelKnowledgeBaseAttempt()
  const retry = useRetryKnowledgeBaseAttempt()
  const queryClient = useQueryClient()
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })

  const docAttempts = useMemo(() => {
    if (!document) return []
    const matched = attempts.filter((a) => {
      if (document.active_attempt_id && a.id === document.active_attempt_id) return true
      if (document.current_version_id && a.document_version_id === document.current_version_id) return true
      return false
    })
    return matched.length > 0 ? matched : attempts
  }, [attempts, document])

  const [selectedAttemptId, setSelectedAttemptId] = useState<number | null>(null)

  const currentAttempt = useMemo(() => {
    if (selectedAttemptId) {
      const found = docAttempts.find((a) => a.id === selectedAttemptId)
      if (found) return found
    }
    if (document?.active_attempt_id) {
      const active = docAttempts.find((a) => a.id === document.active_attempt_id)
      if (active) return active
    }
    return docAttempts[0]
  }, [docAttempts, selectedAttemptId, document])

  if (!open) return null

  const stageRuns = (currentAttempt?.stage_runs ?? []) as Array<Record<string, any>>

  const flowSteps = [
    { key: 'source_stored', label: '文件落盘' },
    { key: 'parse', label: '解析' },
    { key: 'chunk', label: '标准化与分块' },
    { key: 'embed', label: '嵌入' },
    { key: 'vector_index', label: '向量索引' },
    { key: 'enrich', label: '富化与图谱' },
  ]

  const isRunning = currentAttempt?.status === 'running'

  return (
    <div className="drawer-overlay" onClick={onClose}>
      <aside className="drawer-panel" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 34,
                height: 34,
                borderRadius: 8,
                background: 'color-mix(in oklab, var(--primary) 10%, var(--card))',
                border: '1px solid color-mix(in oklab, var(--primary) 20%, var(--border))',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--primary)',
              }}
            >
              <Activity style={{ width: 18, height: 18 }} />
            </div>
            <div>
              <h2 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>
                加工流水与 Trace
              </h2>
              <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
                文档：{document?.title} · 版本 v{document?.version_no ?? 1}
              </p>
            </div>
          </div>
          <button type="button" className="btn ghost icon" onClick={onClose} aria-label="关闭">
            <X className="ic ic-sm" />
          </button>
        </div>

        <div className="drawer-body">
          {/* Attempt 概览与历史切换 */}
          <div className="card pad" style={{ background: 'var(--card)' }}>
            <div className="split" style={{ alignItems: 'flex-start' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <h3 style={{ margin: 0, fontSize: 15 }}>
                    {currentAttempt ? `Attempt #${currentAttempt.id}` : '暂无 Attempt 数据'}
                  </h3>
                  {currentAttempt && (
                    <span className={`status ${currentAttempt.status === 'succeeded' ? 'ok' : currentAttempt.status === 'running' ? 'info' : currentAttempt.status === 'failed' ? 'danger' : ''}`}>
                      {currentAttempt.status}
                    </span>
                  )}
                </div>
                <div className="sub" style={{ fontSize: 12, marginTop: 4 }}>
                  提交时间：{currentAttempt ? formatDate(currentAttempt.started_at || currentAttempt.created_at) : '—'}
                </div>
              </div>

              {docAttempts.length > 1 && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span className="sub" style={{ fontSize: 12 }}>历史尝试：</span>
                  <select
                    className="select"
                    value={currentAttempt?.id}
                    onChange={(e) => setSelectedAttemptId(Number(e.target.value))}
                    style={{ width: 140, fontSize: 12, padding: '4px 8px' }}
                  >
                    {docAttempts.map((a) => (
                      <option key={a.id} value={a.id}>
                        Attempt #{a.id} ({a.status})
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            {currentAttempt && (
              <dl className="attempt-facts" style={{ marginTop: 14 }}>
                <div>
                  <dt>索引修订</dt>
                  <dd>r{currentAttempt.index_revision_id ?? '—'} · active</dd>
                </div>
                <div>
                  <dt>文档版本</dt>
                  <dd>DocumentVersion #{currentAttempt.document_version_id ?? document?.current_version_id ?? '—'}</dd>
                </div>
                <div>
                  <dt>配置快照</dt>
                  <dd>config_revision {currentAttempt.config_revision ?? '—'} · 已冻结</dd>
                </div>
                <div>
                  <dt>Fencing Token</dt>
                  <dd className="mono">{currentAttempt.fencing_token ? `${String(currentAttempt.fencing_token).slice(0, 10)}…` : '—'}</dd>
                </div>
              </dl>
            )}
          </div>

          {currentAttempt ? (
            <>
              {/* 6 步流程阶段计算 */}
              <section className="card flow-card" aria-label="加工流程">
                <div className="split">
                  <div>
                    <h3 style={{ fontSize: 14, fontWeight: 600 }}>加工流程 (DAG)</h3>
                    <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
                      主链完成后即可查询；图谱和摘要作为后续富化并行运行。
                    </p>
                  </div>
                  <span className={`status ${isRunning ? 'info' : currentAttempt.status === 'succeeded' ? 'ok' : currentAttempt.status === 'failed' ? 'danger' : ''}`}>
                    {currentAttempt.status}
                  </span>
                </div>

                <div className="process-flow">
                  {flowSteps.map((step, idx) => {
                    const run = stageRuns.find((r) => r.stage === step.key || (step.key === 'enrich' && ['summary', 'auto_tag', 'graph_extract'].includes(r.stage)))
                    const isDone = run?.status === 'succeeded'
                    const isActive = run?.status === 'running'
                    const isErr = run?.status === 'failed'

                    return (
                      <div key={step.key} className={`flow-step ${isDone ? 'done' : isActive ? 'active' : ''}`}>
                        <span className="flow-dot">{idx + 1}</span>
                        <b>{step.label}</b>
                        <small>
                          {isDone ? '完成' : isActive ? `${run?.progress ?? 0}%` : isErr ? '失败' : '等待'}
                        </small>
                      </div>
                    )
                  })}
                </div>
              </section>

              {/* 执行 Trace 时间轴 */}
              <section className="card trace-card" aria-label="执行 Trace">
                <div className="trace-head">
                  <div>
                    <h3 style={{ fontSize: 14, fontWeight: 600 }}>执行 Trace 阶段明细</h3>
                    <p>按时间记录本次 Attempt 的阶段运行；包含各步骤耗时与状态。</p>
                  </div>
                </div>

                <ol className="trace-list">
                  {stageRuns.map((r, i) => {
                    const duration = r.started_at && r.finished_at
                      ? formatDuration((new Date(r.finished_at).getTime() - new Date(r.started_at).getTime()) / 1000)
                      : ''
                    const stageName = STAGE_LABEL_MAP[r.stage] || r.stage
                    const isDone = r.status === 'succeeded'
                    const isRunningStage = r.status === 'running'
                    const isErr = r.status === 'failed'

                    return (
                      <li key={i} className={`trace-entry ${isDone ? 'done' : isRunningStage ? 'active' : isErr ? 'err' : 'pending'}`}>
                        <time className="trace-time">
                          {r.started_at ? formatRelativeTime(r.started_at) : '等待'}<br />
                          {duration ? `+ ${duration}` : ''}
                        </time>
                        <div className="trace-rail"><i className="trace-dot" /></div>
                        <div className="trace-body">
                          <div className="trace-title">
                            <b>{stageName}</b>
                            <span className={`status ${isDone ? 'ok' : isRunningStage ? 'info' : isErr ? 'fail' : ''}`}>
                              {isDone ? '完成' : isRunningStage ? '运行中' : isErr ? '失败' : '待执行'}
                            </span>
                          </div>
                          <p className="sub" style={{ marginTop: 4, fontSize: 12 }}>
                            {r.error_code ? `错误码: ${r.error_code}` : `阶段任务 ${r.stage} 已就绪。`}
                          </p>
                          <div className="trace-metadata">
                            <span>阶段：{r.stage}</span>
                            {r.progress != null && <span>进度：{r.progress}%</span>}
                          </div>
                        </div>
                      </li>
                    )
                  })}

                  {stageRuns.length === 0 && (
                    <li style={{ padding: '24px 0', textAlign: 'center', color: 'var(--muted-fg)', fontSize: 13 }}>
                      暂无阶段运行记录
                    </li>
                  )}
                </ol>
              </section>
            </>
          ) : (
            <div style={{ textAlign: 'center', padding: '40px 16px' }}>
              <Layers className="ic" style={{ width: 36, height: 36, margin: '0 auto 10px', color: 'var(--muted-fg)' }} />
              <div style={{ fontSize: 15, fontWeight: 600 }}>暂无加工尝试记录</div>
              <p className="sub" style={{ marginTop: 6, fontSize: 13 }}>
                该文档尚未生成 Attempt 或处于排队等待中。
              </p>
            </div>
          )}
        </div>

        <div className="drawer-foot">
          {isRunning && currentAttempt && (
            <button
              type="button"
              className="btn danger"
              disabled={cancel.isPending}
              onClick={() => {
                cancel.mutate({ kbId, attemptId: currentAttempt.id }, {
                  onSuccess: () => { toast.success('已取消加工'); refresh() },
                  onError: (e) => toast.error(apiErrorMessage(e)),
                })
              }}
            >
              <Square className="ic ic-sm" /> 取消本次加工
            </button>
          )}

          {currentAttempt?.status === 'failed' && (
            <button
              type="button"
              className="btn"
              disabled={retry.isPending}
              onClick={() => {
                retry.mutate({ kbId, attemptId: currentAttempt.id, data: { from_stage: 'parse' } }, {
                  onSuccess: () => { toast.success('已从解析阶段重跑'); refresh() },
                  onError: (e) => toast.error(apiErrorMessage(e)),
                })
              }}
            >
              <Play className="ic ic-sm" /> 从失败阶段重跑
            </button>
          )}

          <button type="button" className="btn primary" onClick={onClose}>
            关闭
          </button>
        </div>
      </aside>
    </div>
  )
}

/* =========================================================================
   Tab 2: 图谱构建 (Graph) - 基于文档维度的图谱抽取与状态管理
   ========================================================================= */

function GraphTab({
  kbId,
  kbData: _kbData,
  cfg,
  onOpenBuildDialog,
  onManage,
  onOpenTrace,
  onUpload,
  onSwitchToExplore,
}: {
  kbId: number
  kbData: Record<string, any> | undefined
  cfg: Record<string, any> | undefined
  onOpenBuildDialog: () => void
  onManage?: () => void
  onOpenTrace: (doc: Record<string, any>) => void
  onUpload?: () => void
  onSwitchToExplore?: () => void
}) {
  const docsQuery = useListKnowledgeBaseDocuments(kbId)
  const docs = (docsQuery.data?.data ?? []) as Array<Record<string, any>>
  const buildsQuery = useListKnowledgeBaseGraphBuilds(kbId)
  const builds = (buildsQuery.data?.data ?? []) as Array<Record<string, any>>
  const start = useStartKnowledgeBaseGraphBuild()
  const pause = usePauseKnowledgeBaseGraphBuild()
  const cancel = useCancelKnowledgeBaseGraphBuild()
  const queryClient = useQueryClient()
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })

  const isGraphEnabled = !!cfg?.graph?.enabled
  const latestBuild = builds[0]

  // 基于文档列表聚合图谱统计数据
  const completedDocs = docs.filter((d) => d.graph_state === 'completed')
  const runningDocs = docs.filter((d) => d.graph_state === 'running' || d.graph_state === 'pending')
  const failedDocs = docs.filter((d) => d.graph_state === 'failed')

  const [keyword, setKeyword] = useState('')
  const [graphFilter, setGraphFilter] = useState('all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)

  useEffect(() => {
    setPage(1)
  }, [keyword, graphFilter])

  const filteredDocs = docs.filter((d) => {
    if (keyword.trim()) {
      const match =
        String(d.title || '').toLowerCase().includes(keyword.toLowerCase()) ||
        String(d.folder_path || '').toLowerCase().includes(keyword.toLowerCase())
      if (!match) return false
    }
    if (graphFilter !== 'all') {
      if (graphFilter === 'not_requested') {
        if (d.graph_state && d.graph_state !== 'not_requested') return false
      } else if (d.graph_state !== graphFilter) {
        return false
      }
    }
    return true
  })

  const pagedDocs = useMemo(() => {
    const start = (page - 1) * pageSize
    return filteredDocs.slice(start, start + pageSize)
  }, [filteredDocs, page, pageSize])

  const handleRetryFailed = () => {
    start.mutate({ kbId, data: { scope: 'failed_only', write_mode: 'merge' } }, {
      onSuccess: () => {
        toast.success('已创建失败文档重跑批次')
        refresh()
      },
      onError: (e) => toast.error(apiErrorMessage(e)),
    })
  }

  return (
    <div className="overview">
      <div className="split" style={{ alignItems: 'flex-start' }}>
        <div>
          <h2>图谱构建</h2>
          <p className="sub" style={{ marginTop: 4 }}>
            基于已入库文档管理实体与语义关系抽取；可实时查看各文档的图谱构建状态、抽取流水与历史批次。
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10, flexShrink: 0 }}>
          {isGraphEnabled ? (
            <>
              {onSwitchToExplore && (
                <button
                  type="button"
                  className="btn"
                  onClick={onSwitchToExplore}
                  title="探索当前知识库的知识图谱"
                >
                  <Network className="ic ic-sm" /> 探索图谱
                </button>
              )}
              {failedDocs.length > 0 && (
                <button
                  type="button"
                  className="btn"
                  disabled={start.isPending}
                  onClick={handleRetryFailed}
                  title="仅重跑最新批次中处理失败的文档"
                >
                  <RotateCw className="ic ic-sm" /> 重跑失败文档 ({failedDocs.length})
                </button>
              )}
              <button
                type="button"
                className="btn primary"
                disabled={start.isPending}
                onClick={onOpenBuildDialog}
              >
                <GitBranch className="ic ic-sm" /> 构建图谱
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn primary"
              onClick={onManage}
            >
              <Settings2 className="ic ic-sm" /> 开启知识图谱
            </button>
          )}
        </div>
      </div>

      {/* 顶部统计条 (统一采用 .overview-hero + .stat-strip 规范) */}
      <div className="overview-hero">
        <div className="stat-strip">
          <div className="stat-strip-item">
            <span className="stat-label">
              <Network className="ic ic-xs" /> 图谱状态
            </span>
            <span className="stat-val" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              {isGraphEnabled ? (
                <span className="status ok" style={{ fontSize: 13, padding: '2px 8px' }}>已启用</span>
              ) : (
                <span className="status" style={{ fontSize: 13, padding: '2px 8px' }}>未开启</span>
              )}
            </span>
            <span className="stat-hint">{cfg?.graph?.store_type || 'GraphRAG 实体网络'}</span>
          </div>

          <div className="stat-strip-item">
            <span className="stat-label">
              <CheckCircle2 className="ic ic-xs" /> 已构建图谱文档
            </span>
            <span className="stat-val">{completedDocs.length} / {docs.length}</span>
            <span className="stat-hint">
              {docs.length > 0 ? `覆盖率 ${Math.round((completedDocs.length / docs.length) * 100)}%` : '暂无文档'}
            </span>
          </div>

          <div className="stat-strip-item">
            <span className="stat-label">
              <Activity className="ic ic-xs" /> 抽取中 / 待重试
            </span>
            <span className="stat-val" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <span>{runningDocs.length}</span>
              <span style={{ fontSize: 13, fontWeight: 400, color: 'var(--muted-fg)' }}>/</span>
              <span style={{ color: failedDocs.length > 0 ? 'var(--danger)' : 'inherit' }}>{failedDocs.length} 失败</span>
            </span>
            <span className="stat-hint">
              {failedDocs.length > 0 ? '支持单篇重试或一键重跑' : '抽取状态正常'}
            </span>
          </div>

          <div className="stat-strip-item">
            <span className="stat-label">
              <Layers className="ic ic-xs" /> 累计构建批次
            </span>
            <span className="stat-val">{builds.length}</span>
            <span className="stat-hint">
              {latestBuild ? `最近批次 #${latestBuild.id}` : '暂无批次历史'}
            </span>
          </div>
        </div>

        <div className="overview-notice">
          <Info className="ic ic-sm" style={{ flexShrink: 0 }} />
          <span>
            知识图谱抽取与 RAG 向量检索双轨异步运行；无论单篇或全量图谱抽取是否完成，已有切片向量检索均正常对外提供服务。
          </span>
        </div>
      </div>

      {/* 若未开启知识图谱，展示轻量引导横幅，不阻断文档列表展示 */}
      {!isGraphEnabled && (
        <div
          className="overview-notice"
          style={{
            background: 'color-mix(in oklab, var(--warning) 10%, var(--card))',
            borderColor: 'color-mix(in oklab, var(--warning) 28%, var(--border))',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            padding: '12px 16px',
            borderRadius: 'var(--radius)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 13 }}>
            <AlertCircle className="ic ic-sm" style={{ color: 'var(--warning)', flexShrink: 0 }} />
            <span>
              当前知识库尚未开启知识图谱功能（未绑定图数据库）。您仍可在此查看各文档的处理流程与 Trace；若需抽取实体关系网络，请前往配置开启。
            </span>
          </div>
          {onManage && (
            <button
              type="button"
              className="btn small"
              style={{ flexShrink: 0, padding: '4px 12px', fontSize: 12.5 }}
              onClick={onManage}
            >
              <Settings2 className="ic ic-xs" /> 前往开启图谱
            </button>
          )}
        </div>
      )}

      {/* 主体区域: 始终渲染文档图谱列表与分页 */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* 文档图谱状态列表 */}
          <div className="filterbar" style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <ToolbarSearch
              value={keyword}
              onChange={setKeyword}
              placeholder="按文档名称搜索"
              width={260}
            />
            <select
              className="select"
              style={{ width: 160 }}
              value={graphFilter}
              onChange={(e) => setGraphFilter(e.target.value)}
            >
              <option value="all">全部图谱状态 ({docs.length})</option>
              <option value="completed">已构建图谱 ({completedDocs.length})</option>
              <option value="running">抽取中 ({runningDocs.length})</option>
              <option value="failed">抽取失败 ({failedDocs.length})</option>
              <option value="not_requested">未构建 ({docs.length - completedDocs.length - runningDocs.length - failedDocs.length})</option>
            </select>
          </div>

          <div className="card table-wrap">
            <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <div style={{ fontWeight: 600, fontSize: 14 }}>文档图谱列表</div>
              <span className="sub" style={{ fontSize: 12 }}>共 {docs.length} 篇文档 · {completedDocs.length} 篇已完成抽取</span>
            </div>
            <table className="tbl">
              <thead>
                <tr>
                  <th>文档</th>
                  <th>图谱构建状态</th>
                  <th>抽取信息</th>
                  <th>向量就绪</th>
                  <th>最后更新</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {pagedDocs.map((d) => {
                  const ext = String(d.file_extension || '').replace('.', '').toLowerCase() || 'txt'
                  const isCompleted = d.graph_state === 'completed'
                  const isRunning = d.graph_state === 'running' || d.graph_state === 'pending'
                  const isFailed = d.graph_state === 'failed'

                  return (
                    <tr key={d.id}>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                          <span className={`filetype ${ext}`}>
                            {ext.toUpperCase()}
                          </span>
                          <div>
                            <b>{d.title}</b>
                            <div className="sub" style={{ fontSize: 12, marginTop: 2 }}>
                              {d.folder_path || '/'} · v{d.version_no ?? 1}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td>
                        {isCompleted ? (
                          <span className="status ok" style={{ fontSize: 11.5, padding: '2px 8px' }}>
                            <CheckCircle2 className="ic ic-xs" /> 已构建
                          </span>
                        ) : isRunning ? (
                          <span className="status info" style={{ fontSize: 11.5, padding: '2px 8px' }}>
                            <RotateCw className="ic ic-xs" /> 抽取中
                          </span>
                        ) : isFailed ? (
                          <span className="status fail" style={{ fontSize: 11.5, padding: '2px 8px' }}>
                            <AlertCircle className="ic ic-xs" /> 抽取失败
                          </span>
                        ) : !isGraphEnabled ? (
                          <span className="status" style={{ fontSize: 11.5, padding: '2px 8px' }}>未开启图谱</span>
                        ) : (
                          <span className="status" style={{ fontSize: 11.5, padding: '2px 8px' }}>未构建</span>
                        )}
                      </td>
                      <td style={{ fontSize: 12.5, color: 'var(--muted-fg)' }}>
                        {isCompleted
                          ? '实体与语义拓扑关系已写入'
                          : isRunning
                            ? '正在提取实体与关系...'
                            : isFailed
                              ? '图谱抽取中断，可查看 Trace 或重跑'
                              : !isGraphEnabled
                                ? '图谱功能未启用，可在知识库配置中开启'
                                : '尚未发起图谱抽取'}
                      </td>
                      <td>
                        {d.query_state === 'queryable' ? (
                          <span className="status ok" style={{ fontSize: 11.5, padding: '2px 7px' }}>可检索</span>
                        ) : (
                          <span className="status" style={{ fontSize: 11.5, padding: '2px 7px' }}>{d.query_state || '等待中'}</span>
                        )}
                      </td>
                      <td style={{ fontSize: 12, color: 'var(--muted-fg)' }}>
                        {d.updated_at ? formatRelativeTime(d.updated_at) : '—'}
                      </td>
                      <td>
                        <div className="row-actions" style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                          <button
                            type="button"
                            className="btn small"
                            style={{ padding: '3px 8px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 4 }}
                            onClick={() => onOpenTrace(d)}
                            title="查看该文档的加工流水与图谱抽取 Trace"
                          >
                            <Activity className="ic ic-xs" /> Trace
                          </button>
                          {isFailed && (
                            <button
                              type="button"
                              className="btn small"
                              style={{ padding: '3px 8px', fontSize: 12 }}
                              onClick={handleRetryFailed}
                            >
                              重试
                            </button>
                          )}
                          {(!d.graph_state || d.graph_state === 'not_requested') && (
                            <button
                              type="button"
                              className="btn small primary"
                              style={{ padding: '3px 8px', fontSize: 12 }}
                              onClick={isGraphEnabled ? onOpenBuildDialog : onManage}
                              title={isGraphEnabled ? '构建该文档知识图谱' : '前往开启知识图谱'}
                            >
                              {isGraphEnabled ? '构建图谱' : '开启图谱'}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>

            {docs.length === 0 && (
              <div style={{ padding: '48px 16px', textAlign: 'center' }}>
                <GitBranch className="ic" style={{ width: 40, height: 40, margin: '0 auto 10px', color: 'var(--muted-fg)' }} />
                <div style={{ fontSize: 15, fontWeight: 600 }}>暂无入库文档</div>
                <p className="sub" style={{ marginTop: 6, fontSize: 13 }}>
                  请先上传文档，入库后即可在此发起知识图谱抽取并查看各阶段 Trace。
                </p>
                {onUpload && (
                  <button
                    type="button"
                    className="btn primary"
                    style={{ marginTop: 14 }}
                    onClick={onUpload}
                  >
                    <Upload className="ic ic-sm" /> 立即上传文档
                  </button>
                )}
              </div>
            )}

            {docs.length > 0 && filteredDocs.length === 0 && (
              <div style={{ padding: '32px 16px', textAlign: 'center' }}>
                <div style={{ fontSize: 14, fontWeight: 500 }}>未找到符合筛选条件的文档</div>
                <p className="sub" style={{ marginTop: 4, fontSize: 12 }}>请调整关键词或状态下拉筛选选项。</p>
              </div>
            )}
          </div>

          {filteredDocs.length > 0 && (
            <PipelinePager
              page={page}
              size={pageSize}
              total={filteredDocs.length}
              onPage={setPage}
              onSize={setPageSize}
              info={`第 ${page} / ${Math.max(1, Math.ceil(filteredDocs.length / pageSize))} 页 · 共 ${filteredDocs.length} 篇文档`}
            />
          )}

          {/* 批次构建历史折叠面板 */}
          {builds.length > 0 && (
            <div className="card table-wrap" style={{ marginTop: 8 }}>
              <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ fontWeight: 600, fontSize: 14, display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Layers className="ic ic-xs" /> 全局批次构建历史
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  {onSwitchToExplore ? (
                    <button
                      type="button"
                      className="btn small ghost"
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, padding: '3px 8px' }}
                      onClick={onSwitchToExplore}
                    >
                      <Network className="ic ic-xs" /> 探索当前图谱
                    </button>
                  ) : (
                    <Link
                      to="/graph/explore"
                      className="btn small ghost"
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, padding: '3px 8px' }}
                    >
                      <ExternalLink className="ic ic-xs" /> 前往图谱探索
                    </Link>
                  )}
                  <span className="sub" style={{ fontSize: 12 }}>共 {builds.length} 个历史批次</span>
                </div>
              </div>

              {latestBuild && latestBuild.status === 'running' && (
                <div style={{ padding: '12px 18px', background: 'var(--muted)', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span className="status info" style={{ fontSize: 12 }}>批次 #{latestBuild.id} 运行中</span>
                    <span className="sub" style={{ fontSize: 12 }}>
                      已完成 {latestBuild.document_stats?.succeeded ?? 0} / {latestBuild.document_count ?? 0} 篇文档
                    </span>
                  </div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      className="btn small"
                      disabled={pause.isPending}
                      onClick={() => {
                        pause.mutate({ kbId, buildId: latestBuild.id }, {
                          onSuccess: () => { toast.success('已暂停'); refresh() },
                          onError: (e) => toast.error(apiErrorMessage(e)),
                        })
                      }}
                    >
                      <Pause className="ic ic-xs" /> 暂停
                    </button>
                    <button
                      type="button"
                      className="btn small danger"
                      disabled={cancel.isPending}
                      onClick={() => {
                        cancel.mutate({ kbId, buildId: latestBuild.id }, {
                          onSuccess: () => { toast.success('已取消构建'); refresh() },
                          onError: (e) => toast.error(apiErrorMessage(e)),
                        })
                      }}
                    >
                      <Square className="ic ic-xs" /> 取消
                    </button>
                  </div>
                </div>
              )}

              <table className="tbl">
                <thead>
                  <tr>
                    <th>批次 ID</th>
                    <th>状态</th>
                    <th>构建范围</th>
                    <th>写入方式</th>
                    <th>成功 / 总计</th>
                    <th>发起时间</th>
                  </tr>
                </thead>
                <tbody>
                  {builds.map((b) => (
                    <tr key={b.id}>
                      <td>
                        <b>#{b.id}</b>
                      </td>
                      <td>
                        <span className={`status ${b.status === 'completed' ? 'ok' : b.status === 'running' ? 'info' : b.status === 'failed' ? 'danger' : ''}`}>
                          {b.status === 'completed' ? '已完成' : b.status === 'running' ? '运行中' : b.status === 'failed' ? '失败' : b.status}
                        </span>
                      </td>
                      <td>
                        {b.scope === 'all_queryable' ? '全部可查询' : b.scope === 'failed_only' ? '仅重跑失败' : b.scope}
                      </td>
                      <td>
                        {b.write_mode === 'merge' ? '增量合并' : '全量覆盖'}
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {b.document_stats?.succeeded ?? 0} / {b.document_count ?? 0}
                        {b.document_stats?.failed ? (
                          <span style={{ color: 'var(--danger)', marginLeft: 6 }}>
                            ({b.document_stats.failed} 失败)
                          </span>
                        ) : null}
                      </td>
                      <td style={{ fontSize: 12, color: 'var(--muted-fg)' }}>
                        {b.started_at ? formatRelativeTime(b.started_at) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
    </div>
  )
}

/* =========================================================================
   Tab 5: 索引与迁移 (Indexes) - 真实 Revision 数据驱动
   ========================================================================= */

function IndexesTab({
  kbId,
  kbData,
  onOpenMigrationDialog,
}: {
  kbId: number
  kbData: Record<string, any> | undefined
  onOpenMigrationDialog: () => void
}) {
  const revisionsQuery = useListKnowledgeBaseIndexRevisions(kbId)
  const revisions = (revisionsQuery.data?.data ?? []) as Array<Record<string, any>>

  return (
    <section>
      <div className="split" style={{ marginBottom: 14 }}>
        <div>
          <h2>索引与迁移</h2>
          <p className="sub">结构变更创建影子索引，验证后原子切换，旧索引保留到回滚窗口结束。</p>
        </div>
        <button type="button" className="btn primary" onClick={onOpenMigrationDialog}>
          创建迁移
        </button>
      </div>

      <div className="card table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>REVISION</th>
              <th>状态</th>
              <th>配置代次</th>
              <th>指纹</th>
              <th>激活时间</th>
            </tr>
          </thead>
          <tbody>
            {revisions.map((r) => {
              const isActive = r.state === 'active'
              const isRetiring = r.state === 'retiring'

              return (
                <tr key={r.id}>
                  <td>
                    <b>r{r.revision}</b>
                    <div className="sub" style={{ fontSize: 11.5 }}>
                      {isActive ? '当前 active' : isRetiring ? '旧索引' : '历史修订'}
                    </div>
                  </td>
                  <td>
                    <span className={`status ${isActive ? 'ok' : isRetiring ? 'warn' : ''}`}>
                      {r.state}
                    </span>
                  </td>
                  <td>v{r.config_revision ?? '—'}</td>
                  <td className="mono" style={{ fontSize: 12 }}>
                    {String(r.compatibility_fingerprint || '—').slice(0, 16)}…
                  </td>
                  <td>{r.activated_at ? formatDate(r.activated_at) : '—'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>

        {revisions.length === 0 && (
          <div style={{ padding: '40px 16px', textAlign: 'center' }}>
            <div style={{ fontSize: 15, fontWeight: 600 }}>暂无索引修订记录</div>
            <p className="sub" style={{ marginTop: 6, fontSize: 13 }}>
              保存知识库配置或首个文档入库后，系统将自动创建初始 Index Revision。
            </p>
          </div>
        )}
      </div>
    </section>
  )
}

/* =========================================================================
   弹窗 1: 上传文档 (Upload Document)
   ========================================================================= */

function UploadDocumentModal({
  open,
  onClose,
  kbId,
}: {
  open: boolean
  onClose: () => void
  kbId: number
}) {
  const [file, setFile] = useState<File | null>(null)
  const [chunkSize, setChunkSize] = useState('800')
  const [overlap, setOverlap] = useState('80')
  const [summary, setSummary] = useState(true)
  const [tagging, setTagging] = useState(true)
  const [graphExtract, setGraphExtract] = useState(true)

  const upload = useUploadKnowledgeBaseDocument()
  const queryClient = useQueryClient()

  if (!open) return null

  const handleUpload = async () => {
    if (!file) {
      toast.error('请选择文件')
      return
    }
    try {
      const form = new FormData()
      form.append('file', file)
      const overrides: Record<string, any> = {
        chunk: { chunk_size: Number(chunkSize), chunk_overlap: Number(overlap) },
        disable_summary: !summary,
        disable_graph: !graphExtract,
      }
      form.append('overrides_json', JSON.stringify(overrides))
      await upload.mutateAsync({ kbId, data: form } as never)
      toast.success('上传成功，文档已进入加工队列')
      void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })
      onClose()
    } catch (err) {
      toast.error(apiErrorMessage(err) || '上传失败')
    }
  }

  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="上传文档"
        className="flex w-[min(720px,94vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(720px,94vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">上传文档</SheetTitle>
            <p className="cell-sub" style={{ fontSize: 12, marginTop: 2 }}>
              文档可覆写已绑定的解析与加工参数，但不能临时更换嵌入模型、向量库或命名空间。
            </p>
          </div>
        </SheetHeader>

        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">
          {/* 上传拖放框 */}
          <div
            className="dropzone"
            onClick={() => document.getElementById('kb-file-input')?.click()}
          >
            <input
              id="kb-file-input"
              type="file"
              style={{ display: 'none' }}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <b>{file ? file.name : '点击选择文件，或拖入文件'}</b>
            <div className="sub" style={{ fontSize: 12 }}>
              支持 PDF、Office、Markdown、文本、CSV、JSON/JSONL · 单文件最大 100 MB
            </div>
          </div>

          {/* 解析配置 */}
          <details className="sec" open>
            <summary>
              <FileSearch className="ic ic-sm" style={{ color: 'var(--primary)' }} aria-hidden />
              <span className="sec-title">解析配置</span>
              <span className="cnt">继承 KB 默认</span>
            </summary>
            <div className="sec-b">
              <div className="form-2col">
                <div>
                  <label className="label">PDF 解析器</label>
                  <select className="select" defaultValue="pymupdf_loader">
                    <option value="pymupdf_loader">PyMuPDF（内置默认）</option>
                    <option value="unstructured_pdf_loader">Unstructured PDF（内置）</option>
                    <option value="pymupdf4llm_loader">PyMuPDF4LLM（内置）</option>
                  </select>
                </div>
                <div>
                  <label className="label">表格处理</label>
                  <select className="select" defaultValue="default">
                    <option value="default">Unstructured Excel · 首行表头</option>
                    <option value="sheets">每个 sheet 单独处理</option>
                  </select>
                </div>
              </div>
            </div>
          </details>

          {/* 切块覆写 */}
          <details className="sec">
            <summary>
              <Scissors className="ic ic-sm" style={{ color: 'var(--primary)' }} aria-hidden />
              <span className="sec-title">切块覆写</span>
              <span className="cnt">可选覆写 size / overlap</span>
            </summary>
            <div className="sec-b">
              <div className="form-2col">
                <div>
                  <label className="label">Chunk size</label>
                  <input className="input" value={chunkSize} onChange={(e) => setChunkSize(e.target.value)} />
                </div>
                <div>
                  <label className="label">Overlap</label>
                  <input className="input" value={overlap} onChange={(e) => setOverlap(e.target.value)} />
                </div>
              </div>
            </div>
          </details>

          {/* 富化覆写 */}
          <details className="sec">
            <summary>
              <Sparkles className="ic ic-sm" style={{ color: 'var(--primary)' }} aria-hidden />
              <span className="sec-title">富化覆写</span>
              <span className="cnt">异步 · 不阻塞可查询</span>
            </summary>
            <div className="sec-b" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
                <input type="checkbox" checked={summary} onChange={(e) => setSummary(e.target.checked)} />
                本文件生成摘要
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
                <input type="checkbox" checked={tagging} onChange={(e) => setTagging(e.target.checked)} />
                本文件自动标签
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
                <input type="checkbox" checked={graphExtract} onChange={(e) => setGraphExtract(e.target.checked)} />
                本文件进行图谱抽取
              </label>
            </div>
          </details>
        </div>

        <div className="drawer-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3">
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={!file || upload.isPending}
            onClick={() => void handleUpload()}
          >
            开始上传与加工
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}

/* =========================================================================
   弹窗 2: 构建知识图谱 (Graph Build)
   ========================================================================= */

function GraphBuildModal({
  open,
  onClose,
  kbId,
}: {
  open: boolean
  onClose: () => void
  kbId: number
}) {
  const start = useStartKnowledgeBaseGraphBuild()
  const queryClient = useQueryClient()
  const [scope, setScope] = useState<'all_queryable' | 'changed_only' | 'failed_only'>('all_queryable')
  const [writeMode, setWriteMode] = useState<'merge' | 'overwrite'>('merge')

  if (!open) return null

  const handleStart = () => {
    start.mutate({ kbId, data: { scope, write_mode: writeMode } }, {
      onSuccess: () => {
        toast.success('图谱构建批次已创建')
        void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })
        onClose()
      },
      onError: (e) => toast.error(apiErrorMessage(e)),
    })
  }

  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="构建知识图谱"
        className="flex w-[min(640px,92vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(640px,92vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">构建知识图谱</SheetTitle>
            <p className="cell-sub" style={{ fontSize: 12, marginTop: 2 }}>
              图谱构建只读取当前知识库已可查询的文档版本，并写入绑定的图数据库。
            </p>
          </div>
        </SheetHeader>

        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">
          <div className="field">
            <label className="label">构建范围</label>
            <select className="select" value={scope} onChange={(e) => setScope(e.target.value as any)}>
              <option value="all_queryable">全部可查询文档</option>
              <option value="failed_only">仅重跑失败文档</option>
            </select>
          </div>

          <div className="field">
            <label className="label">写入方式</label>
            <select className="select" value={writeMode} onChange={(e) => setWriteMode(e.target.value as any)}>
              <option value="merge">合并节点与关系（推荐）</option>
              <option value="overwrite">清空当前知识库命名空间后重建</option>
            </select>
          </div>

          <div className="notice">
            本操作独立异步执行，不会阻塞或影响向量 RAG 检索问答。
          </div>
        </div>

        <div className="drawer-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3">
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn primary" disabled={start.isPending} onClick={handleStart}>
            开始构建
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}

/* =========================================================================
   弹窗 3: 创建索引迁移 (Migration)
   ========================================================================= */

function MigrationModal({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  if (!open) return null
  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="创建索引迁移"
        className="flex w-[min(640px,92vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(640px,92vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">创建索引迁移</SheetTitle>
            <p className="cell-sub" style={{ fontSize: 12, marginTop: 2 }}>
              结构性变更不会覆盖正在使用的索引。
            </p>
          </div>
        </SheetHeader>

        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">
          <div className="notice">
            将创建影子 revision 和新的物理 Collection，对所有有效文档重建；验证通过后方可切换。
          </div>

          <div className="field">
            <label className="label">变更类型</label>
            <select className="select" defaultValue="model">
              <option value="model">更换嵌入模型</option>
              <option value="vector">更换向量数据库</option>
              <option value="chunk">修改切块策略</option>
            </select>
          </div>

          <div className="field">
            <label className="label">目标配置</label>
            <input className="input" placeholder="在“管理知识库配置”中保存新配置以发起自动迁移" disabled />
          </div>
        </div>

        <div className="drawer-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3">
          <button type="button" className="btn" onClick={onClose}>
            关闭
          </button>
          <button
            type="button"
            className="btn primary"
            onClick={() => {
              toast.info('可通过编辑知识库配置保存后自动创建影子索引迁移')
              onClose()
            }}
          >
            知道了
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}
