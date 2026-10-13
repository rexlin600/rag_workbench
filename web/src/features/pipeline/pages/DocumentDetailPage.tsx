// R2-D: Tab 轮子已迁移 shadcn 标准件
import { Link, useParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  Check,
  CircleCheck,
  CircleX,
  Copy,
  Cpu,
  Database,
  Download,
  ExternalLink,
  FileText,
  History,
  Info,
  MoreHorizontal,
  Moon,
  Network,
  RotateCw,
  SlidersHorizontal,
  Sun,
  TriangleAlert,
  Workflow,
  Wrench,
  Layers,
  XCircle,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { DocumentStatus } from '@/api/generated/model'
import { useListGraphEntities } from '@/api/generated/graph/graph'
import {
  getListPipelineDocumentsQueryKey,
  useCreatePipelineJob,
  useGetVectorCollection,
  useListPipelineDocuments,
} from '@/api/generated/pipeline/pipeline'
import { useTheme } from '@/app/layout/ThemeProvider'
import { formatRelativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { PipelineChunkList, PipelineRawPreview } from '@/features/pipeline/components/PipelineChunkList'
import { PipelineChunkPreviewDiff } from '@/features/pipeline/components/PipelineChunkPreviewDiff'
import { PipelineDeleteDocDialog } from '@/features/pipeline/components/PipelineDeleteDocDialog'
import { PipelineExtChip } from '@/features/pipeline/components/PipelineDocStatus'
import { PipelineRerunDrawer } from '@/features/pipeline/components/PipelineRerunDrawer'
import { PipelineDialog, PipelineDropdown } from '@/features/pipeline/components/PipelineShell'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useJobPolling } from '@/features/pipeline/hooks/useJobPolling'
import { usePipelineVectorTarget } from '@/features/pipeline/hooks/usePipelineVectorTarget'
import {
  DEFAULT_TAB,
  DOC_STATUS_LABEL,
  DOC_TABS,
  TIMELINE_STEPS,
  asDocuments,
  docSizeSubline,
  failStageLabel,
  isDoneStatus,
  rerunStageName,
  tabEnabled,
  timelineStepResult,
  timelineStepState,
  type DocTabKey,
} from '@/features/pipeline/constants'
import { DEFAULT_PIPELINE_CONFIG } from '@/features/pipeline/components/PipelineConfigForm'
import '@/features/pipeline/pipeline.css'

/** 文档详情页（原型 document-detail.html）：
 * 页头 → 文档头卡（名称/状态/元数据/操作）→ 内容 Tabs 七形态
 * （概览/原文/分块列表/向量信息/向量集合/图谱/失败信息，阶段化可用性）。
 * R5 状态机：status ∈ parsed..graphed/failed 驱动 tab 可用性与默认 tab；
 * 深链 #tab={key}（knowledge-base 行「详情」按行到达态映射）。
 *
 * 契约缺口（迭代 3 联调校准）：
 * - DocumentStatus 无 file_id，策略对比预览暂以 String(doc.id) 代用 file_id；
 * - 处理配置（解析器/切块策略等）契约未回传，概览以 — 占位。 */
export function Component() {
  const { id } = useParams()
  const { theme, toggle } = useTheme()
  const [tab, setTabState] = useState<DocTabKey | null>(null)

  const [activeFlag, setActiveFlag] = useState(false)
  const poll = useJobPolling(activeFlag)
  const docsQuery = useListPipelineDocuments({ page: 1, size: 100 }, { query: { refetchInterval: poll } })
  const doc =
    asDocuments(docsQuery.data?.data?.items as unknown[] | undefined).find(
      (d) => String(d.id) === id,
    ) ?? null

  useEffect(() => {
    setActiveFlag(doc?.active_job_id != null)
  }, [doc?.active_job_id])

  const setTab = (key: DocTabKey) => {
    setTabState(key)
    // 深链同步（#tab=，不产生历史记录）
    window.history.replaceState(null, '', `#tab=${key}`)
  }

  // 深链初始化：#tab= 直达（不可用回落该态默认 tab）
  useEffect(() => {
    if (tab != null || !doc) return
    const m = /^#tab=(\w+)$/.exec(window.location.hash)
    const key = (m?.[1] as DocTabKey | undefined) ?? DEFAULT_TAB[doc.status]
    setTabState(tabEnabled(key, doc.status) ? key : DEFAULT_TAB[doc.status])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc?.id, doc?.status, tab])

  const [rerunOpen, setRerunOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [strategyOpen, setStrategyOpen] = useState(false)
  const [diffOpen, setDiffOpen] = useState(false)

  if (!doc) {
    return (
      <div className="pl app-page">
        <header className="page-head">
          <div className="spread">
            <div>
              <div className="breadcrumb">
                <span>知识加工</span>
                <span>/</span>
                <Link to="/pipeline/libraries">知识库</Link>
              </div>
              <h1>文档详情</h1>
            </div>
          </div>
        </header>
        <main className="content">
          <div className="empty">
            <div className="e-t">未找到文档 {id}</div>
            <p>文档可能在其他知识库，或尚未入库（G3 聚合按最近 100 条检索）</p>
            <Link className="btn" to="/pipeline/libraries">
              返回知识库
            </Link>
          </div>
        </main>
      </div>
    )
  }

  const isFailed = doc.status === 'failed'
  const statusBadge = isFailed ? (
    <span className="badge err">
      <CircleX className="ic-sm ic" />
      失败 · 在{failStageLabel(doc)}
    </span>
  ) : isDoneStatus(doc.status) ? (
    <span className="badge ok">
      <span className="dot" />
      {DOC_STATUS_LABEL[doc.status]}
    </span>
  ) : (
    <span className="badge info">
      <span className="dot" />
      {DOC_STATUS_LABEL[doc.status]}
    </span>
  )

  const metaItems: Array<[string, string, boolean]> = [
    ['大小', docSizeSubline(doc).split(' · ')[0], false],
    ['页数', doc.page_count != null ? String(doc.page_count) : '—', false],
    ['上传时间', formatRelativeTime(doc.created_at), false],
    ['分块', doc.chunk_count ? String(doc.chunk_count) : '—', true],
    ['向量', doc.vector_count ? String(doc.vector_count) : '—', true],
    ['实体', doc.entity_count ? String(doc.entity_count) : '—', true],
    ['collection', doc.collection ?? '—', true],
  ]

  return (
    <div className="pl app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>知识加工</span>
              <span>/</span>
              <Link to="/pipeline/libraries">知识库</Link>
              <span>/</span>
              <b className="truncate" style={{ color: 'var(--foreground)' }}>
                {doc.file_name}
              </b>
            </div>
          </div>
          <div className="actions">
            <span className="badge neutral" title="当前到达态（随任务轮询推进）">
              到达态：{DOC_STATUS_LABEL[doc.status]}
            </span>
            <button className="btn ghost icon" onClick={toggle} title="切换 Light / Dark">
              {theme === 'dark' ? <Sun className="ic" /> : <Moon className="ic" />}
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <div className="grid" style={{ gridTemplateColumns: '1fr', gap: 14 }}>
          {/* 文档头卡 */}
          <section className="card" id="doc-head">
            <div className="card-b" style={{ padding: '16px 20px 14px' }}>
              <div className="doc-head-main">
                <div className="row" style={{ gap: 12, alignItems: 'flex-start', minWidth: 0, flex: 1 }}>
                  <PipelineExtChip name={doc.file_name} lg />
                  <div style={{ minWidth: 0 }}>
                    <h1 className="truncate" title={doc.file_name}>
                      {doc.file_name}
                    </h1>
                    <div className="row wrap" style={{ gap: 8, marginTop: 6 }}>
                      {doc.active_job_id != null ? (
                        <span className="badge warn">
                          <span className="dot" />
                          执行中 · {rerunStageName(doc)}
                        </span>
                      ) : (
                        statusBadge
                      )}
                    </div>
                    {isFailed && (
                      <div className="err-c" style={{ fontSize: 12, marginTop: 3 }}>
                        失败原因：{doc.fail_reason ?? '未知原因'} · 阶段 {doc.fail_stage ?? '—'}
                      </div>
                    )}
                  </div>
                </div>
                <div className="row" style={{ gap: 8, flex: 'none', flexWrap: 'wrap' }}>
                  <button
                    className="btn sm primary-outline"
                    title="从当前到达态重跑当前及后续阶段 · 前序参数锁定"
                    onClick={() => setRerunOpen(true)}
                  >
                    <RotateCw className="ic-sm ic" />
                    重跑 · 自{rerunStageName(doc)}起
                  </button>
                  <Link className="btn sm" to={`/pipeline/documents/${doc.id}/trace`} title="查看该文档的处理运行链路与日志">
                    <History className="ic-sm ic" />
                    链路分析
                  </Link>
                  <PipelineDropdown
                    button={<MoreHorizontal className="ic-sm ic" />}
                    items={[
                      {
                        key: 'download',
                        label: '下载源文件',
                        icon: <Download className="ic-sm ic" />,
                        onSelect: () =>
                          toast.info(`源文件下载已开始：${doc.file_name}（契约 v0.2 暂无下载端点）`),
                      },
                      {
                        key: 'del',
                        label: '删除文档',
                        icon: <TriangleAlert className="ic-sm ic" />,
                        danger: true,
                        sepBefore: true,
                        onSelect: () => setDeleteOpen(true),
                      },
                    ]}
                  />
                </div>
              </div>
              <div className="doc-meta">
                {metaItems.map(([k, v, na]) => (
                  <span className="mi" key={k}>
                    <span className="mk">{k}</span>
                    <span className={cn('mv num', na && v === '—' && 'na', k === 'collection' && v !== '—' && 'mono')}>
                      {v}
                    </span>
                  </span>
                ))}
              </div>
            </div>
          </section>

          {/* 内容 Tabs */}
          <section className="card" id="doc-body">
            <div className="doc-tabs-wrap">
              {/* R2-D: Tab 轮子换 shadcn Tabs（到达态驱动 value/disabled） */}
              <Tabs value={tab ?? undefined} onValueChange={(v) => setTab(v as DocTabKey)}>
                <TabsList aria-label="文档内容视图" className="doc-tabs tabs h-auto w-full justify-start gap-0.5 rounded-none border-b border-border bg-transparent p-0">
                  {DOC_TABS.map(({ key, label }) => {
                    const enabled = tabEnabled(key, doc.status)
                    return (
                      <TabsTrigger
                        key={key}
                        value={key}
                        disabled={!enabled}
                        title={enabled ? undefined : '尚未到达该阶段'}
                        className={cn(
                          'tab rounded-b-none border-0 border-b-2 border-transparent px-3 py-2 text-[13px] font-medium text-muted-foreground shadow-none data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:text-primary',
                          key === 'failed' && !isFailed && 'tab-hidden',
                        )}
                      >
                        {label}
                        {key === 'chunks' && doc.chunk_count > 0 && (
                          <span className="cnt ml-1.5 rounded-full bg-muted px-1.5 text-[11px] text-muted-foreground">
                            {doc.chunk_count}
                          </span>
                        )}
                      </TabsTrigger>
                    )
                  })}
                </TabsList>
              </Tabs>
            </div>
            <div className="card-b" style={{ paddingTop: 14 }}>
              {/* 概览 */}
              <div className={cn('pane', tab === 'overview' && 'active')}>
                <div className="g2" style={{ alignItems: 'start' }}>
                  <section className="card">
                    <div className="card-h" style={{ padding: '10px 14px' }}>
                      <FileText className="ic-sm ic" />
                      <h3>文档基本信息</h3>
                      <span className="spacer" />
                      <button
                        className="btn ghost icon sm"
                        title="复制 ID"
                        onClick={() => {
                          void navigator.clipboard?.writeText(String(doc.id))
                          toast.success('已复制文档 ID')
                        }}
                      >
                        <Copy className="ic-sm ic" />
                      </button>
                    </div>
                    <div className="card-b" style={{ padding: '12px 14px' }}>
                      <dl className="kv">
                        <dt>文件</dt>
                        <dd>
                          <PipelineExtChip name={doc.file_name} />
                          {docSizeSubline(doc)}
                        </dd>
                        <dt>上传时间</dt>
                        <dd className="num">{formatRelativeTime(doc.created_at)}</dd>
                        <dt>文档 ID</dt>
                        <dd className="mono">{doc.id}</dd>
                        <dt>状态</dt>
                        <dd>{statusBadge}</dd>
                      </dl>
                    </div>
                  </section>

                  <section className="card">
                    <div className="card-h" style={{ padding: '10px 14px' }}>
                      <SlidersHorizontal className="ic-sm ic" />
                      <h3>
                        处理配置
                        <span className="muted" style={{ fontWeight: 400, fontSize: 11.5, marginLeft: 4 }}>
                          （上传时）
                        </span>
                      </h3>
                      <span className="spacer" />
                      <span className="num muted">契约未回传</span>
                    </div>
                    <div className="card-b" style={{ padding: '12px 14px' }}>
                      <dl className="kv">
                        <dt>切块策略</dt>
                        <dd>—</dd>
                        <dt>嵌入模型</dt>
                        <dd>—</dd>
                        <dt>向量库</dt>
                        <dd>{doc.collection ?? '—'}</dd>
                        <dt>图谱</dt>
                        <dd>
                          {doc.status === 'graphed' ? (
                            <>
                              <span className="ok-c">构建</span>
                              <span className="muted" style={{ fontSize: 11.5 }}>
                                实体 {doc.entity_count}
                              </span>
                            </>
                          ) : (
                            '关'
                          )}
                        </dd>
                      </dl>
                      <div className="callout info" style={{ marginTop: 12, padding: '8px 12px', gap: 6 }}>
                        <Info className="ic-sm ic" style={{ color: 'var(--info)', marginTop: 1, flex: 'none' }} />
                        <span style={{ fontSize: 12 }}>
                          配置随上传固定 · 调整参数请用头卡「重跑」：自当前到达态起可改，前序阶段锁定
                        </span>
                      </div>
                    </div>
                  </section>
                </div>

                {/* 六步骤到达时间线 */}
                <section className="card" style={{ marginTop: 14 }}>
                  <div className="card-h" style={{ padding: '10px 14px' }}>
                    <Workflow className="ic-sm ic" />
                    <h3>
                      处理时间线
                      <span className="muted" style={{ fontWeight: 400, fontSize: 11.5, marginLeft: 6 }}>
                        六步骤到达进度
                      </span>
                    </h3>
                    <span className="spacer" />
                    <span className="num muted">{doc.id}</span>
                  </div>
                  <div className="card-b" style={{ padding: '12px 14px' }}>
                    <div className="tl">
                      {TIMELINE_STEPS.map((step) => {
                        const st = timelineStepState(step, doc)
                        return (
                          <div className={`tl-step ${st}`} key={step.nm}>
                            <div className="tl-top">
                              <span className="s-ic">
                                {st === 'done' ? (
                                  <Check className="ic-sm ic" />
                                ) : st === 'err' ? (
                                  <XCircle className="ic-sm ic" />
                                ) : step.stage === 'load' ? (
                                  <Wrench className="ic-sm ic" />
                                ) : step.stage === 'chunk' ? (
                                  <Layers className="ic-sm ic" />
                                ) : step.stage === 'embed' ? (
                                  <Cpu className="ic-sm ic" />
                                ) : step.stage === 'store' ? (
                                  <Database className="ic-sm ic" />
                                ) : (
                                  <Network className="ic-sm ic" />
                                )}
                              </span>
                              <span className="nm">{step.nm}</span>
                              <span className={`badge ${st === 'done' ? 'ok' : st === 'err' ? 'err' : 'neutral'} tl-badge`}>
                                {st === 'done' ? (
                                  <>
                                    <Check className="ic-sm ic" />
                                    到达
                                  </>
                                ) : st === 'err' ? (
                                  '失败'
                                ) : (
                                  '未执行'
                                )}
                              </span>
                            </div>
                            <div className="tl-res">
                              {st === 'wait' ? <span>—</span> : <span className={st === 'err' ? 'err-c' : undefined}>{timelineStepResult(step, doc)}</span>}
                            </div>
                          </div>
                        )
                      })}
                    </div>
                    <div className="cell-sub" style={{ padding: '10px 0 0' }}>
                      到达态：<b>{DOC_STATUS_LABEL[doc.status]}</b> · 完成 = 已索引 ∪ 已构建图谱 · 实时进度见
                      <Link to={`/pipeline/documents/${doc.id}/trace`}>链路分析</Link>
                    </div>
                  </div>
                </section>
              </div>

              {/* 原文 */}
              <div className={cn('pane', tab === 'raw' && 'active')}>
                <PipelineRawPreview doc={doc} />
              </div>

              {/* 分块列表 */}
              <div className={cn('pane', tab === 'chunks' && 'active')}>
                <div className="toolbar" style={{ marginBottom: 12 }}>
                  <span className="chip on mono" title="当前切块策略">
                    切块 {doc.chunk_count} 块
                  </span>
                  <button className="btn sm" onClick={() => setStrategyOpen(true)}>
                    <SlidersHorizontal className="ic-sm ic" />
                    调整策略
                  </button>
                  <button className="btn sm" onClick={() => setDiffOpen(true)}>
                    <RotateCw className="ic-sm ic" />
                    策略对比
                  </button>
                  <span className="spacer" />
                  <span className="num muted">共 {doc.chunk_count} 块</span>
                </div>
                <PipelineChunkList doc={doc} />
              </div>

              {/* 向量信息 */}
              <div className={cn('pane', tab === 'vectors' && 'active')}>
                <div className="card" style={{ marginBottom: 12 }}>
                  <div className="statbar">
                    <Cpu className="ic" style={{ color: 'var(--ok)' }} />
                    <span>
                      <span className="muted">向量</span> <b className="num">{doc.vector_count}/{doc.vector_count}</b>
                    </span>
                    <span>
                      <span className="muted">collection</span> <b className="mono">{doc.collection ?? '—'}</b>
                    </span>
                    <span className="badge ok">
                      <span className="dot" />
                      全部已向量化
                    </span>
                    <span className="spacer" />
                    <span className="num muted">
                      {doc.status === 'embedded' ? '尚未落库 · 等待索引' : '已生成向量'}
                    </span>
                  </div>
                </div>
                <PipelineChunkList doc={doc} vectorized />
              </div>

              {/* 向量集合 */}
              <div className={cn('pane', tab === 'collection' && 'active')}>
                <CollectionCard doc={doc} />
                <PipelineChunkList doc={doc} vectorized />
              </div>

              {/* 图谱 */}
              <div className={cn('pane', tab === 'graph' && 'active')}>
                <div className="card" style={{ marginBottom: 12 }}>
                  <div className="statbar">
                    <Network className="ic" style={{ color: 'var(--ok)' }} />
                    <span>
                      <b className="num">{doc.entity_count}</b> <span className="muted">实体</span>
                    </span>
                    <span className="badge ok">
                      <span className="dot" />
                      已构建图谱
                    </span>
                    <span className="spacer" />
                    <Link className="btn sm" to="/graph/explore">
                      <ExternalLink className="ic-sm ic" />
                      图谱探索
                    </Link>
                  </div>
                </div>
                <GraphEntityPreview />
                <div style={{ marginTop: 10 }}>
                  <PipelineChunkList doc={doc} vectorized />
                </div>
              </div>

              {/* 失败信息（仅 failed 显示） */}
              <div className={cn('pane', tab === 'failed' && 'active')}>
                <div
                  className="card"
                  style={{ borderColor: 'color-mix(in oklab, var(--destructive) 35%, var(--border))' }}
                >
                  <div className="card-h" style={{ padding: '10px 14px' }}>
                    <XCircle className="ic" style={{ color: 'var(--destructive)' }} />
                    <h3>处理失败</h3>
                    <span className="badge err">
                      <span className="dot" />
                      失败 · 在{failStageLabel(doc)}
                    </span>
                    <span className="spacer" />
                    <span className="num muted">{formatRelativeTime(doc.created_at)}</span>
                  </div>
                  <div className="card-b" style={{ padding: '12px 14px' }}>
                    <dl className="kv">
                      <dt>失败阶段</dt>
                      <dd>
                        <span className="badge err">{failStageLabel(doc)}</span>
                        <span className="mono muted" style={{ fontSize: 11.5 }}>
                          fail_stage = {doc.fail_stage ?? '—'}
                        </span>
                      </dd>
                      <dt>失败原因</dt>
                      <dd>{doc.fail_reason ?? '未知原因'}</dd>
                      <dt>发生时间</dt>
                      <dd className="num">{formatRelativeTime(doc.created_at)}</dd>
                      <dt>运行</dt>
                      <dd>
                        <span className="mono">{doc.active_job_id?.slice(0, 8) ?? '—'}</span> ·{' '}
                        <Link to={`/pipeline/documents/${doc.id}/trace`}>查看 trace 与阶段日志</Link>
                      </dd>
                    </dl>
                    <div className="callout warn" style={{ marginTop: 10 }}>
                      <TriangleAlert className="ic" style={{ color: 'var(--warn)', marginTop: 2 }} />
                      <span>
                        建议：调整解析参数（如关闭 OCR）后重跑 · 重跑将自{failStageLabel(doc)}起重跑当前及后续全部阶段
                      </span>
                    </div>
                    <button
                      className="btn primary"
                      style={{ marginTop: 12 }}
                      onClick={() => setRerunOpen(true)}
                    >
                      <RotateCw className="ic-sm ic" />
                      从失败阶段重跑（{rerunStageName(doc)}）
                    </button>
                  </div>
                </div>
                <p className="muted" style={{ fontSize: 12, textAlign: 'center', marginTop: 12 }}>
                  失败信息 tab：失败诊断卡（阶段 / 原因 / 时间 / trace）·「从失败阶段重跑」成功后自动推进到达态并覆盖产出
                </p>
              </div>
            </div>
          </section>
        </div>
      </main>

      <PipelineRerunDrawer open={rerunOpen} onClose={() => setRerunOpen(false)} doc={doc} />
      <PipelineDeleteDocDialog open={deleteOpen} onClose={() => setDeleteOpen(false)} doc={doc} />
      {/* 契约缺口：DocumentStatus 未回传 file_id，暂以文档 ID 代用（见文件头注释） */}
      <PipelineChunkPreviewDiff
        open={diffOpen}
        onClose={() => setDiffOpen(false)}
        fileId={String(doc.id)}
        oldConfig={{ ...DEFAULT_PIPELINE_CONFIG.chunk, overlap: 128 }}
        newConfig={DEFAULT_PIPELINE_CONFIG.chunk}
      />
      <StrategyDialog
        open={strategyOpen}
        onClose={() => setStrategyOpen(false)}
        doc={doc}
      />
    </div>
  )
}

/* ---------------- 向量集合卡（indexed/graphed） ---------------- */

function CollectionCard({ doc }: { doc: DocumentStatus }) {
  const queryClient = useQueryClient()
  const { provider, db } = usePipelineVectorTarget()
  const collection = useGetVectorCollection(provider, db, doc.collection ?? '', {
    query: { enabled: doc.collection != null },
  })
  const view = collection.data?.data

  return (
    <div className="card" style={{ marginBottom: 12 }}>
      <div className="card-h" style={{ padding: '10px 14px' }}>
        <Database className="ic-sm ic" />
        <h3>所属 collection</h3>
        <span className="badge ok">
          <span className="dot" />
          已落库
        </span>
        <span className="spacer" />
        <span className="num muted">{doc.collection ?? '—'}</span>
      </div>
      <div className="card-b" style={{ padding: '12px 14px' }}>
        <dl className="kv">
          <dt>collection</dt>
          <dd className="mono">{doc.collection ?? '—'}</dd>
          <dt>引擎</dt>
          <dd>
            {view?.provider ?? provider}
            <span className="muted" style={{ fontSize: 11.5 }}>
              {view?.db ? ` · ${view.db}` : ''}
            </span>
          </dd>
          <dt>维度</dt>
          <dd className="num">{view?.dimension ?? '—'}</dd>
          <dt>度量</dt>
          <dd>{view?.metric_type ?? '—'}</dd>
          <dt>写入</dt>
          <dd>
            <b className="num">{doc.vector_count}</b> 条向量 ·{' '}
            <span className="muted" style={{ fontSize: 11.5 }}>
              落库即完成（图谱可选）
            </span>
          </dd>
          <dt>ID 段</dt>
          <dd className="mono">
            {doc.collection ? `${doc.collection}#${doc.id}` : '—'}
            <button
              className="btn ghost icon sm"
              title="复制 ID 段"
              onClick={() => {
                void navigator.clipboard?.writeText(`${doc.collection}#${doc.id}`)
                toast.success('已复制 ID 段')
              }}
            >
              <Copy className="ic-sm ic" />
            </button>
          </dd>
        </dl>
        <div className="row" style={{ marginTop: 10 }}>
          <button
            className="btn sm"
            onClick={() =>
              // 查询验证：拉取 collection 前 5 条向量验证可召回
              queryClient
                .fetchQuery({
                  queryKey: ['pipeline-collection-verify', provider, db, doc.collection],
                  queryFn: async () => {
                    const res = await import('@/api/generated/pipeline/pipeline').then((m) =>
                      m.listVectorCollectionVectors(provider, db, doc.collection ?? '', { size: 5 }),
                    )
                    return res.data
                  },
                })
                .then((page) =>
                  toast.success(
                    `查询验证通过 · 召回 ${page.items?.length ?? 0}/5 条 · ${view?.metric_type ?? 'COSINE'}`,
                  ),
                )
                .catch(() => toast.error('查询验证失败 · collection 不可读'))
            }
          >
            <CircleCheck className="ic-sm ic" />
            查询验证
          </button>
          <span className="muted" style={{ fontSize: 12 }}>
            以样例查询验证写入可召回（listVectorCollectionVectors size=5）
          </span>
        </div>
      </div>
    </div>
  )
}

/* ---------------- 图谱 tab · 实体预览 ---------------- */

function GraphEntityPreview() {
  // 契约缺口：listGraphEntities 暂无文档级过滤（graph_id 未知），
  // 取全局实体前 6 个作预览；文档级图谱产出联调时切换。
  const { data } = useListGraphEntities({ size: 6 })
  const entities = data?.data?.items ?? []
  if (entities.length === 0) return null
  return (
    <article className="card">
      <div className="card-h" style={{ padding: '10px 14px' }}>
        <Network className="ic-sm ic" />
        <h3>实体预览</h3>
        <span className="badge ok">
          <span className="dot" />
          已抽取 · 已入库图谱
        </span>
        <span className="spacer" />
        <span className="num muted">规则 + LLM 双通道</span>
      </div>
      <div className="card-b" style={{ padding: '12px 14px' }}>
        <div className="row wrap" style={{ gap: 8 }}>
          {entities.map((entity) => (
            <span className="chip on" key={entity.id} title={`${entity.type} · ${entity.description ?? ''}`}>
              {entity.name}
            </span>
          ))}
        </div>
      </div>
    </article>
  )
}

/* ---------------- 调整切块策略（= 自切块起重跑） ---------------- */

function StrategyDialog({
  open,
  onClose,
  doc,
}: {
  open: boolean
  onClose: () => void
  doc: DocumentStatus
}) {
  const queryClient = useQueryClient()
  const [size, setSize] = useState(512)
  const [overlap, setOverlap] = useState(64)
  const [separator, setSeparator] = useState('\\n\\n,\\n,。')
  const mutation = useCreatePipelineJob()

  return (
    <PipelineDialog
      open={open}
      onClose={onClose}
      title="调整切块策略"
      footer={
        <>
          <button
            className="btn"
            onClick={() => {
              setSize(512)
              setOverlap(128)
            }}
          >
            恢复默认
          </button>
          <button
            className="btn primary"
            disabled={mutation.isPending}
            onClick={() =>
              mutation.mutate(
                {
                  data: {
                    job_type: 'chunk',
                    label: `${doc.file_name} · 调整切块 ${size}/${overlap}`,
                    params: {
                      document_id: doc.id,
                      clean_downstream: true,
                      chunk_size: size,
                      chunk_overlap: overlap,
                      chunk_separator: separator,
                    },
                  },
                },
                {
                  onSuccess: () => {
                    toast.success(
                      `已应用 ${size}/${overlap} · 自切块重跑进行中（嵌入 / 索引 / 图谱旧产出将清空）`,
                    )
                    void queryClient.invalidateQueries({ queryKey: getListPipelineDocumentsQueryKey() })
                    onClose()
                  },
                },
              )
            }
          >
            <RotateCw className="ic-sm ic" />
            应用并重新切块
          </button>
        </>
      }
    >
      <div className="form-2col">
        <div className="field">
          <label className="label" htmlFor="ck-size">
            chunk_size<span className="req">*</span>
          </label>
          <input
            id="ck-size"
            className="input"
            type="number"
            min={64}
            max={8192}
            step={64}
            value={size}
            onChange={(e) => setSize(Number(e.target.value) || 0)}
          />
          <span className="help">单位：字符</span>
        </div>
        <div className="field">
          <label className="label" htmlFor="ck-overlap">
            overlap
          </label>
          <input
            id="ck-overlap"
            className="input"
            type="number"
            min={0}
            max={512}
            step={16}
            value={overlap}
            onChange={(e) => setOverlap(Number(e.target.value) || 0)}
          />
          <span className="help">建议 ≤ chunk_size / 8</span>
        </div>
      </div>
      <div className="field" style={{ marginBottom: 0 }}>
        <label className="label" htmlFor="ck-sep">
          分隔符
        </label>
        <input
          id="ck-sep"
          className="input mono"
          value={separator}
          onChange={(e) => setSeparator(e.target.value)}
        />
        <span className="help">重跑切块将级联覆盖嵌入 / 索引 / 图谱产出（job_type = chunk · clean_downstream）</span>
      </div>
    </PipelineDialog>
  )
}
