/**
 * 知识库工作台（Workbench）：
 * 紧密围绕真实 API 数据流渲染，包含五个工作台 Tab：
 * 1. 概览：运行状态指标、资源就绪情况、当前生效配置摘要（模型/存储/图谱/解析）
 * 2. 文档：文档列表、到达态与索引进度、按条件筛选、文档操作（详情/重跑/取消/删除）
 * 3. 文档加工：当前 Attempt 事实上下文、执行流程 6 阶段、执行 Trace 时间轴
 * 4. 图谱构建：图谱批次管理、文档抽取与写入进度、当前图谱实体/关系概览
 * 5. 索引修订：Index Revision 历史（合同冻结，首次保存后不可变）
 *
 * 生命周期：创建（draft）→ 完成配置（建立索引合同）→ 上传使用。
 * 未配置的知识库进入工作台时自动打开配置侧栏；配置保存前上传入口禁用。
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  CircleSlash,
  Clock,
  Cpu,
  Database,
  ExternalLink,
  FileText,
  GitBranch,
  HardDrive,
  Layers,
  Loader2,
  Network,
  Pause,
  Play,
  RefreshCw,
  RotateCw,
  Settings2,
  SlidersHorizontal,
  Square,
  Trash2,
  Upload,
  X,
  Info,
  FileSearch, Scissors, Sparkles,
} from 'lucide-react'
import { FormCard } from '@/components/form-kit'
import { useQueryClient } from '@tanstack/react-query'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from '@/components/ui/sheet'
import { toast } from 'sonner'

import {
  useGetKnowledgeBase,
  useGetKnowledgeBaseConfig,
  useGetKnowledgeBaseAttempt,
  useListKnowledgeBaseConfigOptions,
  useListKnowledgeBaseDocuments,
  useListKnowledgeBaseAttempts,
  useListKnowledgeBaseDocumentChunks,
  useListKnowledgeBaseGraphBuilds,
  useStartKnowledgeBaseGraphBuild,
  usePauseKnowledgeBaseGraphBuild,
  useCancelKnowledgeBaseGraphBuild,
  useListKnowledgeBaseIndexRevisions,
  useUploadKnowledgeBaseDocument,
  useCancelKnowledgeBaseAttempt,
  useRetryKnowledgeBaseAttempt,
  useDeleteKnowledgeBase,
} from '@/api/generated/pipeline/pipeline'
import { apiErrorMessage } from '@/lib/apiError'
import { refreshKb } from '@/lib/kbCache'
import {
  kbTypeLabel as kbTypeLabelOf,
  chunkParamLabel,
  chunkParamValue,
  chunkParamsSummary,
  chunkStrategyLabel,
  graphBuildStatusLabel,
  graphScopeLabel,
  graphWriteModeLabel,
  kbStatusMeta,
  kbTypeLabel,
  metricDisplay,
  queryStateLabel,
  revisionStateMeta,
  stageErrorCodeLabel,
} from '@/lib/terms'
import { formatDate, formatDuration, formatRelativeTime } from '@/lib/format'
import { KBSettingsDialog } from '@/features/pipeline/components/KBSettingsDialog'
import { ConfirmDialog } from '@/features/workbench/components/ConfirmDialog'
import { KbCover } from '@/features/pipeline/components/KbCover'
import { PipelinePager } from '@/features/pipeline/components/PipelinePager'
import { ToolbarSearch } from '@/components/mgmt-bits'
import { GraphExploreView } from '@/features/graph/pages/GraphExplorePage'
import '@/features/pipeline/pipeline.css'

const TABS = [
  { key: 'overview', label: '概览' },
  { key: 'documents', label: '文档' },
  { key: 'graph', label: '图谱构建' },
  { key: 'graph_explore', label: '图谱探索' },
  { key: 'indexes', label: '索引修订' },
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

/** Attempt 状态 → 徽章文案/配色/图标（Trace 与详情抽屉共用）。
 *  状态枚举与后端一致：queued / running / queryable / partial / failed / cancelled / skipped。
 *  skipped（富化开关关闭/输入不可用/前置失败）不得回退成「排队中」。 */
function attemptStatusMeta(status: string | undefined): {
  label: string
  cls: string
  icon: ReactNode
} {
  switch (status) {
    case 'succeeded':
    case 'queryable':
      return { label: status === 'queryable' ? '可查询' : '成功', cls: 'ok', icon: <CheckCircle2 className="ic ic-sm" /> }
    case 'partial':
      return { label: '部分成功', cls: 'warn', icon: <AlertCircle className="ic ic-sm" /> }
    case 'running':
      return { label: '运行中', cls: 'info', icon: <Loader2 className="ic ic-sm ic-spin" /> }
    case 'failed':
      return { label: '失败', cls: 'err', icon: <AlertCircle className="ic ic-sm" /> }
    case 'cancelled':
      return { label: '已取消', cls: 'warn', icon: <Square className="ic ic-sm" /> }
    case 'skipped':
      return { label: '已跳过', cls: 'neutral', icon: <CircleSlash className="ic ic-sm" /> }
    default:
      return { label: '排队中', cls: 'neutral', icon: <Clock className="ic ic-sm" /> }
  }
}

function AttemptStatusBadge({ status }: { status: string | undefined }) {
  const meta = attemptStatusMeta(status)
  return (
    <span className={`badge ${meta.cls}`}>
      {meta.icon}
      {meta.label}
    </span>
  )
}

function formatBytes(bytes: number | null | undefined): string {
  if (bytes == null || Number.isNaN(Number(bytes))) return '—'
  const n = Number(bytes)
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`
}

/**
 * 阶段运行耗时徽章（started→finished）。
 * 重跑沿用（resumed）阶段不显示：其时间戳继承自旧 Attempt（当时真实执行的时间），
 * 放在当前 Attempt 的流水里会被误读成本次执行耗时（如显示 2h4m）。
 */
function stageDuration(r: Record<string, any>): string {
  if (r.resumed) return ''
  if (r.started_at && r.finished_at) {
    return formatDuration((new Date(r.finished_at).getTime() - new Date(r.started_at).getTime()) / 1000)
  }
  return ''
}

/** Attempt 终态集合：轮询观察到此状态即停表并刷新关联查询。 */
const ATTEMPT_TERMINAL_STATUSES = ['queryable', 'partial', 'failed', 'cancelled']

/** trace artifacts.artifact_type → 中文标签（主链四阶段；未知类型回退原码）。 */
const ARTIFACT_TYPE_LABELS: Record<string, string> = {
  source_stored_output: '落盘产物',
  parse_output: '解析产物',
  chunk_output: '分块产物',
  embed_output: '嵌入产物',
  vector_index_output: '向量写入产物',
  summary_output: '摘要产物',
  auto_tag_output: '标签产物',
  questions_output: '问题产物',
  graph_extract_output: '图谱抽取产物',
  graph_index_output: '图谱写入产物',
}

/** 短值截断（哈希/指纹类）。 */
function shortToken(v: unknown, n = 20): string | null {
  const s = v == null ? '' : String(v)
  if (!s) return null
  return s.length > n ? `${s.slice(0, n)}…` : s
}

/** 对象 → `k=v · k=v` 串（空对象返回 null）。 */
function kvSummary(obj: Record<string, any> | undefined | null): string | null {
  const entries = Object.entries(obj ?? {}).filter(([, v]) => v != null)
  if (entries.length === 0) return null
  return entries.map(([k, v]) => `${k}=${v}`).join(' · ')
}

/**
 * 阶段 → 该阶段实际生效的规则/参数明细行（来源：Attempt 冻结快照，
 * 与 Attempt 概览「切块参数（冻结快照）」同口径）。空值行过滤，无明细返回空数组。
 * modelLabel：config_id → 业务展示名解析器（由调用方经配置选项列表提供）。
 */
function stageDetailRows(
  stage: string,
  attempt: Record<string, any> | undefined,
  modelLabel: (configId: number) => string | undefined,
): Array<{ k: string; v: string }> {
  if (!attempt) return []
  const snap = (attempt.effective_config_snapshot ?? {}) as Record<string, any>
  const res = (attempt.resource_snapshot ?? {}) as Record<string, any>
  const rows: Array<{ k: string; v: string }> = []
  const push = (k: string, v: unknown) => {
    if (v == null || v === '') return
    rows.push({ k, v: String(v) })
  }

  switch (stage) {
    case 'source_stored': {
      const st = (res.storage ?? {}) as Record<string, any>
      push('存储对象', st.object_key)
      push('文件大小', st.bytes != null ? formatBytes(st.bytes) : null)
      push('内容校验', shortToken(st.checksum))
      break
    }
    case 'parse': {
      const parser = (snap.parser ?? {}) as Record<string, Record<string, any>>
      for (const [group, route] of Object.entries(parser)) {
        const engine = route?.parsing_engine_id != null ? `解析引擎 #${route.parsing_engine_id}` : '内置默认解析器'
        const fallback = route?.fallback_engine_id != null ? ` · 备选 #${route.fallback_engine_id}` : ''
        const nParams = Object.keys(route?.parameter_overrides ?? {}).length
        push(`解析路由 ${group.toUpperCase()}`, `${engine}${fallback}${nParams > 0 ? ` · 参数覆写 ${nParams} 项` : ''}`)
      }
      push('OCR 参数', kvSummary(snap.ocr))
      push('表格解析参数', kvSummary(snap.table))
      break
    }
    case 'normalize':
    case 'chunk': {
      // 优先 Attempt 实际生效事实（chunk 产物冻结的 chunk_params；历史 Attempt
      // 由后端读产物文件头回填），快照仅作产物缺失时的回退口径
      const eff = (attempt.chunk_effective ?? {}) as Record<string, any>
      const effParams = (eff.chunk_params ?? {}) as Record<string, any>
      const hasEff = !!eff.chunk_code || Object.keys(effParams).length > 0
      if (hasEff) {
        push('切块策略', eff.chunk_code ? chunkStrategyLabel(String(eff.chunk_code)) : null)
        for (const [k, v] of Object.entries(effParams)) {
          if (v == null) continue
          push(chunkParamLabel(k), chunkParamValue(v))
        }
        push('切块数量', eff.total != null ? `${Number(eff.total).toLocaleString()} 条` : null)
        break
      }
      const chunk = (snap.chunk ?? {}) as Record<string, any>
      push('切块策略', chunk.chunk_strategy_code ? chunkStrategyLabel(String(chunk.chunk_strategy_code)) : null)
      const base = (chunk.chunk_params ?? {}) as Record<string, any>
      const over = (chunk.overrides ?? {}) as Record<string, any>
      const merged: Record<string, any> = { ...base, ...over }
      for (const [k, v] of Object.entries(merged)) {
        if (v == null) continue
        push(chunkParamLabel(k), over[k] != null ? `${chunkParamValue(v)}（覆写）` : chunkParamValue(v))
      }
      break
    }
    case 'embed': {
      const emb = (res.embedding ?? {}) as Record<string, any>
      const label = emb.config_id != null ? modelLabel(Number(emb.config_id)) : undefined
      push('嵌入模型', label ?? (emb.model_name ? `${emb.provider ? `${emb.provider} · ` : ''}${emb.model_name}` : null))
      push('向量维度', emb.dimension != null ? `${emb.dimension} 维` : null)
      push('最大输入长度', emb.max_input_length != null ? `${emb.max_input_length} tokens` : null)
      break
    }
    case 'vector_index': {
      const col = (res.collection ?? {}) as Record<string, any>
      push('写入向量库', col.vector_db_name ? `${col.vector_db_name}${col.provider ? `（${col.provider}）` : ''}` : null)
      push('Collection', col.physical_name)
      push('向量维度', col.dimension != null ? `${col.dimension} 维` : null)
      push('距离度量', col.distance_metric ? metricDisplay(String(col.distance_metric)) : null)
      break
    }
    case 'queryable': {
      const rev = (res.index_revision ?? {}) as Record<string, any>
      push('索引修订', rev.revision != null ? `r${rev.revision}` : null)
      push('配置代次', rev.config_revision != null ? `v${rev.config_revision}` : null)
      push('兼容指纹', shortToken(rev.compatibility_fingerprint))
      break
    }
    case 'summary':
    case 'auto_tag':
    case 'questions': {
      const enrichment = (snap.enrichment ?? {}) as Record<string, any>
      if (stage in enrichment) push('富化开关', enrichment[stage] ? '启用' : '关闭（跳过）')
      const role = stage === 'summary' ? 'summary' : stage === 'auto_tag' ? 'metadata' : 'question_generation'
      const binding = ((snap.models ?? {})[role] ?? {}) as Record<string, any>
      if (binding.config_id != null) push('生成模型', modelLabel(Number(binding.config_id)) ?? `LLM 配置 #${binding.config_id}`)
      break
    }
    case 'graph_extract':
    case 'graph_index': {
      const graph = (res.graph ?? {}) as Record<string, any>
      push('图数据库', graph.graph_store_id != null ? `图数据库 #${graph.graph_store_id}` : null)
      push('图命名空间', graph.namespace || null)
      if (stage === 'graph_extract') {
        const binding = ((snap.models ?? {}).graph_extract ?? {}) as Record<string, any>
        if (binding.config_id != null) push('抽取模型', modelLabel(Number(binding.config_id)) ?? `LLM 配置 #${binding.config_id}`)
      }
      break
    }
    default:
      break
  }
  return rows
}

