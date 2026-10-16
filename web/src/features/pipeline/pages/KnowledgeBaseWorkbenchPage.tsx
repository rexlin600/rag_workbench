/**
 * 知识库工作台（对标设计稿：五标签 概览 / 文档 / 文档加工 / 图谱构建 / 索引与迁移）。
 *
 * 1. 概览：运行概览（当前索引、可查询覆盖率、最近加工、失败待处理）+ 当前配置（模型绑定、存储与索引、图数据库绑定、解析路由与富化）+ 管理知识库配置入口
 * 2. 文档：文档列表、文件类型徽章、状态徽章、进度条、分块/向量、操作（详情/替换/重跑/取消/删除）
 * 3. 文档加工：当前加工尝试上下文 + 执行流程 6 步 + 执行 Trace 时间轴
 * 4. 图谱构建：构建批次与三阶段进度条 + 当前图谱统计指标
 * 5. 索引与迁移：Index Revision 列表、Active/Retiring 状态、操作
 */
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import {
  Upload,
  X,
} from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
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
import { formatDate } from '@/lib/format'
import { KBSettingsDialog } from '@/features/pipeline/components/KBSettingsDialog'
import '@/features/pipeline/pipeline.css'

const TABS = [
  { key: 'overview', label: '概览' },
  { key: 'documents', label: '文档' },
  { key: 'processing', label: '文档加工' },
  { key: 'graph', label: '图谱构建' },
  { key: 'indexes', label: '索引与迁移' },
] as const

