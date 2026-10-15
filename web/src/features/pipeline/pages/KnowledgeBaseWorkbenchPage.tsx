/**
 * 知识库工作台（Weknora 直配 · 五标签：概览/文档/文档加工/图谱构建/索引与迁移）。
 *
 * 概览上半区为运行状态（active 修订/可查询覆盖/主 Collection），下半区四张
 * 配置卡 + 唯一「管理知识库配置」入口（KBSettingsDialog，创建/编辑同一套）；
 * 文档页接 /knowledge-bases/{id}/documents 直配链；加工页展示 Attempt 流程 +
 * StageRun Trace；图谱页批次管理；迁移页修订历史。
 */
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { ChevronLeft, GitBranch, Play, Settings2, Square, Upload } from 'lucide-react'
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
import { PipelineDrawer } from '@/features/pipeline/components/PipelineShell'
import { cn } from '@/lib/utils'

const TABS = [
  { key: 'overview', label: '概览' },
  { key: 'documents', label: '文档' },
  { key: 'processing', label: '文档加工' },
  { key: 'graph', label: '图谱构建' },
  { key: 'indexes', label: '索引与迁移' },
] as const

const STAGE_LABEL: Record<string, string> = {
  source_stored: '文件落盘', parse: '解析', normalize: '标准化', chunk: '分块',
  embed: '嵌入', vector_index: '向量索引', queryable: '可查询',
  summary: '摘要', auto_tag: '自动标签', questions: '问题生成',
  image_enrich: '图像富化', audio_transcribe: '音频转写',
  graph_extract: '图谱抽取', graph_index: '图谱写入',
}

export function Component() {
  const { id } = useParams()
  const kbId = Number(id)
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('overview')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)

  const kb = useGetKnowledgeBase(kbId, { query: { enabled: kbId > 0 } })
  const kbData = kb.data?.data as Record<string, unknown> | undefined
  const config = useGetKnowledgeBaseConfig(kbId, { query: { enabled: kbId > 0 } })
  const cfg = config.data?.data as Record<string, any> | undefined

  if (kb.isLoading) {
    return <div className="pl app-page"><main className="content">加载知识库…</main></div>
  }

  return (
    <div className="app-page">
      <header className="page-head">
        <div>
          <div className="breadcrumb">
            <Link to="/pipeline/libraries" className="row" style={{ gap: 4, color: 'var(--muted)' }}>
              <ChevronLeft className="ic ic-sm" />知识库
            </Link>
          </div>
          <h1>{(kbData?.name as string) ?? `知识库 #${kbId}`}</h1>
          <p className="sub">
            {(kbData?.status as string) ?? '—'} · revision {cfg?.active_index_revision_id ? `#${cfg.active_index_revision_id}` : '未激活'} · 配置代次 v{cfg?.config_revision ?? '—'}
          </p>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <button type="button" className="btn" onClick={() => setSettingsOpen(true)}>
            <Settings2 className="ic ic-sm" />管理知识库配置
          </button>
          <button type="button" className="btn primary" onClick={() => setUploadOpen(true)}>
            <Upload className="ic ic-sm" />上传文档
          </button>
        </div>
      </header>

      <nav className="tabs" role="tablist" aria-label="知识库工作台标签">
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key}
            className={cn('tab', tab === t.key && 'active')} onClick={() => setTab(t.key)}>
            {t.label}
          </button>
        ))}
      </nav>

      {tab === 'overview' ? <OverviewTab kbId={kbId} kbData={kbData} cfg={cfg} onManage={() => setSettingsOpen(true)} /> : null}
      {tab === 'documents' ? <DocumentsTab kbId={kbId} onUpload={() => setUploadOpen(true)} /> : null}
      {tab === 'processing' ? <ProcessingTab kbId={kbId} /> : null}
      {tab === 'graph' ? <GraphTab kbId={kbId} enabled={!!cfg?.graph?.enabled} /> : null}
      {tab === 'indexes' ? <IndexesTab kbId={kbId} /> : null}

      <KBSettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} kbId={kbId} />
      <KBUploadDrawer open={uploadOpen} onClose={() => setUploadOpen(false)} kbId={kbId} />
    </div>
  )
}

/* ===================== 概览 ===================== */