export function Component() {
  const { id } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const kbId = Number(id)
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('documents')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [graphBuildOpen, setGraphBuildOpen] = useState(false)
  const [traceDoc, setTraceDoc] = useState<Record<string, any> | null>(null)
  const [detailDoc, setDetailDoc] = useState<Record<string, any> | null>(null)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleteBusy, setDeleteBusy] = useState(false)
  const deleteKb = useDeleteKnowledgeBase()

  // 核心数据获取
  const kbQuery = useGetKnowledgeBase(kbId, { query: { enabled: kbId > 0 } })
  const kbData = kbQuery.data?.data as Record<string, any> | undefined
  const configQuery = useGetKnowledgeBaseConfig(kbId, { query: { enabled: kbId > 0 } })
  const cfg = configQuery.data?.data as Record<string, any> | undefined

  // 配置门槛：配置行存在（首次保存已完成）才允许上传文档
  const kbConfigured = !!cfg
  // 未配置的知识库首次进入工作台：自动打开配置侧栏，引导「创建 → 配置 → 上传」
  const autoConfigPrompted = useRef(false)
  useEffect(() => {
    if (kbId > 0 && configQuery.isSuccess && !cfg && !autoConfigPrompted.current) {
      autoConfigPrompted.current = true
      setSettingsOpen(true)
    }
  }, [kbId, configQuery.isSuccess, cfg])

  const kbName = kbData?.name || `知识库 #${kbId}`
  const activeRev = cfg?.active_index_revision_id || kbData?.active_index_revision_id
  const activeRevText = activeRev ? `r${activeRev} active` : '未激活索引'
  const storageText = kbData?.storage_name || '本地存储'
  const kbTypeLabel = kbTypeLabelOf(kbData?.kb_type)

  // 未开启知识图谱时不展示「图谱构建 / 图谱探索」页签
  const graphEnabled = !!cfg?.graph?.enabled
  const visibleTabs = TABS.filter(
    (t) => graphEnabled || (t.key !== 'graph' && t.key !== 'graph_explore'),
  )
  useEffect(() => {
    if (!graphEnabled && (tab === 'graph' || tab === 'graph_explore')) setTab('documents')
  }, [graphEnabled, tab])

  const confirmDeleteKb = async () => {
    setDeleteBusy(true)
    try {
      await deleteKb.mutateAsync({ kbId })
      refreshKb(queryClient, kbId)
      setDeleteOpen(false)
      navigate('/pipeline/libraries')
    } catch (err) {
      toast.error(apiErrorMessage(err))
    } finally {
      setDeleteBusy(false)
    }
  }

  return (
    <div className="pl app-page">
      {/* 顶部面包屑与标题区 */}
      <header className="page-head" style={{ marginBottom: 16 }}>

        <div className="kb-head-card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, minWidth: 0 }}>
            <KbCover seed={kbId} name={kbName} width={64} height={64} radius={12} />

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
                  <span className="status" style={{ fontSize: 11.5, padding: '2px 8px' }}>{kbStatusMeta(kbData?.status).label}</span>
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
              className="btn danger"
              aria-label={`删除知识库 ${kbName}`}
              onClick={() => setDeleteOpen(true)}
            >
              <Trash2 className="ic ic-sm" /> 删除知识库
            </button>
          </div>
        </div>
      </header>

      {/* 工作台页签导航（图谱页签仅在开启知识图谱后展示） */}
      <nav className="work-nav" aria-label="知识库工作台标签">
        {visibleTabs.map((t) => (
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
            uploadDisabled={!kbConfigured}
            onManageConfig={() => setSettingsOpen(true)}
            onUpload={() => setUploadOpen(true)}
            onOpenTrace={(doc) => setTraceDoc(doc)}
            onOpenDetail={(doc) => setDetailDoc(doc)}
          />
        )}
        {tab === 'graph' && graphEnabled && (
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
        {tab === 'graph_explore' && graphEnabled && (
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
      <ConfirmDialog
        open={deleteOpen}
        title="删除知识库"
        message={`将物理删除知识库「${kbName}」的全部数据：文档、版本、加工记录、向量集合、图谱数据与源文件，操作不可恢复。`}
        confirmLabel="删除知识库"
        busy={deleteBusy}
        onConfirm={() => void confirmDeleteKb()}
        onCancel={() => setDeleteOpen(false)}
      />
      {uploadOpen && (
        <UploadDocumentModal
          open={uploadOpen}
          onClose={() => setUploadOpen(false)}
          kbId={kbId}
          cfg={cfg}
        />
      )}
      {graphBuildOpen && (
        <GraphBuildModal
          open={graphBuildOpen}
          onClose={() => setGraphBuildOpen(false)}
          kbId={kbId}
        />
      )}
      <DocumentTraceDrawer
        open={!!traceDoc}
        onClose={() => setTraceDoc(null)}
        kbId={kbId}
        doc={traceDoc}
        cfg={cfg}
      />
      <DocumentDetailDrawer
        open={!!detailDoc}
        onClose={() => setDetailDoc(null)}
        kbId={kbId}
        doc={detailDoc}
        onOpenTrace={(d) => {
          // 详情 → Trace：切换抽屉，避免两层 Sheet 叠放
          setDetailDoc(null)
          setTraceDoc(d)
        }}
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
  // 配置侧可选资源目录：绑定 config_id → 业务展示名的唯一解析来源
  const optionsQuery = useListKnowledgeBaseConfigOptions()
  const kbOptions = (optionsQuery.data?.data ?? {}) as {
    embedding_models?: Array<{ id: number; model_display_name: string; dimension?: number | null }>
    rerank_models?: Array<{ id: number; model_display_name: string }>
    llm_models?: Array<{ id: number; model_display_name: string }>
    vector_databases?: Array<{ id: number; vector_db_name: string; vector_db_display_name?: string }>
    graph_stores?: Array<{ id: number; name: string }>
  }

  // 模型配置：概览以「知识库配置」保存的绑定为准（config_id → 展示名），
  // 旧快照的 model_key 与运行时摘要仅作兜底
  const modelBindings = (cfg?.model_bindings ?? []) as Array<{ role: string; config_id?: number; model_key?: string; dimension?: number | null }>
  const bindingOf = (role: string) => modelBindings.find((m) => m.role === role)
  const optionLabel = (list: Array<{ id: number; model_display_name?: string; vector_db_display_name?: string; name?: string }> | undefined, id?: number | null) => {
    if (id == null) return undefined
    const row = list?.find((x) => x.id === id)
    return row?.model_display_name ?? row?.vector_db_display_name ?? row?.name
  }

  const embedBinding = bindingOf('embedding')
  const embedName = optionLabel(kbOptions.embedding_models, embedBinding?.config_id)
  const embedDim = embedBinding?.dimension ?? null
  const rerankBinding = modelBindings.find((m) => m.role === 'rerank' || m.role === 'reranker')
  const rerankName = optionLabel(kbOptions.rerank_models, rerankBinding?.config_id)
  const summaryBinding = bindingOf('summary')
  const summaryName = optionLabel(kbOptions.llm_models, summaryBinding?.config_id)
  const graphExtractBinding = bindingOf('graph_extract')
  const graphExtractName = optionLabel(kbOptions.llm_models, graphExtractBinding?.config_id)

  const embedModel = embedName
    ? (embedDim ? `${embedName} · ${embedDim} 维` : embedName)
    : embedBinding?.model_key || kbData?.embedding_model || null
  const rerankModel = rerankName || rerankBinding?.model_key || null
  const summaryModel = summaryName || summaryBinding?.model_key || null

  // 存储与图数据库：实例名优先取配置绑定（管理页填写的展示名），运行时摘要兜底
  const storageName = kbData?.storage_name || '本地存储'
  const vectorStoreName = optionLabel(kbOptions.vector_databases, cfg?.index?.vector_database_id)
    || kbData?.vector_store_name || null
  const primaryCollection = kbData?.primary_collection as { collection_name?: string; dimension?: number } | undefined
  const distanceMetric = cfg?.index?.distance_metric || 'COSINE'
  const isHybrid = !!(cfg?.index?.hybrid_enabled) || kbData?.index_strategy === 'rag_hybrid'
  const isParentChild = !!cfg?.index?.parent_child_enabled

  const graphEnabled = !!cfg?.graph?.enabled
  const graphStoreId = (cfg?.graph?.graph_store_id ?? null) as number | null
  const graphStoreName = optionLabel(kbOptions.graph_stores, graphStoreId)
    || kbData?.graph_store_name
    || (graphEnabled && graphStoreId != null ? `图数据库 #${graphStoreId}` : null)
  const graphNamespace = graphEnabled ? (cfg?.graph?.namespace || `kb_${kbId}`) : '—'

  // 解析与分块
  const chunkStrategy = cfg?.processing?.chunk_strategy_code || 'simple'
  const chunkSize = cfg?.processing?.chunk_params?.chunk_size ?? 800
  const chunkOverlap = cfg?.processing?.chunk_params?.chunk_overlap ?? 80

  // 向量维度：显式选择 > 活跃集合事实 > 模型默认档位
  const embedOption = kbOptions.embedding_models?.find((m) => m.id === embedBinding?.config_id)
  const vectorDim = embedBinding?.dimension
    ?? primaryCollection?.dimension
    ?? embedOption?.dimension
    ?? null

  return (
    <div className="overview">
      {/* 当前配置卡片 */}
      <section className="config-section">
        <div className="config-section-head">
          <div>
            <h2>
              <SlidersHorizontal className="ic ic-sm" style={{ color: 'var(--primary)' }} />
              当前配置
            </h2>
            <div className="sub">资源绑定与索引合同一览；变更经顶部「知识库配置」调整，结构性变更走索引迁移。</div>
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
                      {vectorDim ? <span className="cfg-param-tag">{vectorDim} 维</span> : null}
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
                    <span className="cfg-pill cfg-pill-cyan">{metricDisplay(distanceMetric)}</span>
                    <span className={`cfg-pill ${isHybrid ? 'cfg-pill-purple' : 'cfg-pill-blue'}`}>
                      {isHybrid ? '混合检索 (Hybrid)' : '向量检索 (Dense)'}
                    </span>
                    {isParentChild ? <span className="cfg-pill cfg-pill-emerald">父子分块</span> : null}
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
              {graphEnabled ? (
                <div className="config-kv-row">
                  <span className="k">图谱抽取 LLM</span>
                  <span className="v">
                    {graphExtractName ? (
                      <span className="cfg-pill cfg-pill-fuchsia" title={graphExtractName}>
                        <code>{graphExtractName}</code>
                      </span>
                    ) : (
                      <span className="cfg-badge-muted">未绑定</span>
                    )}
                  </span>
                </div>
              ) : null}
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
                    <span className="cfg-pill cfg-pill-amber">{chunkStrategyLabel(chunkStrategy)}</span>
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
  uploadDisabled,
  onManageConfig,
  onUpload,
  onOpenTrace,
  onOpenDetail,
}: {
  kbId: number
  /** 知识库未完成配置（无配置行）时禁用上传，引导先完成配置 */
  uploadDisabled?: boolean
  onManageConfig?: () => void
  onUpload: () => void
  onOpenTrace: (doc: Record<string, any>) => void
  onOpenDetail: (doc: Record<string, any>) => void
}) {
  const docsQuery = useListKnowledgeBaseDocuments(kbId)
  const items = (docsQuery.data?.data ?? []) as Array<Record<string, any>>
  // 加工进度：复用 attempts 列表缓存（与 Trace 抽屉同查询键），以运行中阶段真实进度渲染；
  // 存在 queued/running 尝试时每 2s 轮询，全部终态自动停表
  const attemptsQuery = useListKnowledgeBaseAttempts(kbId, {
    query: {
      enabled: kbId > 0,
      refetchInterval: (query) => {
        const rows = (query.state.data?.data ?? []) as Array<Record<string, any>>
        const active = rows.some((a) => a.status === 'queued' || a.status === 'running')
        return active ? 2000 : false
      },
    },
  })
  const attempts = (attemptsQuery.data?.data ?? []) as Array<Record<string, any>>
  const runningProgressOf = (d: Record<string, any>): number | null => {
    const attempt = d.active_attempt_id != null
      ? attempts.find((a) => a.id === d.active_attempt_id)
      : undefined
    const run = (attempt?.stage_runs ?? []).find((r: Record<string, any>) => r.status === 'running')
    return run?.progress != null ? Math.round(Number(run.progress)) : null
  }
  const cancel = useCancelKnowledgeBaseAttempt()
  const retry = useRetryKnowledgeBaseAttempt()
  const queryClient = useQueryClient()
  const refresh = () => refreshKb(queryClient, kbId)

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
        <div style={{ marginLeft: 'auto', flexShrink: 0, display: 'flex', gap: 10 }}>
          <button type="button" className="btn" disabled={docsQuery.isFetching} onClick={refresh}>
            <RefreshCw className={`ic ic-sm${docsQuery.isFetching ? ' ic-spin' : ''}`} /> 刷新
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={uploadDisabled}
            title={uploadDisabled ? '请先完成知识库配置（嵌入模型 / 向量库 / 存储等）后再上传文档' : undefined}
            onClick={onUpload}
          >
            <Upload className="ic ic-sm" /> 上传文档
          </button>
        </div>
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
              // 运行中阶段暂无进度时以最小条宽呈现（不展示伪造数值）
              const buildProgress = runningProgressOf(d)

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
                          <i style={{ width: `${buildProgress != null ? Math.min(100, Math.max(2, buildProgress)) : 2}%`, display: 'block', height: '100%', background: 'var(--primary)', borderRadius: 2 }} />
                        </div>
                      </div>
                    ) : isFailed ? (
                      <span className="status fail">解析失败</span>
                    ) : (
                      <span className="status">{queryStateLabel(d.query_state)}</span>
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
                        onClick={() => onOpenDetail(d)}
                        title="查看文档详情"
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
                              onSuccess: () => { refresh() },
                              onError: (e) => toast.error(apiErrorMessage(e)),
                            })
                          }}
                        >
                          取消
                        </button>
                      )}

                      {(isFailed || d.active_attempt_status === 'cancelled') && d.active_attempt_id && (
                        <button
                          type="button"
                          className="btn small"
                          style={{ padding: '3px 8px', fontSize: 12 }}
                          disabled={retry.isPending}
                          title="从第一个未完成的阶段续跑（已完成阶段沿用产物）"
                          onClick={() => {
                            retry.mutate({ kbId, attemptId: d.active_attempt_id, data: {} }, {
                              onSuccess: () => { refresh() },
                              onError: (e) => toast.error(apiErrorMessage(e)),
                            })
                          }}
                        >
                          继续重跑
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
            {uploadDisabled ? (
              <>
                <p className="sub" style={{ marginTop: 4 }}>
                  该知识库尚未完成配置（嵌入模型 / 向量库 / 存储等），请先完成配置后再上传文档。
                </p>
                <button type="button" className="btn primary" style={{ marginTop: 16 }} onClick={onManageConfig}>
                  <Settings2 className="ic ic-sm" />前往知识库配置
                </button>
              </>
            ) : (
              <button type="button" className="btn primary" style={{ marginTop: 16 }} onClick={onUpload}>
                <Upload className="ic ic-sm" />立即上传文档
              </button>
            )}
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
   Sheet portal 承载（修复旧 fixed 覆盖层被页面堆叠上下文穿透的问题）；
   视觉语言 = Nebula tokens：badge / progress / mono 数字 / tfd-* 步进器与时间轴。
   ========================================================================= */

const TRACE_FLOW_STEPS = [
  { key: 'source_stored', label: '文件落盘', icon: HardDrive },
  { key: 'parse', label: '解析', icon: FileSearch },
  { key: 'chunk', label: '标准化与分块', icon: Scissors },
  { key: 'embed', label: '嵌入', icon: Sparkles },
  { key: 'vector_index', label: '向量索引', icon: Database },
  { key: 'enrich', label: '富化与图谱', icon: Network },
] as const

function DocumentTraceDrawer({
  open,
  onClose,
  kbId,
  doc: docSnapshot,
  cfg,
}: {
  open: boolean
  onClose: () => void
  kbId: number
  doc: Record<string, any> | null
  cfg: Record<string, any> | undefined
}) {
  const attemptsQuery = useListKnowledgeBaseAttempts(kbId, { query: { enabled: open && kbId > 0 } })
  const attempts = (attemptsQuery.data?.data ?? []) as Array<Record<string, any>>
  // docSnapshot 是打开抽屉时的行快照：订阅同一文档列表键按 id 派生实时数据，
  // refresh/后台失效后抽屉内容随之更新，不再停留在打开前的旧状态
  const docsQuery = useListKnowledgeBaseDocuments(kbId, { query: { enabled: open && kbId > 0 } })
  const docs = (docsQuery.data?.data ?? []) as Array<Record<string, any>>
  const doc = useMemo(
    () => (docSnapshot ? docs.find((d) => d.id === docSnapshot.id) ?? docSnapshot : docSnapshot),
    [docs, docSnapshot],
  )
  const cancel = useCancelKnowledgeBaseAttempt()
  const retry = useRetryKnowledgeBaseAttempt()
  const queryClient = useQueryClient()
  const refresh = () => refreshKb(queryClient, kbId)

  // 知识图谱未开启时：DAG 与 Trace 明细均不展示图谱抽取/写入节点
  const graphEnabled = !!cfg?.graph?.enabled
  const enrichMatch = graphEnabled
    ? ['summary', 'auto_tag', 'graph_extract', 'graph_index']
    : ['summary', 'auto_tag']

  const docAttempts = useMemo(() => {
    if (!doc) return []
    const matched = attempts.filter((a) => {
      if (doc.active_attempt_id && a.id === doc.active_attempt_id) return true
      if (doc.current_version_id && a.document_version_id === doc.current_version_id) return true
      return false
    })
    return matched.length > 0 ? matched : attempts
  }, [attempts, doc])

  const [selectedAttemptId, setSelectedAttemptId] = useState<number | null>(null)

  const currentAttemptFromList = useMemo(() => {
    if (selectedAttemptId) {
      const found = docAttempts.find((a) => a.id === selectedAttemptId)
      if (found) return found
    }
    if (doc?.active_attempt_id) {
      const active = docAttempts.find((a) => a.id === doc.active_attempt_id)
      if (active) return active
    }
    return docAttempts[0]
  }, [docAttempts, selectedAttemptId, doc])

  // 单 Attempt 轮询：queued/running 期间每 2s 拉取最新阶段执行与进度，
  // DAG 步进器与 Trace 时间轴随之实时更新；终态自动停表。
  const listAttemptId = currentAttemptFromList?.id ?? null
  const liveQuery = useGetKnowledgeBaseAttempt(kbId, listAttemptId ?? 0, {
    query: {
      enabled: open && kbId > 0 && listAttemptId != null,
      refetchInterval: (query) => {
        const status = (query.state.data?.data as Record<string, any> | undefined)?.status
        return status === 'queued' || status === 'running' ? 2000 : false
      },
    },
  })
  const liveAttempt = liveQuery.data?.data as Record<string, any> | undefined
  const currentAttempt = liveAttempt && listAttemptId != null && liveAttempt.id === listAttemptId
    ? liveAttempt
    : currentAttemptFromList

  // 轮询观察到终态：刷新一次文档/attempts 列表（单点查询的 refetchInterval 已停）
  const prevStatusRef = useRef<string | null>(null)
  const statusRef = currentAttempt?.status ?? null
  useEffect(() => {
    const prev = prevStatusRef.current
    prevStatusRef.current = statusRef
    if (prev && prev !== statusRef && statusRef != null && ATTEMPT_TERMINAL_STATUSES.includes(statusRef)) refresh()
  }, [statusRef])

  // 配置选项：config_id → 模型展示名（阶段明细用；全局缓存，仅抽屉打开时拉取）
  const optionsQuery = useListKnowledgeBaseConfigOptions({ query: { enabled: open } })
  const kbOptions = (optionsQuery.data?.data ?? {}) as {
    embedding_models?: Array<{ id: number; model_display_name: string }>
    rerank_models?: Array<{ id: number; model_display_name: string }>
    llm_models?: Array<{ id: number; model_display_name: string }>
  }
  const modelLabel = useMemo(() => {
    const names = new Map<number, string>()
    for (const row of [
      ...(kbOptions.embedding_models ?? []),
      ...(kbOptions.rerank_models ?? []),
      ...(kbOptions.llm_models ?? []),
    ]) {
      if (row?.id != null && row.model_display_name) names.set(row.id, row.model_display_name)
    }
    return (configId: number) => names.get(configId)
  }, [kbOptions])

  const stageRuns = (currentAttempt?.stage_runs ?? []) as Array<Record<string, any>>
  // 阶段是否会执行：以 Attempt 冻结快照里的富化开关为准（显式 false = 永不执行）。
  // 历史 Attempt 的关闭阶段可能滞留 queued（旧重跑路径未标 skipped），仅凭状态过滤不够，
  // 配置关闭的阶段无论状态如何都不是流水的一部分，必须一并隐藏
  const snapEnrichment = ((((currentAttempt?.effective_config_snapshot ?? {}) as Record<string, any>).enrichment ?? {}) as Record<string, boolean>)
  const stageDisabled = (stage: string): boolean => {
    if (stage === 'graph_extract' || stage === 'graph_index') {
      return !graphEnabled || snapEnrichment.graph === false
    }
    if (stage === 'summary' || stage === 'auto_tag' || stage === 'questions') {
      return snapEnrichment[stage] === false
    }
    return false
  }
  // Trace 明细只展示实际参与执行的阶段：图谱/富化开关关闭、skipped 的节点不渲染，
  // 避免把「永不执行」展示成「排队中/等待调度」
  const visibleRuns = stageRuns.filter(
    (r) => !stageDisabled(r.stage) && r.status !== 'skipped',
  )
  // DAG 富化节点可见性：富化阶段全部关闭/跳过时，该节点连同说明文案一并收敛；
  // 无富化运行数据（旧 Attempt 未细分阶段）时保持展示
  const enrichRelevantRuns = stageRuns.filter((r) => enrichMatch.includes(r.stage))
  const showEnrichStep =
    enrichRelevantRuns.length === 0 ||
    enrichRelevantRuns.some((r) => r.status !== 'skipped' && !stageDisabled(r.stage))
  const isRunning = currentAttempt?.status === 'running'
  // 运行/排队中 → 抽屉头部展示「自动刷新」活性徽章
  const livePolling = isRunning || currentAttempt?.status === 'queued'

  // Attempt 概览事实（切块参数：实际生效事实优先，冻结快照回退）
  const snap = (currentAttempt?.effective_config_snapshot ?? {}) as Record<string, any>
  const chunkParams = (snap.chunk?.chunk_params ?? {}) as Record<string, any>
  const chunkStrategy = snap.chunk?.chunk_strategy_code
  const chunkEff = (currentAttempt?.chunk_effective ?? null) as Record<string, any> | null
  const chunkEffParams = (chunkEff?.chunk_params ?? {}) as Record<string, any>
  const chunkFactSummary = chunkParamsSummary(
    (chunkEff && Object.keys(chunkEffParams).length > 0 ? chunkEffParams : chunkParams) as Record<string, any>,
  )
  const chunkFactSize = chunkEffParams.chunk_size ?? chunkParams.chunk_size
  const chunkFactOverlap = chunkEffParams.chunk_overlap ?? chunkParams.chunk_overlap
  const totalDuration =
    currentAttempt?.started_at
      ? formatDuration(
          ((currentAttempt.finished_at ? new Date(currentAttempt.finished_at).getTime() : Date.now()) -
            new Date(currentAttempt.started_at).getTime()) / 1000,
        )
      : null

  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="加工流水与 Trace"
        // 默认宽度走 sheet.tsx 全局层级契约
        className="flex flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5">
          <div
            className="flex h-8 w-8 flex-none items-center justify-center rounded-lg"
            style={{ background: 'color-mix(in oklab, var(--primary) 10%, var(--card))', color: 'var(--primary)' }}
            aria-hidden="true"
          >
            <Activity className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">加工流水与 Trace</SheetTitle>
            <SheetDescription className="muted" style={{ fontSize: 12, marginTop: 2 }}>
              {doc?.title || '—'} · v{doc?.version_no ?? 1}
            </SheetDescription>
          </div>
          <div className="ml-auto flex flex-none items-center gap-2">
            {livePolling && (
              <span className="tfd-live" role="status" title="加工进行中，每 2 秒自动刷新阶段执行与进度">
                <i aria-hidden="true" />
                自动刷新 · 2s
              </span>
            )}
            <button
              type="button"
              className="btn small ghost"
              style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, padding: '3px 8px' }}
              disabled={liveQuery.isFetching}
              onClick={refresh}
              title="立即刷新阶段执行状态"
            >
              <RefreshCw className={`ic ic-xs${liveQuery.isFetching ? ' ic-spin' : ''}`} /> 刷新
            </button>
          </div>
        </SheetHeader>

        <div className="drawer-b flex flex-1 flex-col gap-4 overflow-y-auto">
          {currentAttempt ? (
            <>
              {/* ① Attempt 概览 */}
              <section className="card pad" aria-label="Attempt 概览" style={{ padding: '14px 16px' }}>
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="num" style={{ fontSize: 15, fontWeight: 700 }}>#{currentAttempt.id}</span>
                  <AttemptStatusBadge status={currentAttempt.status} />
                  {totalDuration && (
                    <span className="badge neutral mono">耗时 {totalDuration}</span>
                  )}
                  {docAttempts.length > 1 && (
                    <div className="ml-auto flex items-center gap-2">
                      <span className="muted" style={{ fontSize: 11.5 }}>历史尝试</span>
                      <div className="seg" role="tablist" aria-label="切换历史 Attempt">
                        {docAttempts.map((a) => (
                          <button
                            key={a.id}
                            type="button"
                            className={a.id === currentAttempt.id ? 'on' : ''}
                            onClick={() => setSelectedAttemptId(a.id)}
                          >
                            #{a.id}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                {/* 失败原因（attempt 级消息；阶段级原因见下方 Trace 明细） */}
                {currentAttempt.status === 'failed' && (currentAttempt.error?.message || (currentAttempt.error as any)?.detail) ? (
                  <div
                    role="alert"
                    className="mt-2.5 rounded-md px-3 py-2 text-xs leading-relaxed"
                    style={{
                      color: 'var(--destructive)',
                      background: 'color-mix(in oklab, var(--destructive) 8%, var(--card))',
                      border: '1px solid color-mix(in oklab, var(--destructive) 25%, var(--border))',
                      overflowWrap: 'anywhere',
                    }}
                  >
                    {String(currentAttempt.error?.message ?? (currentAttempt.error as any)?.detail)}
                  </div>
                ) : null}

                {/* 时间条：排队 → 开始 → 结束 */}
                <div className="tfd-times">
                  <div>
                    <span className="k">排队</span>
                    <span className="v mono">{formatDate(currentAttempt.queued_at)}</span>
                  </div>
                  <div>
                    <span className="k">开始</span>
                    <span className="v mono">{formatDate(currentAttempt.started_at)}</span>
                  </div>
                  <div>
                    <span className="k">结束</span>
                    <span className="v mono">
                      {currentAttempt.finished_at ? formatDate(currentAttempt.finished_at) : isRunning ? '进行中…' : '—'}
                    </span>
                  </div>
                </div>

                <dl className="tfd-facts">
                  <div>
                    <dt>索引修订</dt>
                    <dd className="num">r{currentAttempt.index_revision_id ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>文档版本</dt>
                    <dd className="num">DV #{currentAttempt.document_version_id ?? doc?.current_version_id ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>切块参数（冻结快照）</dt>
                    <dd className="num" title={chunkFactSummary ?? undefined}>
                      {chunkStrategy || chunkFactSize != null
                        ? `${chunkStrategy ?? '—'} · ${chunkFactSize ?? '—'}/${chunkFactOverlap ?? 0}`
                        : '已冻结'}
                    </dd>
                  </div>
                  <div>
                    <dt>Fencing Token</dt>
                    <dd className="mono" title={currentAttempt.fencing_token ? String(currentAttempt.fencing_token) : undefined}>
                      {currentAttempt.fencing_token ? `${String(currentAttempt.fencing_token).slice(0, 12)}…` : '—'}
                    </dd>
                  </div>
                </dl>
              </section>

              {/* ② 加工流程 DAG 步进器 */}
              <section className="card" aria-label="加工流程" style={{ padding: '14px 16px 12px' }}>
                <div className="drawer-sec">
                  <FileText className="sec-ic" aria-hidden="true" />
                  加工流程 (DAG)
                </div>
                <p className="muted" style={{ fontSize: 12, margin: '2px 0 0' }}>
                  {graphEnabled
                    ? '主链完成后即可查询；摘要与图谱作为后续富化并行运行。'
                    : showEnrichStep
                      ? '主链完成后即可查询；摘要与标签作为后续富化并行运行。'
                      : '主链完成后即可查询。'}
                </p>
                <div className="tfd-flow">
                  {TRACE_FLOW_STEPS.map((step, idx) => {
                    const StepIcon = step.icon
                    const enrichStep = step.key === 'enrich'
                    // 富化阶段全部跳过（开关关闭/输入不可用）时，DAG 不展示该节点
                    if (enrichStep && !showEnrichStep) return null
                    const matches = (r: Record<string, any>) =>
                      r.stage === step.key || (enrichStep && enrichMatch.includes(r.stage))
                    const run = stageRuns.find(matches)
                    const isDone = run?.status === 'succeeded'
                    const isActive = run?.status === 'running'
                    const isErr = run?.status === 'failed'
                    const prevStep = idx > 0 ? TRACE_FLOW_STEPS[idx - 1] : null
                    const prevRun = prevStep
                      ? stageRuns.find(
                          (r) => r.stage === prevStep.key || (prevStep.key === 'enrich' && enrichMatch.includes(r.stage)),
                        )
                      : null
                    return (
                      <div
                        key={step.key}
        className={`tfd-step ${isDone ? 'done' : isActive ? 'active' : isErr ? 'err' : ''} ${idx > 0 && prevRun?.status === 'succeeded' ? 'lk-done' : ''}`}
                      >
                        <span className="tfd-dot">
                          {isDone ? (
                            <CheckCircle2 aria-hidden="true" />
                          ) : isActive ? (
                            <Loader2 className="ic-spin" aria-hidden="true" />
                          ) : isErr ? (
                            <X aria-hidden="true" />
                          ) : (
                            <StepIcon aria-hidden="true" />
                          )}
                        </span>
                        <b
                          title={isErr && run?.message ? `${step.label}失败：${run.message}` : undefined}
                        >
                          {enrichStep && !graphEnabled ? '富化' : step.label}
                        </b>
                        <small>
                          {isDone
                            ? run?.resumed
                              ? '完成 · 沿用'
                              : `完成${stageDuration(run) ? ` · ${stageDuration(run)}` : ''}`
                            : isActive
                              ? `${Math.round(Number(run?.progress ?? 0))}%`
                              : isErr
                                ? '失败'
                                : '等待'}
                        </small>
                      </div>
                    )
                  })}
                </div>
              </section>

              {/* ③ 执行 Trace 时间轴 */}
              <section className="card" aria-label="执行 Trace" style={{ padding: '14px 16px' }}>
                <div className="drawer-sec">
                  <Activity className="sec-ic" aria-hidden="true" />
                  执行 Trace 阶段明细
                  <span className="sec-cnt">{visibleRuns.length} 个阶段</span>
                </div>
                <ol className="tfd-tl">
                  {visibleRuns.map((r, i) => {
                    const duration = stageDuration(r)
                    const stageName = STAGE_LABEL_MAP[r.stage] || r.stage
                    const isDone = r.status === 'succeeded'
                    const isRunningStage = r.status === 'running'
                    const isErr = r.status === 'failed'
                    // 连线状态取过滤后列表的前一位：skipped/图谱阶段不参与流水连接
                    const prev = i > 0 ? visibleRuns[i - 1] : null
                    // 该阶段冻结快照中的规则/参数明细（分块/嵌入/向量/索引等）
                    const detailRows = stageDetailRows(r.stage, currentAttempt, modelLabel)
                    // 阶段诊断产物（trace[stage].artifacts：类型/数量/存储位置）
                    const stageArts = (r.artifacts ?? []) as Array<Record<string, any>>
                    return (
                      <li
                        key={i}
                        className={`${isDone ? 'done' : isRunningStage ? 'active' : isErr ? 'err' : ''} ${prev?.status === 'succeeded' ? 'lk-done' : ''}`}
                      >
                        <span className="tfd-tdot" aria-hidden="true">
                          {isDone ? (
                            <CheckCircle2 />
                          ) : isRunningStage ? (
                            <Loader2 className="ic-spin" />
                          ) : isErr ? (
                            <X />
                          ) : (
                            <Clock />
                          )}
                        </span>
                        <div className="tfd-trow">
                          <b>{stageName}</b>
                          <AttemptStatusBadge status={r.status} />
                          {r.resumed && (
                            <span
                              className="badge neutral"
                              title="重跑沿用上次已完成阶段的产物，未重新执行"
                            >
                              沿用
                            </span>
                          )}
                          {isRunningStage && r.note && (
                            <span
                              className="badge neutral"
                              title="服务端限流暂停中，等待窗口结束后自动继续"
                            >
                              {r.note}
                            </span>
                          )}
                          {duration && <span className="tfd-dur">{duration}</span>}
                        </div>
                        {isRunningStage && (
                          <div className="progress thin" style={{ marginTop: 7 }} aria-label="阶段进度">
                            <i style={{ width: `${Math.min(100, Math.max(2, Number(r.progress ?? 0)))}%` }} />
                          </div>
                        )}
                        <p className={`tfd-tsub ${isErr ? 'err-t' : ''}`}>
                          {isErr
                            ? stageErrorCodeLabel(r.error_code)
                            : isDone
                              ? r.resumed ? '沿用上次产物' : '阶段完成'
                              : isRunningStage
                                ? r.progress != null
                                  ? `正在执行 · ${Math.round(Number(r.progress))}%${r.note ? ' · 限流等待' : ''}`
                                  : '正在执行…'
                                : '等待调度'}
                        </p>
                        {isErr && (r.message || r.error_code) ? (
                          <div
                            role="alert"
                            className="rounded-md px-2.5 py-2 text-xs leading-relaxed"
                            style={{
                              color: 'var(--destructive)',
                              background: 'color-mix(in oklab, var(--destructive) 8%, var(--card))',
                              border: '1px solid color-mix(in oklab, var(--destructive) 25%, var(--border))',
                              overflowWrap: 'anywhere',
                            }}
                          >
                            {r.message || stageErrorCodeLabel(r.error_code)}
                          </div>
                        ) : null}
                        <div className="tfd-chips">
                          <span>{r.stage}</span>
                          {r.progress != null && r.status !== 'succeeded' && <span>{Math.round(Number(r.progress))}%</span>}
                          {Number(r.retry_count ?? 0) > 0 && <span>重试 {r.retry_count} 次</span>}
                          {r.started_at && <span>{formatRelativeTime(r.started_at)}</span>}
                        </div>
                        {detailRows.length > 0 && (
                          <div className="tfd-detail" aria-label={`${stageName}生效规则与参数`}>
                            {detailRows.map((row) => (
                              <div key={row.k}>
                                <span className="k">{row.k}</span>
                                <span className="v">{row.v}</span>
                              </div>
                            ))}
                          </div>
                        )}
                        {stageArts.length > 0 && (
                          <div className="tfd-arts" aria-label={`${stageName}阶段产物`}>
                            {stageArts.map((a, j) => {
                              const meta = (a.metadata ?? {}) as Record<string, any>
                              const count = meta.item_count ?? meta.stored_count
                              const uri = a.storage_uri || meta.file_path || ''
                              const typeLabel =
                                ARTIFACT_TYPE_LABELS[String(a.artifact_type ?? '')] ||
                                (a.artifact_type ? String(a.artifact_type) : '产物')
                              return (
                                <div key={j} className="tfd-art-row">
                                  <span className="t">{typeLabel}</span>
                                  {count != null && Number.isFinite(Number(count)) && (
                                    <span className="n num">{Number(count).toLocaleString()} 条</span>
                                  )}
                                  {meta.loader ? <span className="m">{String(meta.loader)}</span> : null}
                                  {uri ? (
                                    <span className="m" title={String(uri)}>
                                      {shortToken(uri, 36)}
                                    </span>
                                  ) : null}
                                </div>
                              )
                            })}
                          </div>
                        )}
                      </li>
                    )
                  })}

                  {visibleRuns.length === 0 && (
                    <li style={{ padding: '20px 0 4px', textAlign: 'center', color: 'var(--muted-fg)', fontSize: 13 }}>
                      暂无阶段运行记录
                    </li>
                  )}
                </ol>
              </section>
            </>
          ) : (
            <div className="empty" style={{ padding: '56px 16px' }}>
              <div className="e-ic">
                <Layers className="ic ic-lg" />
              </div>
              <div className="e-t">暂无加工尝试记录</div>
              <p>该文档尚未生成 Attempt 或处于排队等待中。</p>
            </div>
          )}
        </div>

        <div className="drawer-f">
          {isRunning && currentAttempt && (
            <button
              type="button"
              className="btn danger"
              disabled={cancel.isPending}
              onClick={() => {
                cancel.mutate({ kbId, attemptId: currentAttempt.id }, {
                  onSuccess: () => { refresh() },
                  onError: (e) => toast.error(apiErrorMessage(e)),
                })
              }}
            >
              <Square className="ic ic-sm" /> 取消加工
            </button>
          )}

          {(currentAttempt?.status === 'failed' || currentAttempt?.status === 'cancelled') && (
            <button
              type="button"
              className="btn"
              disabled={retry.isPending}
              onClick={() => {
                retry.mutate({ kbId, attemptId: currentAttempt.id, data: {} }, {
                  onSuccess: () => { refresh() },
                  onError: (e) => toast.error(apiErrorMessage(e)),
                })
              }}
            >
              <RotateCw className="ic ic-sm" /> 继续重跑（沿用已完成阶段）
            </button>
          )}

          <button type="button" className="btn primary" onClick={onClose}>
            关闭
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}

/* =========================================================================
   抽屉内视图: 文档切块浏览 (DocumentChunksBrowser)
   文档详情抽屉「加工产物 → 查看切块」入口切换进入：分页读取该文档版本
   最新 Attempt 的切块 JSONL 产物，头部展示实际生效的切块参数。
   ========================================================================= */

/** 切块条目卡：序号 + 粒度统计 + 内容预览（长文本折叠，可展开全文） */
function ChunkCard({ item }: { item: Record<string, any> }) {
  const [expanded, setExpanded] = useState(false)
  const text = String(item.content ?? '')
  const long = text.length > 180
  return (
    <div className="chunk-card">
      <div className="chunk-head">
        <span className="no num">#{item.seq}</span>
        {item.word_count != null && <span className="m">词 {item.word_count}</span>}
        {item.token_count != null && <span className="m">token {item.token_count}</span>}
        {item.parent_id ? (
          <span className="m" title={`父块 ${item.parent_id}`}>parent {shortToken(item.parent_id, 14)}</span>
        ) : null}
        {long && (
          <button type="button" className="op-link" style={{ marginLeft: 'auto', fontSize: 12 }} onClick={() => setExpanded((v) => !v)}>
            {expanded ? '收起' : '展开全文'}
          </button>
        )}
      </div>
      <p className={`chunk-text${expanded ? ' expanded' : ''}`}>
        {text || '（空内容）'}
      </p>
    </div>
  )
}

function DocumentChunksBrowser({
  kbId,
  doc,
  onBack,
}: {
  kbId: number
  doc: Record<string, any>
  onBack: () => void
}) {
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const chunksQuery = useListKnowledgeBaseDocumentChunks(
    kbId,
    Number(doc.id),
    { page, page_size: pageSize },
    { query: { enabled: kbId > 0 && doc?.id != null } },
  )
  const data = (chunksQuery.data?.data ?? {}) as Record<string, any>
  const items = (Array.isArray(data.items) ? data.items : []) as Array<Record<string, any>>
  const total = Number(data.total ?? 0)
  const chunkParams = (data.chunk_params ?? {}) as Record<string, any>

  // 切换每页条数后回到第一页，避免停在超界的页码
  useEffect(() => {
    setPage(1)
  }, [pageSize])

  return (
    <div className="drawer-b flex flex-1 flex-col gap-4 overflow-y-auto">
      {/* 面包屑返回 + 总量 */}
      <div className="flex items-center gap-2.5">
        <button
          type="button"
          className="btn small ghost"
          style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, padding: '3px 10px' }}
          onClick={onBack}
        >
          <ArrowLeft className="ic ic-xs" aria-hidden="true" /> 返回文档详情
        </button>
        <span className="muted" style={{ fontSize: 12 }}>切块内容</span>
        <span className="badge neutral num" style={{ marginLeft: 'auto' }}>{total.toLocaleString()} 块</span>
      </div>

      {/* 实际生效的切块参数（产物文件头冻结值） */}
      <section>
        <div className="drawer-sec">
          <Scissors className="sec-ic" aria-hidden="true" />
          切块参数（实际生效）
        </div>
        <dl className="tfd-facts" style={{ marginTop: 0 }}>
          <div>
            <dt>切块策略</dt>
            <dd>
              {data.chunk_code
                ? `${chunkStrategyLabel(String(data.chunk_code))}`
                : '—'}
            </dd>
          </div>
          <div>
            <dt>切块数量</dt>
            <dd className="num">{total.toLocaleString()} 条</dd>
          </div>
          {Object.entries(chunkParams).map(([k, v]) => (
            <div key={k}>
              <dt>{chunkParamLabel(k)}</dt>
              <dd className="num">{chunkParamValue(v)}</dd>
            </div>
          ))}
        </dl>
      </section>

      {/* 切块列表 */}
      <section className="flex flex-1 flex-col">
        <div className="drawer-sec">
          <Layers className="sec-ic" aria-hidden="true" />
          切块列表
          <span className="sec-cnt">第 {page} / {Math.max(1, Math.ceil(total / pageSize))} 页</span>
        </div>
        {chunksQuery.isFetching && items.length === 0 ? (
          <div className="empty" style={{ padding: '40px 16px' }}>
            <div className="e-t">加载中…</div>
          </div>
        ) : items.length === 0 ? (
          <div className="empty" style={{ padding: '40px 16px' }}>
            <div className="e-t">暂无切块内容</div>
            <p>该文档的切块产物可能已被清理，或加工尚未完成。</p>
          </div>
        ) : (
          <div className="chunk-list">
            {items.map((it) => (
              <ChunkCard key={it.seq ?? it.id} item={it} />
            ))}
          </div>
        )}
        {total > 0 && (
          <PipelinePager
            page={page}
            size={pageSize}
            total={total}
            onPage={setPage}
            onSize={setPageSize}
            info={`第 ${page} / ${Math.max(1, Math.ceil(total / pageSize))} 页 · 共 ${total.toLocaleString()} 块`}
          />
        )}
      </section>
    </div>
  )
}

/* =========================================================================
   抽屉组件: 文档详情 (DocumentDetailDrawer)
   取代已退役的 /pipeline/documents/:id 死路由——详情统一走工作台抽屉。
   ========================================================================= */

function DocumentDetailDrawer({
  open,
  onClose,
  kbId,
  doc: docSnapshot,
  onOpenTrace,
}: {
  open: boolean
  onClose: () => void
  kbId: number
  doc: Record<string, any> | null
  onOpenTrace: (d: Record<string, any>) => void
}) {
  const attemptsQuery = useListKnowledgeBaseAttempts(kbId, { query: { enabled: open && kbId > 0 } })
  const attempts = (attemptsQuery.data?.data ?? []) as Array<Record<string, any>>
  // 同 Trace 抽屉：行快照按最新文档列表派生，避免展示打开前的旧状态
  const docsQuery = useListKnowledgeBaseDocuments(kbId, { query: { enabled: open && kbId > 0 } })
  const docs = (docsQuery.data?.data ?? []) as Array<Record<string, any>>
  const doc = useMemo(
    () => (docSnapshot ? docs.find((d) => d.id === docSnapshot.id) ?? docSnapshot : docSnapshot),
    [docs, docSnapshot],
  )
  const cancel = useCancelKnowledgeBaseAttempt()
  const retry = useRetryKnowledgeBaseAttempt()
  const queryClient = useQueryClient()
  const refresh = () => refreshKb(queryClient, kbId)

  // 抽屉内双视图：false = 文档信息；true = 切块浏览（「加工产物 → 查看切块」进入）
  const [chunkView, setChunkView] = useState(false)
  // 切换文档 / 关闭抽屉时回到信息视图
  useEffect(() => {
    if (!open) setChunkView(false)
  }, [open])
  useEffect(() => {
    setChunkView(false)
  }, [doc?.id])

  const docAttempts = useMemo(() => {
    if (!doc) return []
    const matched = attempts.filter((a) => {
      if (doc.active_attempt_id && a.id === doc.active_attempt_id) return true
      if (doc.current_version_id && a.document_version_id === doc.current_version_id) return true
      return false
    })
    return matched.length > 0 ? matched : attempts
  }, [attempts, doc])

  const isBuilding = doc?.query_state === 'building' || doc?.query_state === 'pending'
  const ext = String(doc?.file_extension || '').replace('.', '').toLowerCase() || 'txt'
  const tags: string[] = Array.isArray(doc?.tags) ? doc.tags : []

  const queryStateBadge = (() => {
    switch (doc?.query_state) {
      case 'queryable':
        return <span className="badge ok"><CheckCircle2 className="ic ic-sm" />可查询</span>
      case 'building':
        return <span className="badge info"><Loader2 className="ic ic-sm ic-spin" />加工中</span>
      case 'pending':
        return <span className="badge neutral"><Clock className="ic ic-sm" />排队中</span>
      case 'failed':
        return <span className="badge err"><AlertCircle className="ic ic-sm" />加工失败</span>
      default:
        return <span className="badge neutral">{queryStateLabel(doc?.query_state)}</span>
    }
  })()

  const graphStateBadge = (() => {
    switch (doc?.graph_state) {
      case 'completed':
        return <span className="badge ok">已构建</span>
      case 'running':
        return <span className="badge info"><Loader2 className="ic ic-sm ic-spin" />抽取中</span>
      case 'failed':
        return <span className="badge err">失败</span>
      default:
        return <span className="badge neutral">未构建</span>
    }
  })()

  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="文档详情"
        // 默认宽度走 sheet.tsx 全局层级契约
        className="flex flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5">
          <div
            className="flex h-8 w-8 flex-none items-center justify-center rounded-lg"
            style={{ background: 'color-mix(in oklab, var(--primary) 10%, var(--card))', color: 'var(--primary)' }}
            aria-hidden="true"
          >
            <FileText className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">{chunkView ? '切块内容' : '文档详情'}</SheetTitle>
            <SheetDescription className="muted" style={{ fontSize: 12, marginTop: 2 }}>
              #{doc?.id} · v{doc?.version_no ?? 1}
            </SheetDescription>
          </div>
        </SheetHeader>

        {doc && chunkView ? (
          <DocumentChunksBrowser kbId={kbId} doc={doc} onBack={() => setChunkView(false)} />
        ) : doc ? (
        <>
        <div className="drawer-b flex flex-1 flex-col gap-4 overflow-y-auto">
              {/* ① 文件信息 */}
              <div className="tfd-hero card">
                <span className={`filetype ${ext}`}>{ext.toUpperCase().slice(0, 5)}</span>
                <div className="min-w-0 flex-1">
                  <b className="block truncate" title={doc.title}>{doc.title}</b>
                  <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                    {doc.folder_path || '/'} · 上传于 {formatDate(doc.created_at)}
                  </div>
                  {tags.length > 0 && (
                    <div className="flex flex-wrap gap-1.5" style={{ marginTop: 7 }}>
                      {tags.map((t) => (
                        <span key={t} className="badge neutral">{t}</span>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* ② 加工状态 */}
              <section>
                <div className="drawer-sec">
                  <Activity className="sec-ic" aria-hidden="true" />
                  加工状态
                </div>
                <div className="tfd-stats">
                  <div className="tfd-stat">
                    <div className="k">索引状态</div>
                    <div className="v">{queryStateBadge}</div>
                  </div>
                  <div className="tfd-stat">
                    <div className="k">图谱状态</div>
                    <div className="v">{graphStateBadge}</div>
                  </div>
                  <div className="tfd-stat">
                    <div className="k">分块数</div>
                    <div className="v">{doc.chunk_count ?? 0}</div>
                  </div>
                  <div className="tfd-stat">
                    <div className="k">文件大小</div>
                    <div className="v">{formatBytes(doc.bytes)}</div>
                  </div>
                </div>
              </section>

              {/* ③ 加工产物（切块等中间产物查看入口，分页浏览） */}
              <section>
                <div className="drawer-sec">
                  <Scissors className="sec-ic" aria-hidden="true" />
                  加工产物
                </div>
                <div className="tfd-hist">
                  <div className="tfd-hist-row">
                    <span className="no"><Scissors className="ic ic-xs" aria-hidden="true" /></span>
                    <span className="t truncate">
                      切块产物
                      {(doc.chunk_count ?? 0) > 0 && (
                        <span className="num" style={{ color: 'var(--foreground)' }}>
                          {' '}· {(Number(doc.chunk_count) || 0).toLocaleString()} 条
                        </span>
                      )}
                    </span>
                    {(doc.chunk_count ?? 0) > 0 ? (
                      <button
                        type="button"
                        className="op-link"
                        onClick={() => setChunkView(true)}
                        title="分页查看切块内容与实际生效的切块参数"
                      >
                        查看切块
                      </button>
                    ) : (
                      <span className="muted" style={{ fontSize: 12 }}>加工完成后可查看</span>
                    )}
                  </div>
                </div>
              </section>

              {/* ④ 版本与来源 */}
              <section>
                <div className="drawer-sec">
                  <Layers className="sec-ic" aria-hidden="true" />
                  版本与来源
                </div>
                <dl className="tfd-facts" style={{ marginTop: 0 }}>
                  <div>
                    <dt>当前版本</dt>
                    <dd className="num">v{doc.version_no ?? 1} · DV #{doc.current_version_id ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>来源</dt>
                    <dd>{doc.source_type === 'upload' ? '本地上传' : doc.source_type || '—'}</dd>
                  </div>
                  <div>
                    <dt>更新时间</dt>
                    <dd className="num">{formatDate(doc.updated_at)}</dd>
                  </div>
                  <div>
                    <dt>内容哈希</dt>
                    <dd className="mono" title={doc.content_hash ? String(doc.content_hash) : undefined}>
                      {doc.content_hash ? `${String(doc.content_hash).slice(0, 16)}…` : '—'}
                    </dd>
                  </div>
                </dl>
              </section>

              {/* ⑤ 加工历史 */}
              <section>
                <div className="drawer-sec">
                  <Activity className="sec-ic" aria-hidden="true" />
                  加工历史
                  <span className="sec-cnt">{docAttempts.length} 次</span>
                </div>
                <div className="tfd-hist">
                  {docAttempts.slice(0, 5).map((a) => {
                    const dur =
                      a.started_at && a.finished_at
                        ? formatDuration((new Date(a.finished_at).getTime() - new Date(a.started_at).getTime()) / 1000)
                        : null
                    return (
                      <div key={a.id} className="tfd-hist-row">
                        <span className="no">#{a.id}</span>
                        <AttemptStatusBadge status={a.status} />
                        <span className="t truncate">
                          {formatRelativeTime(a.started_at || a.queued_at)}
                          {dur ? ` · 耗时 ${dur}` : ''}
                        </span>
                        <button
                          type="button"
                          className="op-link"
                          onClick={() => onOpenTrace(doc)}
                        >
                          Trace
                        </button>
                      </div>
                    )
                  })}
                  {docAttempts.length === 0 && (
                    <p className="muted" style={{ fontSize: 12.5, margin: 0 }}>
                      尚无加工尝试；上传入库后将自动创建首次 Attempt。
                    </p>
                  )}
                </div>
              </section>
            </div>

            <div className="drawer-f">
              {!chunkView && doc.query_state === 'building' && doc.active_attempt_id && (
                <button
                  type="button"
                  className="btn danger"
                  disabled={cancel.isPending}
                  onClick={() => {
                    cancel.mutate({ kbId, attemptId: doc.active_attempt_id }, {
                      onSuccess: () => { refresh() },
                      onError: (e) => toast.error(apiErrorMessage(e)),
                    })
                  }}
                >
                  <Square className="ic ic-sm" /> 取消加工
                </button>
              )}
              {!chunkView && (doc.query_state === 'failed' || doc.active_attempt_status === 'cancelled') && doc.active_attempt_id && (
                <button
                  type="button"
                  className="btn"
                  disabled={retry.isPending}
                  onClick={() => {
                    retry.mutate({ kbId, attemptId: doc.active_attempt_id, data: {} }, {
                      onSuccess: () => { refresh() },
                      onError: (e) => toast.error(apiErrorMessage(e)),
                    })
                  }}
                >
                  <RotateCw className="ic ic-sm" /> 继续重跑
                </button>
              )}
              {!chunkView && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => onOpenTrace(doc)}
                >
                  <Activity className="ic ic-sm" /> 查看 Trace
                </button>
              )}
              <button type="button" className="btn primary" onClick={onClose}>
                关闭
              </button>
            </div>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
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
  const refresh = () => refreshKb(queryClient, kbId)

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
        refresh()
      },
      onError: (e) => toast.error(apiErrorMessage(e)),
    })
  }

  return (
    <div className="overview">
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

      {/* 主体区域: 始终渲染文档图谱列表与分页（布局对齐文档 Tab：筛选行 → 卡片 → 分页） */}
      <div
        className="filterbar"
        style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}
      >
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
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 10, flexShrink: 0, alignItems: 'center' }}>
          <button type="button" className="btn" disabled={docsQuery.isFetching || buildsQuery.isFetching} onClick={refresh}>
            <RefreshCw className={`ic ic-sm${docsQuery.isFetching || buildsQuery.isFetching ? ' ic-spin' : ''}`} /> 刷新
          </button>
          {isGraphEnabled ? (
            <>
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

          <div className="card table-wrap">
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
                          <span className="status" style={{ fontSize: 11.5, padding: '2px 7px' }}>{queryStateLabel(d.query_state)}</span>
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
                          onSuccess: () => { refresh() },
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
                          onSuccess: () => { refresh() },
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
                          {graphBuildStatusLabel(b.status)}
                        </span>
                      </td>
                      <td>{graphScopeLabel(b.scope)}</td>
                      <td>{graphWriteModeLabel(b.write_mode)}</td>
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
  )
}

/* =========================================================================
   Tab 5: 索引修订 (Indexes) - 真实 Revision 数据驱动（合同冻结不可变）
   ========================================================================= */

function IndexesTab({
  kbId,
  kbData,
}: {
  kbId: number
  kbData: Record<string, any> | undefined
}) {
  const revisionsQuery = useListKnowledgeBaseIndexRevisions(kbId)
  const queryClient = useQueryClient()
  const refresh = () => refreshKb(queryClient, kbId)
  const allRevisions = useMemo(
    () => (revisionsQuery.data?.data ?? []) as Array<Record<string, any>>,
    [revisionsQuery.data],
  )

  // 检索筛选：关键字匹配修订号/指纹，状态下拉匹配修订状态
  const [keyword, setKeyword] = useState('')
  const [stateFilter, setStateFilter] = useState('all')

  const stateCounts = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const r of allRevisions) counts[r.state] = (counts[r.state] ?? 0) + 1
    return counts
  }, [allRevisions])

  const filteredRevisions = useMemo(
    () =>
      allRevisions.filter((r) => {
        if (stateFilter !== 'all' && r.state !== stateFilter) return false
        const kw = keyword.trim().toLowerCase()
        if (kw) {
          const haystack = `r${r.revision} ${String(r.compatibility_fingerprint || '')} v${r.config_revision ?? ''}`.toLowerCase()
          if (!haystack.includes(kw)) return false
        }
        return true
      }),
    [allRevisions, stateFilter, keyword],
  )

  return (
    <section>
      <div className="filterbar" style={{ display: 'flex', gap: 10, marginBottom: 14, flexWrap: 'wrap', alignItems: 'center' }}>
        <ToolbarSearch
          value={keyword}
          onChange={setKeyword}
          placeholder="按修订号、指纹搜索"
          width={260}
        />
        <select
          className="select"
          style={{ width: 170 }}
          value={stateFilter}
          onChange={(e) => setStateFilter(e.target.value)}
        >
          <option value="all">全部状态 ({allRevisions.length})</option>
          {['active', 'provisioning', 'building', 'retiring', 'retired'].map((s) => (
            <option key={s} value={s}>{revisionStateMeta(s).label} ({stateCounts[s] ?? 0})</option>
          ))}
        </select>
        <div style={{ marginLeft: 'auto', flexShrink: 0, display: 'flex', gap: 10 }}>
          <button type="button" className="btn" disabled={revisionsQuery.isFetching} onClick={refresh}>
            <RefreshCw className={`ic ic-sm${revisionsQuery.isFetching ? ' ic-spin' : ''}`} /> 刷新
          </button>
        </div>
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
            {filteredRevisions.map((r) => {
              const isActive = r.state === 'active'
              const stateMeta = revisionStateMeta(r.state)

              return (
                <tr key={r.id}>
                  <td>
                    <b>r{r.revision}</b>
                    <div className="sub" style={{ fontSize: 11.5 }}>
                      {isActive ? '当前生效版本' : r.state === 'retiring' ? '旧索引（待下线）' : '历史修订'}
                    </div>
                  </td>
                  <td>
                    <span className={`status ${stateMeta.tone}`}>
                      {stateMeta.label}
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

        {filteredRevisions.length === 0 && (
          <div style={{ padding: '40px 16px', textAlign: 'center' }}>
            <div style={{ fontSize: 15, fontWeight: 600 }}>
              {allRevisions.length === 0 ? '暂无索引修订记录' : '未找到符合筛选条件的修订'}
            </div>
            <p className="sub" style={{ marginTop: 6, fontSize: 13 }}>
              {allRevisions.length === 0
                ? '保存知识库配置或首个文档入库后，系统将自动创建初始 Index Revision。'
                : '请清除或调整搜索关键字与状态下拉选项。'}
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
  cfg,
}: {
  open: boolean
  onClose: () => void
  kbId: number
  cfg: Record<string, any> | undefined
}) {
  const [file, setFile] = useState<File | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const [chunkOpen, setChunkOpen] = useState(false)
  const [chunkSize, setChunkSize] = useState('')
  const [overlap, setOverlap] = useState('')
  const [summary, setSummary] = useState(true)
  const [tagging, setTagging] = useState(true)
  const [graphExtract, setGraphExtract] = useState(true)

  const upload = useUploadKnowledgeBaseDocument()
  const queryClient = useQueryClient()

  // 继承配置展示（只读）：解析路由取 PDF 格式组绑定，切块取知识库默认
  const pdfEngineId = (cfg?.parser_bindings ?? []).find((b: any) => b?.format_group === 'pdf')?.parsing_engine_id
  const chunkStrategy = cfg?.processing?.chunk_strategy_code || 'simple'

  // 切块覆写校验：就近提示（正整数；overlap < size）
  const sizeNum = Number(chunkSize)
  const overlapNum = Number(overlap)
  const chunkErrors: string[] = []
  if (chunkOpen && chunkSize !== '' && (!Number.isFinite(sizeNum) || sizeNum <= 0)) chunkErrors.push('块大小须为正整数')
  if (chunkOpen && overlap !== '' && (!Number.isFinite(overlapNum) || overlapNum < 0)) chunkErrors.push('块重叠须为不小于 0 的整数')
  if (chunkOpen && chunkErrors.length === 0 && chunkSize !== '' && overlap !== '' && overlapNum >= sizeNum) {
    chunkErrors.push('块重叠须小于块大小')
  }

  if (!open) return null

  const handlePickFile = () => document.getElementById('kb-file-input')?.click()

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    const dropped = e.dataTransfer.files?.[0]
    if (dropped) setFile(dropped)
  }

  const handleUpload = async () => {
    if (!file) {
      toast.error('请选择文件')
      return
    }
    if (chunkErrors.length > 0) {
      toast.error(chunkErrors[0])
      return
    }
    try {
      const overrides: Record<string, any> = {}
      // 切块覆写：仅在展开并填写时提交（未填写的键沿用知识库默认）
      if (chunkOpen && chunkSize !== '') {
        overrides.chunk = { chunk_size: Math.trunc(sizeNum), ...(overlap !== '' ? { chunk_overlap: Math.trunc(overlapNum) } : {}) }
      }
      // 富化开关：与知识库默认的差量按 disable_* 提交
      if (!summary) overrides.disable_summary = true
      if (!tagging) overrides.disable_auto_tag = true
      if (!graphExtract) overrides.disable_graph = true
      await upload.mutateAsync({
        kbId,
        data: {
          file,
          ...(Object.keys(overrides).length > 0 ? { overrides_json: JSON.stringify(overrides) } : {}),
        },
      })
      refreshKb(queryClient, kbId)
      onClose()
    } catch (err) {
      toast.error(apiErrorMessage(err) || '上传失败')
    }
  }

  const fileExt = file ? String(file.name.split('.').pop() || '').toUpperCase().slice(0, 5) : ''

  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="上传文档"
        // 默认宽度走 sheet.tsx 全局层级契约
        className="flex flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5">
          <div
            className="flex h-8 w-8 flex-none items-center justify-center rounded-lg"
            style={{ background: 'color-mix(in oklab, var(--primary) 10%, var(--card))', color: 'var(--primary)' }}
            aria-hidden="true"
          >
            <Upload className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">上传文档</SheetTitle>
            <p className="muted" style={{ fontSize: 12, marginTop: 2 }}>
              解析与加工默认继承知识库配置，可按本文件覆写切块与富化。
            </p>
          </div>
        </SheetHeader>

        <div className="drawer-b flex flex-col gap-4 overflow-y-auto">
          {/* ① 选择文件：拖放 / 点击均可，键盘经隐藏 input 可达 */}
          <div
            role="button"
            tabIndex={0}
            aria-label={file ? `已选择文件 ${file.name}，点击更换` : '点击选择文件或拖入文件'}
            onClick={handlePickFile}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                handlePickFile()
              }
            }}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-6 py-8 text-center transition-colors"
            style={{
              borderColor: dragOver ? 'var(--primary)' : 'var(--border)',
              background: dragOver
                ? 'color-mix(in oklab, var(--primary) 8%, var(--card))'
                : 'color-mix(in oklab, var(--muted) 30%, var(--card))',
            }}
          >
            <input
              id="kb-file-input"
              type="file"
              className="sr-only"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            {file ? (
              <div className="flex w-full items-center gap-3" onClick={(e) => e.stopPropagation()}>
                <span
                  className="flex h-9 w-11 flex-none items-center justify-center rounded-md text-[11px] font-bold"
                  style={{ background: 'color-mix(in oklab, var(--primary) 12%, var(--card))', color: 'var(--primary)' }}
                  aria-hidden="true"
                >
                  {fileExt || 'FILE'}
                </span>
                <div className="min-w-0 flex-1 text-left">
                  <div className="truncate text-[13px] font-semibold" title={file.name}>{file.name}</div>
                  <div className="text-xs" style={{ color: 'var(--muted-fg)' }}>
                    {file.size > 1024 * 1024 ? `${(file.size / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(file.size / 1024))} KB`}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn sm"
                  onClick={(e) => { e.stopPropagation(); setFile(null) }}
                >
                  移除
                </button>
              </div>
            ) : (
              <>
                <Upload className="h-5 w-5" style={{ color: 'var(--primary)' }} aria-hidden="true" />
                <div className="text-[13px] font-semibold">点击选择文件，或拖入文件</div>
                <div className="text-xs" style={{ color: 'var(--muted-fg)' }}>
                  支持 PDF、Office、Markdown、文本、CSV、JSON/JSONL · 单文件最大 100 MB
                </div>
              </>
            )}
          </div>

          {/* ② 继承配置（只读）：修改入口在「知识库配置」 */}
          <div className="rounded-xl border border-border px-4 py-2" style={{ background: 'color-mix(in oklab, var(--muted) 22%, var(--card))' }}>
            <div className="kb-setting-row" style={{ borderBottom: 'none', padding: '9px 0' }}>
              <div className="kb-setting-info">
                <b style={{ fontSize: 12.5 }}>解析路由 · PDF</b>
                <p>继承自知识库配置</p>
              </div>
              <div className="kb-setting-control">
                <code style={{ fontSize: 12 }}>{pdfEngineId ? `解析引擎 #${pdfEngineId}` : '内置默认解析器'}</code>
              </div>
            </div>
            <div className="kb-setting-row" style={{ borderBottom: 'none', padding: '9px 0' }}>
              <div className="kb-setting-info">
                <b style={{ fontSize: 12.5 }}>切块策略</b>
                <p>可在下方按本文件覆写参数</p>
              </div>
              <div className="kb-setting-control">
                <code style={{ fontSize: 12 }}>{chunkStrategyLabel(chunkStrategy)}</code>
              </div>
            </div>
          </div>

          {/* ③ 切块覆写（渐进披露：默认收起） */}
          <div className="rounded-xl border border-border">
            <button
              type="button"
              className="flex w-full items-center gap-2 px-4 py-3 text-left"
              aria-expanded={chunkOpen}
              onClick={() => setChunkOpen((v) => !v)}
            >
              <Scissors className="ic ic-sm" style={{ color: 'var(--primary)' }} aria-hidden="true" />
              <span className="flex-1 text-[13px] font-semibold">切块覆写</span>
              <span className="text-xs" style={{ color: 'var(--muted-fg)' }}>
                {chunkOpen ? '收起' : '可选 · 覆写块大小与重叠'}
              </span>
            </button>
            {chunkOpen ? (
              <div className="border-t border-border px-4 py-3">
                <div className="form-grid" style={{ gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  <div className="field">
                    <label className="label" htmlFor="kb-chunk-size">块大小（字符）</label>
                    <input
                      id="kb-chunk-size"
                      className="input"
                      type="number"
                      min={1}
                      placeholder={`${cfg?.processing?.chunk_params?.chunk_size ?? 800}`}
                      value={chunkSize}
                      onChange={(e) => setChunkSize(e.target.value)}
                    />
                  </div>
                  <div className="field">
                    <label className="label" htmlFor="kb-chunk-overlap">块重叠（字符）</label>
                    <input
                      id="kb-chunk-overlap"
                      className="input"
                      type="number"
                      min={0}
                      placeholder={`${cfg?.processing?.chunk_params?.chunk_overlap ?? 80}`}
                      value={overlap}
                      onChange={(e) => setOverlap(e.target.value)}
                    />
                  </div>
                </div>
                {chunkErrors.length > 0 ? (
                  <div className="mt-2 text-xs" style={{ color: 'var(--destructive)' }} role="alert">
                    {chunkErrors[0]}
                  </div>
                ) : (
                  <p className="mt-2 text-xs" style={{ color: 'var(--muted-fg)' }}>
                    留空则沿用知识库默认（{cfg?.processing?.chunk_params?.chunk_size ?? 800} / {cfg?.processing?.chunk_params?.chunk_overlap ?? 80}）。
                  </p>
                )}
              </div>
            ) : null}
          </div>

          {/* ④ 富化覆写：异步执行，不阻塞可查询 */}
          <div className="rounded-xl border border-border px-4 py-3">
            <div className="mb-2 flex items-center gap-2">
              <Sparkles className="ic ic-sm" style={{ color: 'var(--primary)' }} aria-hidden="true" />
              <span className="text-[13px] font-semibold">富化覆写</span>
              <span className="text-xs" style={{ color: 'var(--muted-fg)' }}>异步 · 不阻塞可查询</span>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="flex cursor-pointer items-center gap-2.5 text-[13px]">
                <input type="checkbox" checked={summary} onChange={(e) => setSummary(e.target.checked)} />
                生成本文档摘要
              </label>
              <label className="flex cursor-pointer items-center gap-2.5 text-[13px]">
                <input type="checkbox" checked={tagging} onChange={(e) => setTagging(e.target.checked)} />
                生成本文档自动标签
              </label>
              <label className="flex cursor-pointer items-center gap-2.5 text-[13px]">
                <input
                  type="checkbox"
                  checked={graphExtract && !!cfg?.graph?.enabled}
                  disabled={!cfg?.graph?.enabled}
                  onChange={(e) => setGraphExtract(e.target.checked)}
                />
                进行图谱抽取
                {!cfg?.graph?.enabled ? (
                  <span className="text-xs" style={{ color: 'var(--muted-fg)' }}>（知识库未开启图谱）</span>
                ) : null}
              </label>
            </div>
          </div>
        </div>

        <div className="drawer-f mt-auto split">
          <span className="text-xs" style={{ color: 'var(--muted-fg)' }}>
            {file ? `已选择 1 个文件` : '尚未选择文件'}
          </span>
          <div className="flex gap-2">
            <button type="button" className="btn" onClick={onClose}>
              取消
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={!file || upload.isPending}
              onClick={() => void handleUpload()}
            >
              {upload.isPending ? '上传中…' : '开始上传与加工'}
            </button>
          </div>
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
  const [scope, setScope] = useState<'all_queryable' | 'changed_since_last' | 'failed_only'>('all_queryable')
  const [writeMode, setWriteMode] = useState<'merge' | 'rebuild_namespace'>('merge')

  if (!open) return null

  const handleStart = () => {
    start.mutate({ kbId, data: { scope, write_mode: writeMode } }, {
      onSuccess: () => {
        refreshKb(queryClient, kbId)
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
        // 默认宽度走 sheet.tsx 全局层级契约
        className="flex flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5">
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">构建知识图谱</SheetTitle>
            <p className="muted" style={{ fontSize: 12, marginTop: 2 }}>
              图谱构建只读取当前知识库已可查询的文档版本，并写入绑定的图数据库。
            </p>
          </div>
        </SheetHeader>

        <div className="drawer-b f-cards">
          <FormCard icon={Network} title="构建范围" collapsible={false}>
            <div className="field">
              <label className="label">构建范围</label>
              <select className="select" value={scope} onChange={(e) => setScope(e.target.value as typeof scope)}>
                <option value="all_queryable">全部可查询文档</option>
                <option value="changed_since_last">仅自上次构建后变更的文档</option>
                <option value="failed_only">仅重跑失败文档</option>
              </select>
            </div>
            <div className="field">
              <label className="label">写入方式</label>
              <select className="select" value={writeMode} onChange={(e) => setWriteMode(e.target.value as typeof writeMode)}>
                <option value="merge">合并节点与关系（推荐）</option>
                <option value="rebuild_namespace">清空当前知识库命名空间后重建</option>
              </select>
            </div>
            <div className="note tip">
              <Info aria-hidden />
              本操作独立异步执行，不会阻塞或影响向量 RAG 检索问答。
            </div>
          </FormCard>
        </div>

        <div className="drawer-f mt-auto">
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