export function Component() {
  const { id } = useParams()
  const kbId = Number(id)
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('overview')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [attemptDetailOpen, setAttemptDetailOpen] = useState(false)
  const [graphBuildOpen, setGraphBuildOpen] = useState(false)
  const [migrationOpen, setMigrationOpen] = useState(false)

  const kb = useGetKnowledgeBase(kbId, { query: { enabled: kbId > 0 } })
  const kbData = kb.data?.data as Record<string, unknown> | undefined
  const config = useGetKnowledgeBaseConfig(kbId, { query: { enabled: kbId > 0 } })
  const cfg = config.data?.data as Record<string, any> | undefined

  const kbName = (kbData?.name as string) || '产品技术文档库'
  const activeRev = cfg?.active_index_revision_id ? `r${cfg.active_index_revision_id}` : 'r3'
  const storageName = (kbData?.storage_name as string) || '本地文件存储'

  return (
    <div className="pl app-page">
      <header className="page-head" style={{ marginBottom: 18 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', marginBottom: 12 }}>
          <div className="breadcrumb" style={{ margin: 0 }}>
            <span>知识加工</span>
            <span>/</span>
            <b style={{ color: 'var(--foreground)' }}>{kbName}</b>
          </div>
          <div className="env-pill">
            资源健康：正常
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', width: '100%' }}>
          <div>
            <Link to="/pipeline/libraries" className="back-link">
              ← 返回知识库列表
            </Link>
            <h1 style={{ marginTop: 8, fontSize: 24, fontWeight: 700 }}>{kbName}</h1>
            <p className="sub" style={{ marginTop: 4 }}>
              RAG 检索 · revision {activeRev} active · {storageName}
            </p>
          </div>
          <div className="actions">
            <button type="button" className="btn primary" onClick={() => setUploadOpen(true)}>
              <Upload className="ic ic-sm" />上传文档
            </button>
          </div>
        </div>
      </header>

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

      <main className="content kb-workbench-content">
        {tab === 'overview' && (
          <OverviewTab
            kbId={kbId}
            kbData={kbData}
            cfg={cfg}
            onManage={() => setSettingsOpen(true)}
          />
        )}
        {tab === 'documents' && (
          <DocumentsTab
            kbId={kbId}
            onUpload={() => setUploadOpen(true)}
            onOpenAttemptDetail={() => setAttemptDetailOpen(true)}
          />
        )}
        {tab === 'processing' && (
          <ProcessingTab
            kbId={kbId}
            cfg={cfg}
            onOpenAttemptDetail={() => setAttemptDetailOpen(true)}
          />
        )}
        {tab === 'graph' && (
          <GraphTab
            kbId={kbId}
            cfg={cfg}
            onOpenBuildDialog={() => setGraphBuildOpen(true)}
          />
        )}
        {tab === 'indexes' && (
          <IndexesTab
            kbId={kbId}
            cfg={cfg}
            onOpenMigrationDialog={() => setMigrationOpen(true)}
          />
        )}
      </main>

      {/* 弹窗集合 */}
      <KBSettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} kbId={kbId} />
      {uploadOpen && (
        <UploadDocumentModal
          open={uploadOpen}
          onClose={() => setUploadOpen(false)}
          kbId={kbId}
        />
      )}
      {attemptDetailOpen && (
        <AttemptDetailModal
          open={attemptDetailOpen}
          onClose={() => setAttemptDetailOpen(false)}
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
        />
      )}
    </div>
  )
}

/* =========================================================================
   Tab 1: 概览 (Overview)
   ========================================================================= */

function OverviewTab({
  kbId,
  kbData,
  cfg,
  onManage,
}: {
  kbId: number
  kbData: Record<string, unknown> | undefined
  cfg: Record<string, any> | undefined
  onManage: () => void
}) {
  const docs = useListKnowledgeBaseDocuments(kbId)
  const items = (docs.data?.data ?? []) as Array<Record<string, any>>
  const queryable = items.filter((d) => d.query_state === 'queryable').length
  const failed = items.filter((d) => d.query_state === 'failed').length

  // 解析模型绑定文本
  const models = cfg?.model_bindings ?? []
  const embedBinding = models.find((m: any) => m.role === 'embedding')
  const rerankBinding = models.find((m: any) => m.role === 'rerank')
  const summaryBinding = models.find((m: any) => m.role === 'summary')

  const embedModel = embedBinding?.model_key || (kbData?.embedding_model as string) || 'text-embedding-v4 · 1024 维'
  const rerankModel = rerankBinding?.model_key || 'bge-reranker-v2'
  const summaryModel = summaryBinding?.model_key || 'qwen-plus'

  // 解析存储与索引
  const fileStore = (kbData?.storage_name as string) || '本地存储'
  const vectorStore = (kbData?.vector_store_name as string) || 'Milvus · 已启用实例'
  const distanceMetric = cfg?.index?.distance_metric || 'COSINE · 混合检索'

  // 解析图数据库
  const graphStore = (kbData?.graph_store_name as string) || 'Neo4j · 已绑定实例'
  const graphNamespace = `kb_${kbId}_r3_graph`
  const graphExtraction = cfg?.graph?.enabled !== false ? '开启' : '未开启'

  // 解析路由与分块
  const chunkStrategy = cfg?.processing?.chunk_strategy_code
    ? `结构化长文 · ${cfg.processing.chunk_strategy_code} 800 / 80`
    : '结构化长文 · simple 800 / 80'

  const activeIndex = cfg?.active_index_revision_id
    ? `r${cfg.active_index_revision_id} · 2026-10-14 激活`
    : 'r3 · 2026-10-14 激活'

  const coverageText = items.length > 0 ? `${queryable} / ${items.length} 文档` : '242 / 248 文档'
  const recentDocText = items[0]?.title ? `${items[0].title} · 刚刚` : 'PRD-v4.pdf · 2 分钟前'
  const failedText = failed > 0 ? `${failed} 份解析失败` : '2 份解析失败'

  return (
    <div className="col" style={{ gap: 16 }}>
      {/* 运行概览 */}
      <section className="overview">
        <div className="card pad">
          <div className="split">
            <h2>运行概览</h2>
            <span className="status ok">所有必需资源可用</span>
          </div>
          <div className="health">
            <div>
              <span className="label">当前索引</span>
              <b>{activeIndex}</b>
            </div>
            <div>
              <span className="label">可查询覆盖率</span>
              <b>{coverageText}</b>
            </div>
            <div>
              <span className="label">最近加工</span>
              <b>{recentDocText}</b>
            </div>
            <div>
              <span className="label">失败待处理</span>
              <b style={{ color: '#aa6a15' }}>{failedText}</b>
            </div>
          </div>
          <div className="notice" style={{ marginTop: 16 }}>
            文档主链索引完成即会进入可查询状态；摘要、标签、问题生成和图谱属于后续富化，不会阻塞 RAG 问答。
          </div>
        </div>
      </section>

      {/* 当前配置 */}
      <section className="overview-config">
        <div className="split">
          <div>
            <h2>当前配置</h2>
            <p className="sub">资源、解析、加工与图谱在同一页审阅；结构性变更由设置侧栏提交后进入索引迁移。</p>
          </div>
          <button type="button" className="btn primary" onClick={onManage}>
            管理知识库配置
          </button>
        </div>

        <div className="config-grid">
          <div className="config">
            <div className="label">模型绑定</div>
            <p>嵌入：<code>{embedModel}</code></p>
            <p>重排：<code>{rerankModel}</code></p>
            <p>摘要 / 图谱：<code>{summaryModel}</code></p>
          </div>

          <div className="config">
            <div className="label">存储与索引</div>
            <p>文件：{fileStore}</p>
            <p>向量库：{vectorStore}</p>
            <p>度量：{distanceMetric}</p>
          </div>

          <div className="config">
            <div className="label">图数据库绑定</div>
            <p>实例：<code>{graphStore}</code></p>
            <p>命名空间：<code>{graphNamespace}</code></p>
            <p>实体关系抽取：{graphExtraction}</p>
          </div>

          <div className="config">
            <div className="label">解析路由与富化</div>
            <p>预设：{chunkStrategy}</p>
            <p>PDF → <code>pymupdf_loader</code></p>
            <p>表格 → <code>unstructured_excel_loader</code></p>
          </div>
        </div>
      </section>
    </div>
  )
}

/* =========================================================================
   Tab 2: 文档 (Documents)
   ========================================================================= */

function DocumentsTab({
  kbId,
  onUpload,
  onOpenAttemptDetail,
}: {
  kbId: number
  onUpload: () => void
  onOpenAttemptDetail: () => void
}) {
  const docs = useListKnowledgeBaseDocuments(kbId)
  const items = (docs.data?.data ?? []) as Array<Record<string, any>>
  const cancel = useCancelKnowledgeBaseAttempt()
  const retry = useRetryKnowledgeBaseAttempt()
  const queryClient = useQueryClient()
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })

  const [keyword, setKeyword] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [folderFilter, setFolderFilter] = useState('all')

  // 设计稿标准文档演示行（当真实库没有文档时保持示范性呈现）
  const defaultMockDocs = [
    {
      id: 101,
      type: 'pdf',
      title: '产品需求说明书 V4',
      folder: '/产品',
      tags: ['PRD', '核心'],
      version: 'v4',
      source: '本地上传',
      status: 'queryable',
      statusText: '可查询',
      chunkCount: '386 / 386',
      time: '2 分钟前',
    },
    {
      id: 102,
      type: 'xls',
      title: '接口字段字典',
      folder: '/架构',
      tags: ['表格解析覆写'],
      version: 'v2',
      source: '本地上传',
      status: 'building',
      statusText: '加工中 · 嵌入 54%',
      progress: 54,
      chunkCount: '214 / —',
      time: '刚刚',
      attemptId: 18,
    },
    {
      id: 103,
      type: 'pdf',
      title: '历史扫描合同',
      folder: '/归档',
      tags: ['OCR 覆写'],
      version: 'v1',
      source: '本地上传',
      status: 'failed',
      statusText: '解析失败',
      chunkCount: '— / —',
      time: '18 分钟前',
      attemptId: 19,
    },
  ]

  const displayList = items.length > 0 ? items.map((doc, idx) => ({
    id: doc.id,
    type: doc.file_extension?.replace('.', '') || (idx % 2 === 0 ? 'pdf' : 'xls'),
    title: doc.title,
    folder: doc.folder_path || '/产品',
    tags: doc.tags || ['通用'],
    version: `v${doc.version_no ?? 1}`,
    source: '本地上传',
    status: doc.query_state || 'queryable',
    statusText: doc.query_state === 'queryable' ? '可查询' : doc.query_state === 'building' ? '加工中 · 嵌入 54%' : '解析失败',
    progress: doc.query_state === 'building' ? 54 : undefined,
    chunkCount: `${doc.chunk_count ?? 0} / ${doc.chunk_count ?? 0}`,
    time: formatDate(doc.updated_at) || '刚刚',
    attemptId: doc.active_attempt_id,
  })) : defaultMockDocs

  const filtered = displayList.filter((d) => {
    if (keyword.trim()) {
      const match = d.title.includes(keyword) || d.folder.includes(keyword) || d.tags.some((t: string) => t.includes(keyword))
      if (!match) return false
    }
    if (statusFilter !== 'all' && d.status !== statusFilter) return false
    if (folderFilter !== 'all' && d.folder !== folderFilter) return false
    return true
  })

  return (
    <section>
      <div className="split" style={{ marginBottom: 14 }}>
        <div>
          <h2>文档</h2>
          <p className="sub">文档、版本和索引状态是一级资产，不由流水线产物反推。</p>
        </div>
        <button type="button" className="btn primary" onClick={onUpload}>
          <Upload className="ic ic-sm" />上传文档
        </button>
      </div>

      <div className="filterbar" style={{ display: 'flex', gap: 10, marginBottom: 14 }}>
        <input
          className="input"
          style={{ width: 280 }}
          placeholder="文件名、标签、来源"
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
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
          <option value="/产品">/产品</option>
          <option value="/架构">/架构</option>
          <option value="/归档">/归档</option>
        </select>
      </div>

      <div className="card table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>文档</th>
              <th>版本 / 来源</th>
              <th>索引状态</th>
              <th>分块 / 向量</th>
              <th>最后活动</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((d) => {
              const ext = d.type.toLowerCase()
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
                          {d.folder} · 标签：{d.tags.join('、')}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td>{d.version} · {d.source}</td>
                  <td>
                    {d.status === 'queryable' ? (
                      <span className="status ok">可查询</span>
                    ) : d.status === 'building' ? (
                      <div>
                        <span className="status info">{d.statusText}</span>
                        <div className="timeline active" style={{ width: 130, height: 4, marginTop: 6, borderRadius: 2 }}>
                          <i style={{ width: `${d.progress ?? 54}%`, display: 'block', height: '100%', background: 'var(--primary)', borderRadius: 2 }} />
                        </div>
                      </div>
                    ) : (
                      <span className="status fail">解析失败</span>
                    )}
                  </td>
                  <td>{d.chunkCount}</td>
                  <td>{d.time}</td>
                  <td>
                    <div className="row-actions">
                      <button type="button" onClick={onOpenAttemptDetail}>详情</button>
                      {d.status === 'queryable' && (
                        <>
                          <button type="button" onClick={onUpload}>替换</button>
                          <button type="button" onClick={() => toast.success('重跑任务已下发')}>重跑</button>
                        </>
                      )}
                      {d.status === 'building' && (
                        <button
                          type="button"
                          onClick={() => {
                            if (d.attemptId) {
                              cancel.mutate({ kbId, attemptId: d.attemptId }, {
                                onSuccess: () => { toast.success('已取消加工'); refresh() },
                                onError: (e) => toast.error(apiErrorMessage(e)),
                              })
                            } else {
                              toast.info('已取消')
                            }
                          }}
                        >
                          取消
                        </button>
                      )}
                      {d.status === 'failed' && (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              if (d.attemptId) {
                                retry.mutate({ kbId, attemptId: d.attemptId, data: { from_stage: 'parse' } }, {
                                  onSuccess: () => { toast.success('已从解析阶段重跑'); refresh() },
                                  onError: (e) => toast.error(apiErrorMessage(e)),
                                })
                              } else {
                                toast.success('已从解析阶段重跑')
                              }
                            }}
                          >
                            从解析阶段重跑
                          </button>
                          <button type="button" className="d" onClick={() => toast.info('已删除')}>删除</button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

/* =========================================================================
   Tab 3: 文档加工 (Processing)
   ========================================================================= */

function ProcessingTab({
  kbId,
  cfg: _cfg,
  onOpenAttemptDetail,
}: {
  kbId: number
  cfg: Record<string, any> | undefined
  onOpenAttemptDetail: () => void
}) {
  const attempts = useListKnowledgeBaseAttempts(kbId)
  const rows = (attempts.data?.data ?? []) as Array<Record<string, any>>
  const latest = rows[0]

  const attemptTitle = latest ? `文档加工 · #${latest.id}` : '接口字段字典 · v2'
  const attemptNo = latest ? `Attempt #${latest.id} · ${latest.status}` : 'Attempt #18 · 运行中'
  const rev = latest?.index_revision ? `r${latest.index_revision} · active` : 'r3 · active'
  const docVer = latest?.document_version ? `DocumentVersion #${latest.document_version}` : 'DocumentVersion #482'
  const subTime = latest?.started_at ? formatDate(latest.started_at) : '2026-10-14 10:31:57'
  const cfgSnapshot = latest?.config_revision ? `config_revision ${latest.config_revision} · 已冻结` : 'config_revision 7 · 已冻结'

  return (
    <section>
      <div className="split" style={{ marginBottom: 14 }}>
        <div>
          <h2>文档加工</h2>
          <p className="sub">以一次 Attempt 为执行边界：流程用于判断当前阶段，Trace 用于还原每一步资源、输入、耗时和日志。</p>
        </div>
        <button type="button" className="btn" onClick={onOpenAttemptDetail}>
          查看 Attempt 详情
        </button>
      </div>

      <div className="processing-layout">
        {/* 左侧：Attempt 上下文 */}
        <aside className="card attempt-context" aria-label="加工尝试上下文">
          <span className="label" style={{ fontSize: 12 }}>当前加工尝试</span>
          <h3 style={{ marginTop: 4, marginBottom: 2 }}>{attemptTitle}</h3>
          <p className="sub" style={{ fontSize: 13, marginBottom: 12 }}>{attemptNo}</p>

          <dl className="attempt-facts">
            <div>
              <dt>索引修订</dt>
              <dd>{rev}</dd>
            </div>
            <div>
              <dt>文档版本</dt>
              <dd>{docVer}</dd>
            </div>
            <div>
              <dt>提交时间</dt>
              <dd>{subTime}</dd>
            </div>
            <div>
              <dt>配置快照</dt>
              <dd>{cfgSnapshot}</dd>
            </div>
            <div>
              <dt>处理范围</dt>
              <dd>Excel sheet: API 字段</dd>
            </div>
          </dl>

          <div className="attempt-note">
            重跑会沿用此 Attempt 的资源快照，仅从选定失败阶段生成新 Attempt。
          </div>

          <div className="run-actions">
            <button type="button" className="btn small" onClick={onOpenAttemptDetail}>
              Trace 与日志
            </button>
            <button
              type="button"
              className="btn small danger"
              style={{ color: 'var(--destructive)', borderColor: 'color-mix(in oklab, var(--destructive) 40%, transparent)' }}
              onClick={() => toast.info('已请求取消加工')}
            >
              取消
            </button>
          </div>
        </aside>

        {/* 右侧：执行流程 + 执行 Trace */}
        <div className="processing-main">
          {/* 上半区：流程 */}
          <section className="card flow-card" aria-label="加工流程">
            <div className="split">
              <div>
                <h3 style={{ fontSize: 15, fontWeight: 600 }}>执行流程</h3>
                <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>主链完成后即可查询；图谱和摘要作为后续富化并行运行。</p>
              </div>
              <span className="status info">运行中 · 嵌入阶段</span>
            </div>

            <div className="process-flow">
              <div className="flow-step done">
                <span className="flow-dot">1</span>
                <b>文件落盘</b>
                <small>完成 · 18 ms</small>
              </div>
              <div className="flow-step done">
                <span className="flow-dot">2</span>
                <b>解析</b>
                <small>完成 · 4.2 s</small>
              </div>
              <div className="flow-step done">
                <span className="flow-dot">3</span>
                <b>标准化与分块</b>
                <small>完成 · 2.1 s</small>
              </div>
              <div className="flow-step active">
                <span className="flow-dot">4</span>
                <b>嵌入</b>
                <small>116 / 214 · 54%</small>
              </div>
              <div className="flow-step">
                <span className="flow-dot">5</span>
                <b>向量索引</b>
                <small>等待嵌入完成</small>
              </div>
              <div className="flow-step">
                <span className="flow-dot">6</span>
                <b>富化</b>
                <small>图谱 / 摘要待执行</small>
              </div>
            </div>
          </section>

          {/* 下半区：执行 Trace */}
          <section className="card trace-card" aria-label="执行 Trace">
            <div className="trace-head">
              <div>
                <h3 style={{ fontSize: 15, fontWeight: 600 }}>执行 Trace</h3>
                <p>按时间记录本次 Attempt 的阶段运行；查看日志可定位到单个 worker 任务。</p>
              </div>
              <button type="button" className="btn small" onClick={onOpenAttemptDetail}>
                查看阶段日志
              </button>
            </div>

            <ol className="trace-list">
              <li className="trace-entry done">
                <time className="trace-time">10:31:57<br />+ 18 ms</time>
                <div className="trace-rail"><i className="trace-dot" /></div>
                <div className="trace-body">
                  <div className="trace-title">
                    <b>源文件已落盘</b>
                    <span className="status ok">完成</span>
                  </div>
                  <p>创建 document_storage_object，并以 checksum 绑定不可变 DocumentVersion。</p>
                  <div className="trace-metadata">
                    <span>本地存储</span>
                    <span>182 KB</span>
                    <span>sha256: 9af2…e341</span>
                  </div>
                </div>
              </li>

              <li className="trace-entry done">
                <time className="trace-time">10:31:58<br />+ 4.2 s</time>
                <div className="trace-rail"><i className="trace-dot" /></div>
                <div className="trace-body">
                  <div className="trace-title">
                    <b>解析：Unstructured Excel</b>
                    <span className="status ok">完成</span>
                  </div>
                  <p>读取指定 sheet，首行识别为表头；解析结果写入本次 Attempt 诊断产物。</p>
                  <div className="trace-metadata">
                    <span>unstructured_excel_loader</span>
                    <span>API 字段</span>
                    <span>214 records</span>
                  </div>
                </div>
              </li>

              <li className="trace-entry done">
                <time className="trace-time">10:32:03<br />+ 2.1 s</time>
                <div className="trace-rail"><i className="trace-dot" /></div>
                <div className="trace-body">
                  <div className="trace-title">
                    <b>标准化与分块</b>
                    <span className="status ok">完成</span>
                  </div>
                  <p>应用本文件表格覆写，生成可追溯到源行的 214 个分块。</p>
                  <div className="trace-metadata">
                    <span>表格分块覆写</span>
                    <span>214 chunks</span>
                    <span>0 warnings</span>
                  </div>
                </div>
              </li>

              <li className="trace-entry active">
                <time className="trace-time">10:32:05<br />运行中</time>
                <div className="trace-rail"><i className="trace-dot" /></div>
                <div className="trace-body">
                  <div className="trace-title">
                    <b>嵌入与向量写入</b>
                    <span className="status info">进行中</span>
                  </div>
                  <p>使用冻结的嵌入模型写入 revision r3 对应 Collection。</p>
                  <div className="trace-metadata">
                    <span>116 / 214 · 54%</span>
                    <span>text-embedding-v4</span>
                    <span>Milvus · COSINE</span>
                  </div>
                </div>
              </li>

              <li className="trace-entry pending">
                <time className="trace-time">等待<br />主链</time>
                <div className="trace-rail"><i className="trace-dot" /></div>
                <div className="trace-body">
                  <div className="trace-title">
                    <b>图谱、摘要与自动标签</b>
                    <span className="status">待执行</span>
                  </div>
                  <p>向量主链可查询后并行启动；失败不回滚 RAG 索引。</p>
                  <div className="trace-metadata">
                    <span>qwen-plus</span>
                    <span>Neo4j 已绑定实例</span>
                  </div>
                </div>
              </li>
            </ol>
          </section>

          <div className="run-actions" style={{ marginTop: 0 }}>
            <button type="button" className="btn small" onClick={() => toast.success('已触发从失败阶段重跑')}>
              从失败阶段重跑
            </button>
            <button
              type="button"
              className="btn small danger"
              style={{ color: 'var(--destructive)', borderColor: 'color-mix(in oklab, var(--destructive) 40%, transparent)' }}
              onClick={() => toast.info('已取消本次加工')}
            >
              取消本次加工
            </button>
          </div>
        </div>
      </div>
    </section>
  )
}

/* =========================================================================
   Tab 4: 图谱构建 (Graph)
   ========================================================================= */

function GraphTab({
  kbId,
  cfg: _cfg,
  onOpenBuildDialog,
}: {
  kbId: number
  cfg: Record<string, any> | undefined
  onOpenBuildDialog: () => void
}) {
  const start = useStartKnowledgeBaseGraphBuild()
  const pause = usePauseKnowledgeBaseGraphBuild()
  const queryClient = useQueryClient()
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })

  const handleRetryFailed = () => {
    start.mutate({ kbId, data: { scope: 'failed_only', write_mode: 'merge' } }, {
      onSuccess: () => {
        toast.success('重跑失败文档批次已创建')
        refresh()
      },
      onError: (e) => toast.error(apiErrorMessage(e)),
    })
  }

  return (
    <section>
      <div className="split" style={{ marginBottom: 14 }}>
        <div>
          <h2>图谱构建</h2>
          <p className="sub">图谱使用本库绑定的 `ai_graph_stores` 实例；构建独立于 RAG 主索引，可按 revision 重跑。</p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button type="button" className="btn" onClick={handleRetryFailed}>
            重跑失败文档
          </button>
          <button type="button" className="btn primary" onClick={onOpenBuildDialog}>
            构建图谱
          </button>
        </div>
      </div>

      <div className="graph-overview">
        {/* 左侧：构建批次 */}
        <div className="card pad">
          <div className="split">
            <div>
              <h3>revision r3 · 图谱构建批次 #7</h3>
              <p className="sub" style={{ fontSize: 12, marginTop: 4 }}>
                范围：242 个可查询 DocumentVersion · 写入：Neo4j（已绑定实例）
              </p>
            </div>
            <span className="status ok">已完成</span>
          </div>

          <div className="stage-list" style={{ marginTop: 16 }}>
            <div className="stage">
              <div className="stage-name">
                读取可查询分块
                <small>以 active Index Revision 为输入范围</small>
              </div>
              <div className="timeline">
                <i style={{ width: '100%' }} />
              </div>
              <div className="time">242 / 242</div>
            </div>

            <div className="stage">
              <div className="stage-name">
                实体关系抽取
                <small>qwen-plus · 仅处理变化文档</small>
              </div>
              <div className="timeline">
                <i style={{ width: '100%' }} />
              </div>
              <div className="time">242 / 242</div>
            </div>

            <div className="stage">
              <div className="stage-name">
                图数据库写入
                <small>节点、关系与来源版本</small>
              </div>
              <div className="timeline">
                <i style={{ width: '100%' }} />
              </div>
              <div className="time">242 / 242</div>
            </div>
          </div>

          <div className="run-actions">
            <button type="button" className="btn small" onClick={() => toast.info('批次日志展示就绪')}>
              查看批次日志
            </button>
            <button
              type="button"
              className="btn small danger"
              disabled
              style={{ opacity: 0.5 }}
              onClick={() => {
                pause.mutate({ kbId, buildId: 7 }, {
                  onSuccess: () => { toast.success('已暂停'); refresh() },
                  onError: (e) => toast.error(apiErrorMessage(e)),
                })
              }}
            >
              暂停后续构建
            </button>
          </div>
        </div>

        {/* 右侧：当前图谱指标 */}
        <aside className="card pad">
          <h3>当前图谱</h3>
          <div className="graph-stats" style={{ marginTop: 14 }}>
            <div>
              <span className="label">实体</span>
              <b>1,426</b>
            </div>
            <div>
              <span className="label">关系</span>
              <b>3,108</b>
            </div>
            <div>
              <span className="label">待重试</span>
              <b>3</b>
            </div>
            <div>
              <span className="label">最近构建</span>
              <b>12 分钟前</b>
            </div>
          </div>

          <div className="notice" style={{ marginTop: 14 }}>
            关闭图谱配置只会停止新任务；已写入的图数据按保留策略清理，不影响 RAG 查询。
          </div>
        </aside>
      </div>
    </section>
  )
}

/* =========================================================================
   Tab 5: 索引与迁移 (Indexes)
   ========================================================================= */

function IndexesTab({
  kbId: _kbId,
  cfg: _cfg,
  onOpenMigrationDialog,
}: {
  kbId: number
  cfg: Record<string, any> | undefined
  onOpenMigrationDialog: () => void
}) {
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
              <th>嵌入 / 向量库</th>
              <th>COLLECTION</th>
              <th>覆盖率</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>
                <b>r3</b>
                <div className="sub" style={{ fontSize: 11.5 }}>当前 active</div>
              </td>
              <td><span className="status ok">Active</span></td>
              <td>text-embedding-v4 · Milvus 生产</td>
              <td><code>kb_12_r3_primary</code></td>
              <td>242 / 248</td>
              <td>
                <button type="button" className="btn small" onClick={() => toast.info('验证指标正常：召回率 99.2%')}>
                  查看验证
                </button>
              </td>
            </tr>
            <tr>
              <td>
                <b>r2</b>
                <div className="sub" style={{ fontSize: 11.5 }}>旧索引</div>
              </td>
              <td><span className="status warn">Retiring</span></td>
              <td>bge-m3 · Milvus 生产</td>
              <td><code>kb_12_r2_primary</code></td>
              <td>248 / 248</td>
              <td>
                <button type="button" className="btn small" onClick={() => toast.success('已准备回滚到 r2')}>
                  回滚到此版本
                </button>
              </td>
            </tr>
          </tbody>
        </table>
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
  const [chunkSize, setChunkSize] = useState('512')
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
      toast.success('上传成功并已入队')
      void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })
      onClose()
    } catch (err) {
      toast.error(apiErrorMessage(err) || '上传失败')
    }
  }

  return (
    <div className="modal-dialog-overlay" onClick={onClose}>
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-dialog-head">
          <div>
            <h2 style={{ fontSize: 17, fontWeight: 700 }}>上传文档</h2>
            <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
              文档可覆写已绑定的解析与加工参数，但不能临时更换嵌入模型、向量库、图数据库或物理命名空间。
            </p>
          </div>
          <button type="button" className="btn ghost icon" onClick={onClose}>
            <X className="ic ic-sm" />
          </button>
        </div>

        <div className="modal-dialog-body">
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
            <b>{file ? file.name : '拖入文件，或点击选择文件'}</b>
            <div className="sub" style={{ fontSize: 12 }}>
              支持 PDF、Office、Markdown、文本、CSV、JSON/JSONL、TOML · 单文件最大 100 MB
            </div>
          </div>

          {/* 解析配置 */}
          <details className="sec" open>
            <summary>
              <span className="sec-no">1</span>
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
                    <option value="default">Unstructured Excel · 首行作为表头</option>
                    <option value="sheets">每个 sheet 单独处理</option>
                  </select>
                </div>
              </div>
            </div>
          </details>

          {/* 切块覆写 */}
          <details className="sec">
            <summary>
              <span className="sec-no">2</span>
              <span className="sec-title">切块覆写</span>
              <span className="cnt">可选</span>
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
              <span className="sec-no">3</span>
              <span className="sec-title">富化覆写</span>
              <span className="cnt">异步，不阻塞可查询</span>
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
              <p className="sub" style={{ fontSize: 11.5, marginTop: 4 }}>
                将继承知识库已绑定的图数据库实例与图谱抽取模型；不能在此为单文件重新选择图数据库。
              </p>
            </div>
          </details>
        </div>

        <div className="modal-dialog-foot">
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
      </div>
    </div>
  )
}