function OverviewTab({ kbId, kbData, cfg, onManage }: {
  kbId: number; kbData: Record<string, unknown> | undefined; cfg: Record<string, any> | undefined; onManage: () => void
}) {
  const docs = useListKnowledgeBaseDocuments(kbId)
  const items = (docs.data?.data ?? []) as Array<Record<string, any>>
  const queryable = items.filter((d) => d.query_state === 'queryable').length
  const primary = kbData?.primary_collection as Record<string, any> | null
  const bound = new Set(((cfg?.model_bindings ?? []) as Array<{ role: string }>).map((b) => b.role))
  return (
    <div className="col" style={{ gap: 16 }}>
      <section className="card pad">
        <div className="split"><h2>运行概览</h2><span className="badge ok">主链与富化分离</span></div>
        <div className="stat-grid">
          <Stat label="主 Collection" value={primary?.collection_name ?? '尚未创建（首文档懒建）'} />
          <Stat label="可查询覆盖率" value={`${queryable} / ${items.length} 文档`} />
          <Stat label="分块总量" value={String(kbData?.chunk_count ?? 0)} />
          <Stat label="文件存储" value={(kbData?.storage_name as string) ?? '—'} />
        </div>
        <p className="hint" style={{ marginTop: 10 }}>
          文档主链索引完成即进入可查询状态；摘要、标签、问题生成与图谱属于后续富化，不阻塞 RAG 问答。
        </p>
      </section>
      <section className="card pad">
        <div className="split">
          <div>
            <h2>当前配置</h2>
            <p className="sub">资源、解析与图谱在同一页审阅；结构性变更由设置侧栏提交后进入索引迁移。</p>
          </div>
          <button type="button" className="btn primary" onClick={onManage}>管理知识库配置</button>
        </div>
        <div className="config-grid">
          <ConfigCard title="模型绑定">
            <p>嵌入：{bound.has('embedding') ? '已绑定' : '未绑定'}</p>
            <p>重排：{bound.has('reranker') ? '已绑定' : '未启用'}</p>
            <p>摘要 / 图谱抽取：{bound.has('summary') ? '已绑定' : '—'} / {bound.has('graph_extract') ? '已绑定' : '—'}</p>
          </ConfigCard>
          <ConfigCard title="存储与索引">
            <p>向量库：{(kbData?.vector_store_name as string) ?? '—'}</p>
            <p>度量：{cfg?.index?.distance_metric ?? '—'}{cfg?.index?.hybrid_enabled ? ' · 混合检索' : ''}</p>
            <p>文件：{(kbData?.storage_name as string) ?? '—'}</p>
          </ConfigCard>
          <ConfigCard title="图数据库绑定">
            <p>实例：{(kbData?.graph_store_name as string) ?? '未绑定'}</p>
            <p>命名空间：{cfg?.graph?.namespace ?? '—'}</p>
            <p>抽取：{cfg?.graph?.enabled ? '开启' : '关闭'}</p>
          </ConfigCard>
          <ConfigCard title="解析与富化">
            <p>切块：{cfg?.processing?.chunk_strategy_code ?? '—'}</p>
            <p>图谱富化：{cfg?.graph?.enabled ? '开启' : '关闭'}</p>
          </ConfigCard>
        </div>
      </section>
    </div>
  )
}

/* ===================== 文档 ===================== */

function DocumentsTab({ kbId, onUpload }: { kbId: number; onUpload: () => void }) {
  const docs = useListKnowledgeBaseDocuments(kbId)
  const items = (docs.data?.data ?? []) as Array<Record<string, any>>
  const cancel = useCancelKnowledgeBaseAttempt()
  const retry = useRetryKnowledgeBaseAttempt()
  const queryClient = useQueryClient()
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })
  }
  return (
    <section className="card">
      <div className="toolbar">
        <span className="hint">文档、版本与索引状态是一级资产；同名重传即文件替换（新版本）。</span>
        <span className="spacer" />
        <button type="button" className="btn primary" onClick={onUpload}><Upload className="ic ic-sm" />上传文档</button>
      </div>
      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr><th>文档</th><th>版本</th><th>索引状态</th><th>图谱</th><th>分块</th><th>更新时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            {items.map((d) => (
              <tr key={d.id}>
                <td><b>{d.title}</b>{d.folder_path ? <div className="hint">{d.folder_path}</div> : null}</td>
                <td>v{d.version_no ?? '—'}</td>
                <td><StateBadge state={d.query_state} /></td>
                <td><StateBadge state={d.graph_state} /></td>
                <td className="num">{d.chunk_count ?? 0}</td>
                <td>{formatDate(d.updated_at ?? null)}</td>
                <td>
                  {d.active_attempt_id && d.query_state === 'building' ? (
                    <button type="button" className="btn sm" disabled={cancel.isPending}
                      onClick={() => cancel.mutate({ kbId, attemptId: d.active_attempt_id }, { onSuccess: () => { toast.success('已取消加工'); refresh() }, onError: (e) => toast.error(apiErrorMessage(e)) })}>
                      <Square className="ic ic-sm" />取消
                    </button>
                  ) : d.query_state === 'failed' && d.active_attempt_id ? (
                    <button type="button" className="btn sm" disabled={retry.isPending}
                      onClick={() => retry.mutate({ kbId, attemptId: d.active_attempt_id!, data: { from_stage: 'parse' } }, { onSuccess: () => { toast.success('已从解析阶段重跑'); refresh() }, onError: (e) => toast.error(apiErrorMessage(e)) })}>
                      <Play className="ic ic-sm" />重跑
                    </button>
                  ) : <span className="hint">—</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {items.length === 0 ? <div className="empty"><div className="e-t">暂无文档</div><p>上传第一个文档将触发物理 Collection 懒建与加工链。</p></div> : null}
      </div>
    </section>
  )
}

/* ===================== 文档加工（流程 + Trace） ===================== */

function ProcessingTab({ kbId }: { kbId: number }) {
  const attempts = useListKnowledgeBaseAttempts(kbId)
  const rows = (attempts.data?.data ?? []) as Array<Record<string, any>>
  const latest = rows[0]
  return (
    <div className="col" style={{ gap: 14 }}>
      {latest ? (
        <>
          <section className="card pad">
            <div className="split">
              <div>
                <h2>加工尝试 #{latest.id}</h2>
                <p className="sub">状态 {latest.status} · fencing {String(latest.fencing_token).slice(0, 8)}… · 资源快照已冻结</p>
              </div>
              <StateBadge state={latest.status} />
            </div>
            <div className="flow-steps">
              {['parse', 'chunk', 'embed', 'vector_index', 'queryable'].map((s) => {
                const run = (latest.stage_runs ?? []).find((r: Record<string, any>) => r.stage === s)
                const state = run?.status ?? 'skipped'
                return (
                  <div key={s} className={cn('flow-step', state === 'succeeded' && 'done', state === 'running' && 'active')}>
                    <span className="flow-dot" />
                    <b>{STAGE_LABEL[s] ?? s}</b>
                    <small>
                      {state === 'succeeded' ? '完成' : state === 'running' ? `${run?.progress ?? 0}%`
                        : state === 'skipped' ? '跳过' : state === 'failed' ? (run?.error_code ?? '失败') : '等待'}
                    </small>
                  </div>
                )
              })}
            </div>
          </section>
          <section className="card">
            <div className="pad" style={{ paddingBottom: 0 }}><h3>执行 Trace</h3><p className="sub">按阶段记录状态、进度与错误码；主链可查询后富化并行。</p></div>
            <ol className="trace-list">
              {(latest.stage_runs ?? []).map((r: Record<string, any>, i: number) => (
                <li key={i} className={cn('trace-entry', r.status === 'succeeded' && 'done', r.status === 'running' && 'active', r.status === 'queued' && 'pending')}>
                  <div className="trace-body">
                    <div className="split">
                      <b>{STAGE_LABEL[r.stage] ?? r.stage}</b>
                      <StateBadge state={r.status} />
                    </div>
                    {r.error_code ? <p className="hint mono">error_code: {r.error_code}</p> : null}
                    <p className="hint">{formatDate(r.started_at ?? null)} → {formatDate(r.finished_at ?? null)}</p>
                  </div>
                </li>
              ))}
            </ol>
          </section>
        </>
      ) : (
        <div className="empty"><div className="e-t">暂无加工尝试</div><p>上传文档后此处展示最新 Attempt 的流程与 Trace。</p></div>
      )}
    </div>
  )
}

/* ===================== 图谱构建 ===================== */

function GraphTab({ kbId, enabled }: { kbId: number; enabled: boolean }) {
  const builds = useListKnowledgeBaseGraphBuilds(kbId)
  const start = useStartKnowledgeBaseGraphBuild()
  const pause = usePauseKnowledgeBaseGraphBuild()
  const cancel = useCancelKnowledgeBaseGraphBuild()
  const queryClient = useQueryClient()
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })
  const rows = (builds.data?.data ?? []) as Array<Record<string, any>>
  return (
    <section className="card">
      <div className="toolbar">
        <span className="hint">{enabled ? '图谱使用本库绑定的图数据库实例；构建独立于 RAG 主索引。' : '知识库未启用图谱——请在设置侧栏的知识图谱分组开启。'}</span>
        <span className="spacer" />
        <button type="button" className="btn" disabled={!enabled || start.isPending}
          onClick={() => start.mutate({ kbId, data: { scope: 'failed_only', write_mode: 'merge' } },
            { onSuccess: () => { toast.success('失败文档重试批次已创建'); refresh() }, onError: (e) => toast.error(apiErrorMessage(e)) })}>
          重跑失败文档
        </button>
        <button type="button" className="btn primary" disabled={!enabled || start.isPending}
          onClick={() => start.mutate({ kbId, data: { scope: 'all_queryable', write_mode: 'merge' } },
            { onSuccess: () => { toast.success('图谱构建批次已创建'); refresh() }, onError: (e) => toast.error(apiErrorMessage(e)) })}>
          <GitBranch className="ic ic-sm" />构建图谱
        </button>
      </div>
      <div className="table-wrap">
        <table className="tbl">
          <thead><tr><th>批次</th><th>范围 / 写入</th><th>状态</th><th>文档</th><th>时间</th><th>操作</th></tr></thead>
          <tbody>
            {rows.map((b) => (
              <tr key={b.id}>
                <td>#{b.id}</td>
                <td>{b.scope} · {b.write_mode}</td>
                <td><StateBadge state={b.status} /></td>
                <td>{b.document_count ?? '—'}{b.document_stats ? `（成 ${b.document_stats.succeeded ?? 0} / 败 ${b.document_stats.failed ?? 0}）` : ''}</td>
                <td>{formatDate(b.queued_at ?? null)}</td>
                <td>
                  {['queued', 'running'].includes(b.status) ? (
                    <div className="row" style={{ gap: 6 }}>
                      <button type="button" className="btn sm" onClick={() => pause.mutate({ kbId, buildId: b.id }, { onSuccess: () => { toast.success('已暂停（RAG 不受影响）'); refresh() }, onError: (e) => toast.error(apiErrorMessage(e)) })}>暂停</button>
                      <button type="button" className="btn sm danger" onClick={() => cancel.mutate({ kbId, buildId: b.id }, { onSuccess: () => { toast.success('已取消'); refresh() }, onError: (e) => toast.error(apiErrorMessage(e)) })}>取消</button>
                    </div>
                  ) : <span className="hint">—</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 ? <div className="empty"><div className="e-t">暂无图谱构建批次</div><p>图谱构建只读取已可查询的文档版本，并写入已绑定的图数据库实例。</p></div> : null}
      </div>
    </section>
  )
}

/* ===================== 索引与迁移 ===================== */

function IndexesTab({ kbId }: { kbId: number }) {
  const revisions = useListKnowledgeBaseIndexRevisions(kbId)
  const rows = (revisions.data?.data ?? []) as Array<Record<string, any>>
  return (
    <section className="card">
      <div className="toolbar">
        <span className="hint">结构变更创建影子修订；验证后原子切换，旧修订保留到回滚窗口结束。</span>
      </div>
      <div className="table-wrap">
        <table className="tbl">
          <thead><tr><th>Revision</th><th>状态</th><th>配置代次</th><th>指纹</th><th>激活时间</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td><b>r{r.revision}</b></td>
                <td><StateBadge state={r.state} /></td>
                <td>v{r.config_revision}</td>
                <td className="mono">{String(r.compatibility_fingerprint ?? '').slice(0, 12)}…</td>
                <td>{formatDate(r.activated_at ?? null)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 ? <div className="empty"><div className="e-t">暂无索引修订</div><p>保存知识库配置后创建首个修订。</p></div> : null}
      </div>
    </section>
  )
}

/* ===================== 上传抽屉（直配链 + 覆写白名单） ===================== */

function KBUploadDrawer({ open, onClose, kbId }: { open: boolean; onClose: () => void; kbId: number }) {
  const [file, setFile] = useState<File | null>(null)
  const [tags, setTags] = useState('')
  const [chunkSize, setChunkSize] = useState('')
  const [disableSummary, setDisableSummary] = useState(false)
  const [disableGraph, setDisableGraph] = useState(false)
  const upload = useUploadKnowledgeBaseDocument()
  const queryClient = useQueryClient()

  const submit = async () => {
    if (!file) {
      toast.error('请选择文件')
      return
    }
    const overrides: Record<string, unknown> = {}
    if (chunkSize.trim()) overrides.chunk = { chunk_size: Number(chunkSize) }
    if (disableSummary) overrides.disable_summary = true
    if (disableGraph) overrides.disable_graph = true
    try {
      const form = new FormData()
      form.append('file', file)
      if (tags.trim()) form.append('tags', tags.trim())
      if (Object.keys(overrides).length) form.append('overrides_json', JSON.stringify(overrides))
      const resp = await upload.mutateAsync({ kbId, data: form } as never)
      toast.success(`已接入：v${resp.data.version_no} · Attempt #${resp.data.attempt_id} · DAG 已入队`)
      void queryClient.invalidateQueries({ queryKey: ['/api/v1/knowledge-bases'] })
      setFile(null); setTags(''); setChunkSize(''); setDisableSummary(false); setDisableGraph(false)
      onClose()
    } catch (err) {
      toast.error(apiErrorMessage(err) || '上传失败')
    }
  }

  return (
    <PipelineDrawer open={open} onClose={onClose} title="上传文档"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button type="button" className="btn primary" disabled={upload.isPending || !file} onClick={() => void submit()}>
            <Upload className="ic ic-sm" />开始上传与加工
          </button>
        </>
      }>
      <div className="field">
        <span className="label">文件 *</span>
        <input className="input" type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        <p className="hint">同名重传 = 文件替换（创建新版本）；内容一致则复用版本仅新增加工尝试。</p>
      </div>
      <div className="field"><span className="label">标签（逗号分隔）</span>
        <input className="input" value={tags} onChange={(e) => setTags(e.target.value)} /></div>
      <div className="field"><span className="label">切块覆写（可选）</span>
        <input className="input" placeholder="chunk size（留空继承 KB 默认）" value={chunkSize} onChange={(e) => setChunkSize(e.target.value)} /></div>
      <div className="field"><span className="label">富化覆写</span>
        <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={disableSummary} onChange={(e) => setDisableSummary(e.target.checked)} />本文件不生成摘要</label>
        <label className="row" style={{ gap: 6 }}><input type="checkbox" checked={disableGraph} onChange={(e) => setDisableGraph(e.target.checked)} />本文件不做图谱抽取</label>
        <p className="hint">覆写仅限解析/OCR/表格/切块/富化白名单；嵌入模型、向量库与索引修订不可临时替换。</p>
      </div>
    </PipelineDrawer>
  )
}

/* ===================== 小组件 ===================== */

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <span className="hint">{label}</span>
      <b>{value}</b>
    </div>
  )
}

function ConfigCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="config-card">
      <div className="hint" style={{ marginBottom: 4 }}>{title}</div>
      <div style={{ fontSize: 13 }}>{children}</div>
    </div>
  )
}

function StateBadge({ state }: { state?: string }) {
  const cls =
    state === 'queryable' || state === 'succeeded' || state === 'active' || state === 'ready' ? 'ok'
    : state === 'failed' || state === 'error' ? 'fail'
    : state === 'partial' || state === 'paused' || state === 'retiring' || state === 'provisioning' || state === 'pending' || state === 'building' || state === 'validating' || state === 'queued' || state === 'running' ? 'info'
    : 'muted'
  return <span className={`badge ${cls}`}>{state ?? '—'}</span>
}