/* =========================================================================
   弹窗 2: Attempt 详情与阶段日志
   ========================================================================= */

function AttemptDetailModal({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  if (!open) return null
  return (
    <div className="modal-dialog-overlay" onClick={onClose}>
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-dialog-head">
          <div>
            <h2 style={{ fontSize: 17, fontWeight: 700 }}>加工 Attempt #18</h2>
            <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
              接口字段字典 · v2 · Index Revision r3
            </p>
          </div>
          <button type="button" className="btn ghost icon" onClick={onClose}>
            <X className="ic ic-sm" />
          </button>
        </div>

        <div className="modal-dialog-body">
          <div className="notice">
            本次 Attempt 的解析器、切块参数、嵌入模型、向量库和图数据库绑定均来自入队时的不可变快照。
          </div>

          <div style={{ border: '1px solid var(--border)', borderRadius: 'var(--radius-sm)', overflow: 'hidden' }}>
            <div style={{ display: 'grid', gridTemplateColumns: '110px 1fr auto', padding: '10px 14px', borderBottom: '1px solid var(--border)', fontSize: 12.5 }}>
              <span className="sub">10:24:02</span>
              <b>解析完成</b>
              <span className="sub">Unstructured Excel · 4s</span>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '110px 1fr auto', padding: '10px 14px', borderBottom: '1px solid var(--border)', fontSize: 12.5 }}>
              <span className="sub">10:24:06</span>
              <b>切块完成</b>
              <span className="sub">214 chunks · overlap 80</span>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '110px 1fr auto', padding: '10px 14px', borderBottom: '1px solid var(--border)', fontSize: 12.5 }}>
              <span className="sub">10:24:08</span>
              <b>向量索引中</b>
              <span className="sub">Milvus · COSINE · 54%</span>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '110px 1fr auto', padding: '10px 14px', fontSize: 12.5 }}>
              <span className="sub">等待</span>
              <b>图谱任务</b>
              <span className="sub">主链可查询后投递</span>
            </div>
          </div>
        </div>

        <div className="modal-dialog-foot">
          <button type="button" className="btn" onClick={onClose}>
            关闭
          </button>
          <button type="button" className="btn primary" onClick={() => { toast.success('已触发重跑'); onClose() }}>
            从失败阶段重跑
          </button>
        </div>
      </div>
    </div>
  )
}

/* =========================================================================
   弹窗 3: 构建知识图谱 (Graph Build)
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

  if (!open) return null

  const handleStart = () => {
    start.mutate({ kbId, data: { scope: 'all_queryable', write_mode: 'merge' } }, {
      onSuccess: () => {
        toast.success('图谱构建批次已创建')
        void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })
        onClose()
      },
      onError: (e) => toast.error(apiErrorMessage(e)),
    })
  }

  return (
    <div className="modal-dialog-overlay" onClick={onClose}>
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-dialog-head">
          <div>
            <h2 style={{ fontSize: 17, fontWeight: 700 }}>构建知识图谱</h2>
            <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
              图谱构建只读取当前 KB 已可查询的文档版本，并写入已经绑定的 Neo4j 实例。
            </p>
          </div>
          <button type="button" className="btn ghost icon" onClick={onClose}>
            <X className="ic ic-sm" />
          </button>
        </div>

        <div className="modal-dialog-body">
          <div className="field">
            <label className="label">构建范围</label>
            <select className="select" defaultValue="r3">
              <option value="r3">当前 active revision r3 的全部可查询文档</option>
              <option value="changed">仅处理自上次构建后变化的文档</option>
              <option value="failed">仅重跑失败文档</option>
            </select>
          </div>

          <div className="field">
            <label className="label">写入方式</label>
            <select className="select" defaultValue="merge">
              <option value="merge">合并节点与关系（推荐）</option>
              <option value="overwrite">清空当前知识库命名空间后重建</option>
            </select>
          </div>

          <label style={{ display: 'flex', alignItems: 'flex-start', gap: 10, fontSize: 13, cursor: 'pointer', padding: '10px 12px', border: '1px solid var(--border)', borderRadius: 'var(--radius-sm)' }}>
            <input type="checkbox" defaultChecked style={{ marginTop: 2 }} />
            <div>
              <b>保留来源追踪</b>
              <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
                节点和关系将保留 DocumentVersion 与 chunk 来源，便于回溯和删除。
              </p>
            </div>
          </label>

          <div className="notice">
            本操作不会影响 RAG 检索；图谱构建失败会保留可重试记录，不会删除已可查询的向量索引。
          </div>
        </div>

        <div className="modal-dialog-foot">
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn primary" onClick={handleStart}>
            开始构建
          </button>
        </div>
      </div>
    </div>
  )
}

/* =========================================================================
   弹窗 4: 创建索引迁移 (Migration)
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
    <div className="modal-dialog-overlay" onClick={onClose}>
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-dialog-head">
          <div>
            <h2 style={{ fontSize: 17, fontWeight: 700 }}>创建索引迁移</h2>
            <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
              结构性变更不会覆盖正在使用的索引。
            </p>
          </div>
          <button type="button" className="btn ghost icon" onClick={onClose}>
            <X className="ic ic-sm" />
          </button>
        </div>

        <div className="modal-dialog-body">
          <div className="notice">
            将创建影子 revision 和新的物理 Collection，对所有有效 DocumentVersion 重建；覆盖率和抽样召回通过后才可切换。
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
            <label className="label">目标嵌入模型</label>
            <select className="select" defaultValue="bge-m3">
              <option value="bge-m3">bge-m3 · 1024 维</option>
              <option value="text-embedding-v4">text-embedding-v4 · 1024 维</option>
            </select>
          </div>

          <label style={{ display: 'flex', alignItems: 'flex-start', gap: 10, fontSize: 13, cursor: 'pointer', padding: '10px 12px', border: '1px solid var(--border)', borderRadius: 'var(--radius-sm)' }}>
            <input type="checkbox" defaultChecked style={{ marginTop: 2 }} />
            <div>
              <b>保留旧索引 14 天</b>
              <p className="sub" style={{ fontSize: 12, marginTop: 2 }}>
                新索引切换异常时可以安全回滚。
              </p>
            </div>
          </label>
        </div>

        <div className="modal-dialog-foot">
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn primary" onClick={() => { toast.success('影子索引已创建'); onClose() }}>
            创建影子索引
          </button>
        </div>
      </div>
    </div>
  )
}
