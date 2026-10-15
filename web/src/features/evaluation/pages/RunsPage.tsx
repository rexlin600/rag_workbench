// R2-D: 已迁移 shadcn 标准件（局部 overlay 锁滚动改由 Radix Dialog 接管）
/** RunsPage — /eval/runs 评测任务。
 *  原型 eval-runs.html：13 列大表 + 模式 Tab + 三过滤器 + 终止/删除/重试
 *  + 新建评测任务分节抽屉（数据集 / 检索模式胶囊 / judge 模型 / 题集抽样 / 运行环境 / 高级检索参数）
 *  + 详情抽屉（judge_model / 快照 / 逐题结果分页）；运行中行 1s→10s 退避轮询。 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  CircleAlert,
  Cpu,
  Database,
  Eye,
  Filter,
  Info,
  Layers,
  LoaderCircle,
  List,
  Play,
  Plus,
  Quote,
  RefreshCw,
  RotateCw,
  Search,
  Sigma,
  SlidersHorizontal,
  StopCircle,
  Target,
  Trash2,
} from 'lucide-react'
import {
  useCancelEvalRun,
  useCreateEvalRun,
  useDeleteEvalRun,
  useGetEvalRun,
  useListEvalRunItems,
  useListEvalRuns,
  useListEvalSets,
  useRetryEvalRun,
} from '@/api/generated/eval/eval'
import { useListLlmConfigs } from '@/api/generated/model-management/model-management'
import { useListVectorCollections } from '@/api/generated/pipeline/pipeline'
import { useGetQaConfig, useListQaRetrievalModes } from '@/api/generated/qa/qa'
import type { AxiosResponse } from 'axios'
import type {
  EvalRunItemResp,
  EvalRunPage,
  EvalRunResp,
  LLMConfigView,
  VectorCollectionView,
} from '@/api/generated/model'
import { formatRelativeTime, formatScore } from '@/lib/format'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { cn } from '@/lib/utils'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import {
  EVAL_MODES,
  EVAL_MODE_TABS,
  formatErrorRate,
  formatTokens,
  modeLabel,
  runsParams,
  statusMeta,
  unwrap,
  type EvalMode,
} from '../lib'
import {
  EvalConfirmDialog,
  EvalDrawer,
  EvalEmpty,
  EvalModePill,
  EvalPager,
  EvalStatusBadge,
} from '../components/EvalBits'
import { CaseDetailDialog } from '../components/CaseDetailDialog'
import { useBackoffPolling } from '../hooks/useBackoffPolling'
import { useEvalModeCounts } from '../hooks/useEvalModeCounts'

const RUNS_KEY = ['/api/v1/eval/runs']
/** 逐题结果分页默认 10 条（每页可选 10/20/50/100/200）。 */
const ITEM_PAGE_SIZE = 10

/* ================= 通用小件 ================= */

/** 折叠分节（新建抽屉 ① ② ③ / 详情抽屉快照区共用；no/icon 可选）。 */
function FormSection({
  no,
  icon,
  title,
  cnt,
  open,
  onOpen,
  right,
  children,
}: {
  no?: string
  icon?: React.ReactNode
  title: string
  cnt?: string
  open: boolean
  onOpen: (v: boolean) => void
  right?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div style={{ borderTop: '1px solid var(--border)' }}>
      <details open={open} onToggle={(e) => onOpen(e.currentTarget.open)} style={{ borderBottom: '1px solid var(--border)' }}>
        <summary style={{ listStyle: 'none', cursor: 'pointer', userSelect: 'none', display: 'flex', alignItems: 'center', gap: 8, padding: '13px 2px', fontSize: 14.5, fontWeight: 600 }}>
          {no ? <span style={{ width: 20, height: 20, borderRadius: 5, flex: 'none', background: 'var(--primary)', color: 'var(--primary-fg)', fontFamily: 'var(--font-mono)', fontSize: 11, fontWeight: 600, display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>{no}</span> : null}
          {icon}
          {title}
          {cnt ? <span style={{ fontSize: 11.5, fontWeight: 400, color: 'var(--muted-fg)', marginLeft: 2 }}>{cnt}</span> : null}
          <span style={{ marginLeft: 'auto' }}>{right}</span>
          <svg className="ic ic-sm" style={{ color: 'var(--muted-fg)', transform: open ? 'rotate(90deg)' : 'none', transition: 'transform .12s', flex: 'none' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round"><path d="m9 18 6-6-6-6" /></svg>
        </summary>
        <div style={{ padding: '2px 2px 10px' }}>{children}</div>
      </details>
    </div>
  )
}

const grid2: React.CSSProperties = { display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '8px 16px' }

/* ================= 检索参数（高级）12 字段口径 ================= */
interface AdvField {
  key: string
  label: string
  aliases: string[]
  def: number | boolean
  kind: 'number' | 'switch'
  min?: number
  max?: number
  step?: number
}
const ADV_FIELDS: AdvField[] = [
  { key: 'top_n', label: '召回窗口 N', aliases: ['top_n', 'recall_top_n', 'n', 'topN'], def: 12, kind: 'number', min: 1, max: 50 },
  { key: 'top_k', label: '进模型条数 K', aliases: ['top_k', 'k', 'llm_top_k', 'context_top_k'], def: 8, kind: 'number', min: 1, max: 50 },
  { key: 'similarity_threshold', label: '相似度阈值', aliases: ['similarity_threshold', 'score_threshold', 'threshold', 'min_score'], def: 0.35, kind: 'number', min: 0, max: 1, step: 0.05 },
  { key: 'rerank_enabled', label: '精排 Rerank', aliases: ['rerank_enabled', 'enable_rerank', 'rerank'], def: true, kind: 'switch' },
  { key: 'rerank_top_k', label: '精排保留数', aliases: ['rerank_top_k', 'rerank_keep', 'rerank_n'], def: 6, kind: 'number', min: 1, max: 50 },
  { key: 'rerank_threshold', label: '精排阈值', aliases: ['rerank_threshold', 'rerank_score_threshold'], def: 0.5, kind: 'number', min: 0, step: 0.05 },
  { key: 'sparse_anchor_count', label: '稀疏锚点数（0=关闭）', aliases: ['sparse_anchor_count', 'anchor_count', 'sparse_anchors'], def: 3, kind: 'number', min: 0, max: 10 },
  { key: 'anchor_min_count', label: '锚点保底条数', aliases: ['anchor_min_count', 'anchor_fallback', 'anchor_min'], def: 2, kind: 'number', min: 1, max: 20 },
  { key: 'parent_child_enabled', label: '父子块注入', aliases: ['parent_child_enabled', 'enable_parent_child', 'parent_child'], def: false, kind: 'switch' },
  { key: 'parent_window_tokens', label: '父块窗口 tokens', aliases: ['parent_window_tokens', 'parent_block_window', 'parent_window'], def: 800, kind: 'number', min: 100, max: 4000, step: 100 },
  { key: 'graph_hops', label: '图展开跳数', aliases: ['graph_hops', 'hops', 'graph_expand_hops'], def: 1, kind: 'number', min: 1, max: 2 },
  { key: 'graph_evidence_limit', label: '图证据块上限', aliases: ['graph_evidence_limit', 'graph_limit', 'evidence_limit'], def: 24, kind: 'number', min: 1, max: 100 },
]

function readBaseline(rc: Record<string, unknown> | null | undefined): Record<string, number | boolean> {
  const out: Record<string, number | boolean> = {}
  for (const f of ADV_FIELDS) {
    for (const alias of f.aliases) {
      const v = rc?.[alias]
      if (typeof v === 'number' || typeof v === 'boolean') {
        out[f.key] = v
        break
      }
    }
    if (out[f.key] === undefined) out[f.key] = f.def
  }
  return out
}

/* ================= 新建评测任务抽屉 ================= */
function CreateRunDrawer({
  open,
  onClose,
  sets,
  llms,
  collections,
  qaConfig,
  provider,
  db,
  onProvider,
  onDb,
  onSubmit,
  busy,
}: {
  open: boolean
  onClose: () => void
  sets: { id: number; name: string; item_count: number }[]
  llms: LLMConfigView[]
  collections: VectorCollectionView[]
  qaConfig: Record<string, unknown> | null
  provider: string
  db: string
  onProvider: (v: string) => void
  onDb: (v: string) => void
  onSubmit: (payload: Record<string, unknown>) => void
  busy?: boolean
}) {
  const [name, setName] = useState('')
  const [setId, setSetId] = useState<number | null>(null)
  const [mode, setMode] = useState<EvalMode>('hybrid')
  const [sampleSize, setSampleSize] = useState('50')
  const [judgeId, setJudgeId] = useState<number | null>(null)
  const [colId, setColId] = useState<string | null>(null)
  const [sec1, setSec1] = useState(true)
  const [sec2, setSec2] = useState(false)
  const [sec3, setSec3] = useState(false)
  const [adv, setAdv] = useState<Record<string, number | boolean> | null>(null)

  const baseline = useMemo(() => readBaseline(qaConfig as Record<string, unknown> | null), [qaConfig])
  const advValues = adv ?? baseline

  const curSet = sets.find((s) => s.id === setId) ?? null
  const kbCollection = (() => {
    const kb = (qaConfig as { knowledge_base?: Record<string, unknown> } | null)?.knowledge_base
    for (const k of ['collection_name', 'collection']) {
      const v = kb?.[k]
      if (typeof v === 'string' && v) return v
    }
    return ''
  })()
  const collection =
    collections.find((c) => `${c.provider}/${c.db}/${c.name}` === colId) ??
    (kbCollection ? collections.find((c) => c.name === kbCollection) : undefined) ??
    collections[0] ??
    null

  const deviates = ADV_FIELDS.filter((f) => String(advValues[f.key]) !== String(baseline[f.key]))

  const submit = () => {
    if (!curSet) {
      toast.error('请选择评测数据集')
      return
    }
    if (!collection) {
      toast.error('运行环境缺少可用知识库集合（向量库集合列表为空）')
      return
    }
    const payload: Record<string, unknown> = {
      eval_set_id: curSet.id,
      name: name.trim() || `评测-${modeLabel(mode)}-${advValues.similarity_threshold}阈值`,
      sample_method: 'random',
      retrieval_mode: mode,
      collection_config: {
        provider: collection.provider ?? '',
        vector_db_name: collection.db ?? '',
        collection_name: collection.name,
        embedding_provider: collection.embedding_provider ?? '',
        embedding_model: collection.embedding_model ?? '',
        dimension: collection.dimension,
      },
      retrieval_snapshot: advValues,
    }
    const n = Number(sampleSize)
    if (sampleSize.trim() && Number.isFinite(n) && n >= 1) payload.sample_size = Math.min(Math.trunc(n), 10000)
    if (judgeId != null) payload.llm_config_id = judgeId
    onSubmit(payload)
  }

  const label = (c: VectorCollectionView) => `${c.provider ?? '—'} / ${c.db ?? '—'} · ${c.name}`

  return (
    <EvalDrawer
      open={open}
      onClose={onClose}
      wide
      title="新建评测任务"
      sub="检索参数在提交时快照归档，运行期间修改默认问答配置不影响本次评测"
      icon={<Play className="ic-lg" style={{ color: 'var(--primary)' }} />}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button type="button" className="btn primary" disabled={busy} onClick={submit}>
            {busy ? <LoaderCircle className="ic ic-sm ic-spin" /> : <Play className="ic ic-sm" />}
            提交评测任务
          </button>
        </>
      }
    >
      <FormSection no="1" title="基本信息" cnt="运行名称 / 数据集 / 模式 / 抽样" open={sec1} onOpen={setSec1}>
        <div style={grid2}>
          <div className="field">
            <label className="label" htmlFor="ev-name">运行名称</label>
            <input className="input" id="ev-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="如：基线对比-混合-0.35阈值（留空自动生成）" />
            <div className="help">展示在任务列表，便于后续对比检索</div>
          </div>
          <div className="field">
            <label className="label" htmlFor="ev-ds">评测数据集<span className="req">*</span></label>
            <select
              className="select"
              id="ev-ds"
              value={setId ?? ''}
              onChange={(e) => setSetId(Number(e.target.value) || null)}
            >
              <option value="" disabled>请选择数据集…</option>
              {sets.map((s) => (
                <option key={s.id} value={s.id}>{s.name} · {s.item_count} 条</option>
              ))}
            </select>
            <div className="help">
              每条 = 问题 + 期望答案 + 参考分块；数据集在 <Link to="/eval/datasets">数据集管理</Link>维护
            </div>
          </div>
        </div>
        <div className="field">
          <span className="label">检索模式<span className="req">*</span></span>
          <div className="seg" role="radiogroup" aria-label="检索模式">
            {EVAL_MODES.map((m) => (
              <button key={m.value} type="button" className={cn(mode === m.value && 'on')} onClick={() => setMode(m.value)}>
                {m.label}
              </button>
            ))}
          </div>
          <div className="help">按次覆盖默认检索模式，并归档进本次运行档案（跨模式指标不可直接对比）</div>
        </div>
        <div style={grid2}>
          <div className="field">
            <span className="label">抽样方式</span>
            <label className="row" style={{ gap: 8, fontSize: 13 }}>
              <input type="radio" className="radio" checked readOnly aria-label="随机抽样（后端唯一支持的抽样方式）" />
              随机抽样
            </label>
            <div className="help">后端 validator 仅支持随机抽样（sample_method=random）：按题序哈希打散后抽取，可复现</div>
          </div>
          <div className="field">
            <label className="label" htmlFor="ev-sample">抽样条数</label>
            <input
              className="input num"
              id="ev-sample"
              type="number"
              min={1}
              max={curSet?.item_count ?? undefined}
              value={sampleSize}
              onChange={(e) => setSampleSize(e.target.value)}
              placeholder="留空则全量"
            />
            <div className="help">实际不超过数据集总量{curSet ? `（当前 ${curSet.item_count} 条）` : ''}；留空则按数据集全量抽取</div>
          </div>
        </div>
      </FormSection>

      <FormSection no="2" title="运行环境" cnt={collection ? `${collection.provider ?? (provider || '—')} · ${collection.name}` : '向量库 · 集合 · Embedding'} open={sec2} onOpen={setSec2}>
        <div style={grid2}>
          <div className="field">
            <label className="label" htmlFor="ev-vdb">向量库 Provider<span className="req">*</span></label>
            <input className="input mono" id="ev-vdb" value={provider} onChange={(e) => onProvider(e.target.value.trim())} placeholder="如 milvus（预填默认配置）" />
            <div className="help">与向量库名共同定位集合列表；预填默认知识库连接</div>
          </div>
          <div className="field">
            <label className="label" htmlFor="ev-vdbn">向量库名<span className="req">*</span></label>
            <input className="input mono" id="ev-vdbn" value={db} onChange={(e) => onDb(e.target.value.trim())} placeholder="如 prod（预填默认配置）" />
            <div className="help">切换后集合列表随之刷新</div>
          </div>
          <div className="field">
            <label className="label" htmlFor="ev-col">知识库集合</label>
            <ProviderIconSelect
              id="ev-col"
              ariaLabel="知识库集合"
              value={colId ?? (collection ? `${collection.provider}/${collection.db}/${collection.name}` : '')}
              onValueChange={setColId}
              placeholder={provider && db ? '该向量库暂无集合' : '请先填写向量库 Provider / 名称'}
              options={collections.map((c) => ({
                value: `${c.provider}/${c.db}/${c.name}`,
                label: label(c),
                iconProvider: c.provider ?? null,
              }))}
            />
            <div className="help">被测检索链路使用的向量库实例与集合</div>
          </div>
          <div className="field">
            <label className="label" htmlFor="ev-emb">Embedding 模型<span style={{ fontWeight: 400, color: 'var(--muted-fg)', fontSize: 12, marginLeft: 6 }}>（自动匹配）</span></label>
            <input className="input" id="ev-emb" readOnly value={collection?.embedding_model ? `${collection.embedding_model}（${collection.dimension} 维）` : '—'} />
            <div className="help">自动匹配所选集合的写入模型</div>
          </div>
          <div className="field">
            <label className="label" htmlFor="ev-judge">评测 LLM<span className="req">*</span></label>
            <ProviderIconSelect
              id="ev-judge"
              ariaLabel="评测 LLM"
              value={judgeId != null ? String(judgeId) : ''}
              onValueChange={(v) => setJudgeId(Number(v) || null)}
              placeholder="请选择 Judge 模型…"
              options={llms.map((c) => ({
                value: String(c.id),
                label: `${c.model_display_name}（${c.model_name}）`,
                iconProvider: c.provider,
              }))}
            />
            <div className="help">评测判分模型；提交时随运行归档（契约字段 llm_config_id 兼容保留）</div>
          </div>
        </div>
      </FormSection>

      <FormSection
        no="3"
        title="检索参数（高级）"
        cnt="12 项 · 预填编排基线"
        open={sec3}
        onOpen={setSec3}
        right={
          <span
            className={cn('text-[11.5px]', deviates.length ? 'font-semibold' : 'font-normal')}
            style={deviates.length ? { color: 'var(--warn)', background: 'var(--warn-soft)', border: '1px solid color-mix(in oklab, var(--warn) 35%, transparent)', borderRadius: 999, padding: '0 7px' } : { color: 'var(--muted-fg)' }}
          >
            {deviates.length ? `与默认配置不一致 ×${deviates.length}` : '与默认配置一致'}
          </span>
        }
      >
        <div className="callout info" style={{ marginBottom: 12, padding: '8px 12px', fontSize: 12.5 }}>
          <Info className="ic ic-sm" style={{ color: 'var(--info)', flex: 'none', marginTop: 2 }} />
          <div className="flex1">
            以下参数预填当前默认值，仅影响本次运行；发起后整体快照归档。<span style={{ color: 'var(--warn)' }}>琥珀色标记</span>表示与默认配置不一致。
          </div>
        </div>
        {deviates.length > 0 ? (
          <p style={{ fontSize: 12, color: 'var(--warn)', background: 'var(--warn-soft)', border: '1px solid color-mix(in oklab, var(--warn) 30%, transparent)', borderRadius: 'var(--radius-sm)', padding: '6px 10px', margin: '0 0 12px' }}>
            与默认配置不一致：{deviates.map((f) => `${f.label} ${String(baseline[f.key])}→${String(advValues[f.key])}`).join(' · ')}
          </p>
        ) : null}
        <div style={grid2}>
          {ADV_FIELDS.map((f) => {
            const dev = String(advValues[f.key]) !== String(baseline[f.key])
            return (
              <div className="field" key={f.key} style={{ marginBottom: 14, minWidth: 0 }}>
                {f.kind === 'number' ? (
                  <>
                    <label className="label" htmlFor={`rp-${f.key}`}>{f.label}</label>
                    <input
                      className={cn('input num', dev && 'border-[var(--warn)]')}
                      style={dev ? { borderColor: 'var(--warn)' } : undefined}
                      id={`rp-${f.key}`}
                      type="number"
                      min={f.min}
                      max={f.max}
                      step={f.step}
                      value={Number(advValues[f.key])}
                      onChange={(e) => setAdv({ ...advValues, [f.key]: Number(e.target.value) })}
                    />
                  </>
                ) : (
                  <>
                    <span className="label">{f.label}</span>
                    <label className="row" style={{ gap: 8, fontSize: 13 }}>
                      <input
                        type="checkbox"
                        role="switch"
                        className="switch"
                        checked={Boolean(advValues[f.key])}
                        aria-label={`启用${f.label}`}
                        onChange={(e) => setAdv({ ...advValues, [f.key]: e.target.checked })}
                      />
                      启用
                    </label>
                  </>
                )}
                {dev ? <div className="help" style={{ color: 'var(--warn)' }}>编排：{String(baseline[f.key])}</div> : null}
              </div>
            )
          })}
        </div>
        <div className="help" style={{ marginTop: 2 }}>稀疏锚点仅作用于混合 / 本地模式；图展开跳数与图证据块上限仅作用于图谱模式；未启用项提交时按「—」归档。</div>
      </FormSection>

      <div className="help row wrap" style={{ gap: 5, marginTop: 8 }}>
        <Info className="ic ic-sm" style={{ flex: 'none' }} />
        评测题为单轮提问（无会话历史），规划检索按「首轮免改写」跳过；评测 LLM 取任务模型实时配置。
      </div>
    </EvalDrawer>
  )
}

/* ================= 详情抽屉 kv 快照 ================= */
function KvGrid({ rows }: { rows: [string, string][] }) {
  if (rows.length === 0) return <div className="muted" style={{ fontSize: 12 }}>—</div>
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '2px 28px' }}>
      {rows.map(([k, v]) => (
        <div key={k} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 12, fontSize: 12.5, padding: '6px 0', borderBottom: '1px dashed var(--border)', minWidth: 0 }}>
          <span style={{ color: 'var(--muted-fg)', flex: 'none' }}>{k}</span>
          <b className="mono" style={{ fontSize: 12, fontWeight: 500, textAlign: 'right', overflowWrap: 'anywhere' }}>{v}</b>
        </div>
      ))}
    </div>
  )
}

function envSnapshotRows(run: EvalRunResp | null): [string, string][] {
  const cc = (run?.collection_config ?? {}) as Record<string, unknown>
  const sc = (run?.sample_config ?? {}) as Record<string, unknown>
  const rows: [string, string][] = [
    ['向量数据库', String(cc.provider ?? cc.vector_db_name ?? '—') + (cc.vector_db_name && cc.provider ? ` · ${String(cc.vector_db_name)}` : '')],
    ['知识库集合', String(cc.collection_name ?? '—')],
    ['Embedding 模型', cc.embedding_model ? `${String(cc.embedding_model)}${cc.dimension ? `（${String(cc.dimension)} 维）` : ''}` : '—'],
    ['评测 LLM（Judge）', run?.judge_model ?? '—'],
    ['抽样方式', sc.method || sc.sample_method ? `${String(sc.method ?? sc.sample_method)} · ${String(sc.size ?? sc.sample_size ?? '—')}` : '全量'],
  ]
  return rows
}

function paramSnapshotRows(run: EvalRunResp | null): [string, string][] {
  const snap = (run?.retrieval_snapshot ?? {}) as Record<string, unknown>
  const rows: [string, string][] = [['检索模式', modeLabel(run?.retrieval_mode ?? null)]]
  for (const f of ADV_FIELDS) {
    const hit = f.aliases.find((a) => snap[a] !== undefined)
    rows.push([f.label, hit !== undefined ? (typeof snap[hit] === 'boolean' ? (snap[hit] ? '开' : '关') : String(snap[hit])) : '—'])
  }
  return rows
}

/* ================= 页面 ================= */
export function Component() {
  const qc = useQueryClient()
  const [tab, setTab] = useState<string>('all')
  const [filterSet, setFilterSet] = useState<number | ''>('')
  const [filterStatus, setFilterStatus] = useState<string>('')
  const [keyword, setKeyword] = useState('')
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)

  const [drawerCreate, setDrawerCreate] = useState(false)
  const [detailId, setDetailId] = useState<number | null>(null)
  const [retryTarget, setRetryTarget] = useState<EvalRunResp | null>(null)
  const [delTarget, setDelTarget] = useState<EvalRunResp | null>(null)
  const [itemPage, setItemPage] = useState(1)
  const [itemSize, setItemSize] = useState<number>(ITEM_PAGE_SIZE)
  const [secEnv, setSecEnv] = useState(false)
  const [secParam, setSecParam] = useState(false)
  const [activeItem, setActiveItem] = useState<EvalRunItemResp | null>(null)

  /* ---- 列表（运行中退避轮询 1s→10s） ---- */
  const hasActiveRun = useCallback((data: unknown) => {
    const items = (data as AxiosResponse<EvalRunPage> | undefined)?.data?.items
    return Boolean(items?.some((r) => statusMeta(r.status).active))
  }, [])
  const pollInterval = useBackoffPolling(hasActiveRun)
  const runsQuery = useListEvalRuns(runsParams({ page, size, mode: tab, evalSetId: filterSet || undefined }), {
    query: { refetchInterval: pollInterval },
  })
  const allRuns = useMemo(() => unwrap(runsQuery.data)?.items ?? [], [runsQuery.data])
  const runs = useMemo(
    () =>
      allRuns.filter((r) => {
        if (filterStatus && statusMeta(r.status).label !== filterStatus) return false
        if (keyword.trim()) {
          const kw = keyword.trim().toLowerCase()
          const hay = `${r.name ?? ''} ${r.eval_set_name ?? ''} run-${r.id}`.toLowerCase()
          if (!hay.includes(kw)) return false
        }
        return true
      }),
    [allRuns, filterStatus, keyword],
  )
  const total = unwrap(runsQuery.data)?.total ?? runs.length

  /* ---- 模式 Tab：标签以 /qa/retrieval-modes 下发为准（离线回退静态表）；
       计数为服务端全量 total（列表按页返回，当前页凑数会少计/切 Tab 清零） ---- */
  const modesQuery = useListQaRetrievalModes()
  const modeTabs = useMemo(() => {
    const live = unwrap(modesQuery.data)?.modes
    const modes = live?.length ? live.map((m) => ({ value: m.value as string, label: m.label })) : EVAL_MODE_TABS.slice(1)
    return [{ value: 'all', label: '全部' }, ...modes]
  }, [modesQuery.data])
  const tabCounts = useEvalModeCounts(modeTabs)

  /* ---- 最优运行（当前页完成态中 RAGAS 最高 → 列表加粗） ---- */
  const bestRunId = useMemo(() => {
    let best: number | null = null
    let bestVal = -Infinity
    for (const r of runs) {
      if (statusMeta(r.status).active) continue
      const v = r.avg_ragas_score ?? [r.avg_faithfulness, r.avg_answer_relevancy, r.avg_context_precision, r.avg_context_recall].find((x) => x != null) ?? -Infinity
      if (v != null && v > bestVal) {
        bestVal = v
        best = r.id
      }
    }
    return best
  }, [runs])

  /* ---- 选项数据 ---- */
  const setsQuery = useListEvalSets({ page: 1, size: 100 })
  const sets = useMemo(() => unwrap(setsQuery.data)?.items ?? [], [setsQuery.data])
  const llmsQuery = useListLlmConfigs({ page: 1, size: 100 })
  const llms = useMemo(() => unwrap(llmsQuery.data)?.items ?? [], [llmsQuery.data])
  const qaQuery = useGetQaConfig()
  const qaConfig = unwrap(qaQuery.data)

  /* 运行环境：provider / db 预填默认 knowledge_base，可改 */
  const [vecProvider, setVecProvider] = useState('')
  const [vecDb, setVecDb] = useState('')
  const kbSynced = useRef(false)
  useEffect(() => {
    if (kbSynced.current || !qaConfig) return
    kbSynced.current = true
    const kb = (qaConfig.knowledge_base ?? {}) as Record<string, unknown>
    const pick = (keys: string[]): string => {
      for (const k of keys) {
        const v = kb[k]
        if (typeof v === 'string' && v) return v
      }
      return ''
    }
    setVecProvider((prev) => prev || pick(['provider', 'vector_provider', 'store_provider']))
    setVecDb((prev) => prev || pick(['db', 'vector_db_name', 'database', 'vector_database']))
  }, [qaConfig])
  const colsQuery = useListVectorCollections(vecProvider, vecDb, { page: 1, size: 100 }, {
    query: { enabled: Boolean(vecProvider && vecDb) },
  })
  const collections = useMemo(() => unwrap(colsQuery.data)?.items ?? [], [colsQuery.data])

  /* ---- 详情 ---- */
  const detailQuery = useGetEvalRun(detailId ?? 0, { query: { enabled: detailId != null } })
  const detail = unwrap(detailQuery.data) ?? allRuns.find((r) => r.id === detailId) ?? null
  const runItemsQuery = useListEvalRunItems(detailId ?? 0, { page: itemPage, size: itemSize }, { query: { enabled: detailId != null } })
  const runItems = unwrap(runItemsQuery.data)?.items ?? []

  /* ---- mutations ---- */
  const createRun = useCreateEvalRun()
  const deleteRun = useDeleteEvalRun()
  const retryRun = useRetryEvalRun()
  const cancelRun = useCancelEvalRun()

  const invalidateRuns = () => {
    void qc.invalidateQueries({ queryKey: RUNS_KEY })
    if (detailId != null) void qc.invalidateQueries({ queryKey: [`/api/v1/eval/runs/${detailId}`] })
  }

  const submitRun = async (payload: Record<string, unknown>) => {
    try {
      await createRun.mutateAsync({ data: payload as never })
      toast.success('已提交评测任务')
      setDrawerCreate(false)
      setTab('all')
      setPage(1)
      invalidateRuns()
    } catch {
      toast.error('提交评测任务失败，请检查运行环境配置')
    }
  }

  const doRetry = async () => {
    if (!retryTarget) return
    try {
      await retryRun.mutateAsync({ runId: retryTarget.id })
      toast.success(`已从失败处重新入队：${retryTarget.name ?? `run-${retryTarget.id}`}`)
      setRetryTarget(null)
      invalidateRuns()
    } catch {
      toast.error('重试失败')
    }
  }

  const doDelete = async () => {
    if (!delTarget) return
    try {
      await deleteRun.mutateAsync({ runId: delTarget.id })
      toast.success(`已删除评测任务：${delTarget.name ?? `run-${delTarget.id}`}`)
      if (detailId === delTarget.id) setDetailId(null)
      setDelTarget(null)
      invalidateRuns()
    } catch {
      toast.error('删除评测任务失败')
    }
  }

  const doCancel = async (run: EvalRunResp) => {
    try {
      await cancelRun.mutateAsync({ runId: run.id }) // 204 → invalidate 列表；409 由 catch 兜底
      toast.success(`已请求终止：${run.name ?? `run-${run.id}`}`)
      invalidateRuns()
    } catch (e) {
      const code = (e as { response?: { status?: number; data?: { code?: string } } }).response
      if (code?.status === 409) toast.error('该任务已结束，无法终止')
      else toast.error('终止请求失败，请重试')
    }
  }

  const scoreCell = (run: EvalRunResp, v: number | null | undefined, title?: string) => {
    const best = run.id === bestRunId
    return (
      <td className="num" title={title}>
        {v == null ? <span className="muted">—</span> : <b className={best ? 'ok-c' : undefined}>{formatScore(v)}</b>}
      </td>
    )
  }

  const detailProgressPct =
    detail && detail.total_items > 0 ? Math.round((detail.scored_items / detail.total_items) * 100) : 0

  return (
    <main className="page">
      <div className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb"><span>评测分析</span><span>/</span>评测任务</div>
            <h1>评测任务</h1>
            <p className="muted" style={{ fontSize: '12.5px', margin: '2px 0 0' }}>启动 RAG 系统多维度指标评测，跟踪及分析历史任务进度</p>
          </div>
          <div className="actions">
            <button type="button" className="btn" onClick={invalidateRuns} disabled={runsQuery.isFetching}>
              <RefreshCw className={cn('ic', runsQuery.isFetching && 'ic-spin')} />
              刷新
            </button>
            <button type="button" className="btn primary" onClick={() => setDrawerCreate(true)}>
              <Plus className="ic" />
              新建评测任务
            </button>
          </div>
        </div>
      </div>

      <div className="content">
        {/* 模式 Tab（六模式全称，占满整行） */}
        <div className="toolbar">
          <div className="tabs" role="tablist" aria-label="按检索模式过滤">
            {modeTabs.map((m) => (
              <button
                key={m.value}
                type="button"
                role="tab"
                aria-selected={tab === m.value}
                className={cn('tab', tab === m.value && 'active')}
                onClick={() => { setTab(m.value); setPage(1) }}
              >
                {m.label}
                <span className="cnt">{tabCounts[m.value] ?? 0}</span>
              </button>
            ))}
          </div>
        </div>

        {/* 三过滤器：数据集 / 状态 / 关键词 */}
        <div className="toolbar">
          <Filter className="ic muted" />
          <select
            className="select"
            style={{ width: 200 }}
            aria-label="按数据集过滤"
            value={filterSet}
            onChange={(e) => { setFilterSet(e.target.value === '' ? '' : Number(e.target.value)); setPage(1) }}
          >
            <option value="">全部数据集</option>
            {sets.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
          <select
            className="select"
            style={{ width: 140 }}
            aria-label="按状态过滤"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
          >
            <option value="">全部状态</option>
            <option value="排队中">排队中</option>
            <option value="运行中">运行中</option>
            <option value="完成">完成</option>
            <option value="失败">失败</option>
          </select>
          <div className="search-wrap">
            <Search className="ic" />
            <input
              className="input with-ic"
              style={{ width: 220 }}
              placeholder="搜索任务名称 / 数据集 / run-id"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
            />
          </div>
          <span className="spacer" />
          <span className="muted" style={{ fontSize: 12 }}>共 <span className="num">{total}</span> 条任务</span>
        </div>

        {/* 13 列大表 */}
        {runsQuery.isLoading ? (
          <div className="card row" style={{ padding: '34px 16px', justifyContent: 'center', gap: 8, color: 'var(--muted-fg)', fontSize: 13 }}>
            <LoaderCircle className="ic ic-spin" />
            加载中...
          </div>
        ) : runs.length === 0 ? (
          <div className="card">
            <EvalEmpty
              title="暂无评测任务"
              hint="点击右上角「新建评测任务」发起首次评测；运行完成后可进入分析看板对比多 run 指标"
              icon={<BarChart3 className="ic" />}
            />
          </div>
        ) : (
          <div className="table-wrap">
            <table className="tbl" style={{ minWidth: 1320 }}>
              <thead>
                <tr>
                  <th style={{ minWidth: 140 }}>数据集</th>
                  <th style={{ minWidth: 200 }}>任务名称</th>
                  <th>模式</th>
                  <th>状态</th>
                  <th className="num">进度</th>
                  <th className="num" title="判题失败 / 超时占比">QA 异常率</th>
                  <th className="num" title="faithfulness">忠实度</th>
                  <th className="num" title="answer_relevancy">答案相关性</th>
                  <th className="num" title="context_precision">上下文精确率</th>
                  <th className="num" title="context_recall">上下文召回率</th>
                  <th className="num" title="ragas_score">RAGAS 综合分</th>
                  <th className="num" title="被测应答 + 评测 Judge 合计">Token 用量</th>
                  <th style={{ width: 160 }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => {
                  const active = statusMeta(r.status).active
                  return (
                    <tr key={r.id} data-mode={r.retrieval_mode ?? ''} data-run={`run-${r.id}`}>
                      <td>{r.eval_set_name ?? `#${r.eval_set_id}`}</td>
                      <td>
                        <span
                          className="cell-main cell-link"
                          title="点击查看详情"
                          onClick={() => { setDetailId(r.id); setItemPage(1) }}
                        >
                          {r.name ?? `run-${r.id}`}
                        </span>
                        <div className="cell-sub mono">run-{r.id} · {formatRelativeTime(r.created_at)}</div>
                      </td>
                      <td><EvalModePill mode={r.retrieval_mode} /></td>
                      <td>
                        {/* 失败原因不再平铺：感叹号图标悬浮展示，避免长错误撑高行 */}
                        <span className="row" style={{ gap: 5, flexWrap: 'nowrap' }}>
                          {r.error_message ? (
                            <span
                              title={r.error_message}
                              style={{ display: 'inline-flex', cursor: 'help', color: 'var(--destructive)', flex: 'none' }}
                              aria-label="失败原因"
                            >
                              <CircleAlert className="ic ic-sm" />
                            </span>
                          ) : null}
                          <EvalStatusBadge status={r.status} />
                        </span>
                      </td>
                      <td className="num">{r.scored_items}/{r.total_items}</td>
                      <td className="num">
                        {r.qa_error_rate == null ? <span className="muted">—</span> : (
                          <b className={r.id === bestRunId ? 'ok-c' : undefined} style={r.qa_error_rate > 0.1 ? { color: 'var(--destructive)' } : undefined}>
                            {formatErrorRate(r.qa_error_rate)}
                          </b>
                        )}
                      </td>
                      {scoreCell(r, r.avg_faithfulness, 'faithfulness')}
                      {scoreCell(r, r.avg_answer_relevancy, 'answer_relevancy')}
                      {scoreCell(r, r.avg_context_precision, 'context_precision')}
                      {scoreCell(r, r.avg_context_recall, 'context_recall')}
                      {scoreCell(r, r.avg_ragas_score, 'ragas_score')}
                      <td className="num">{r.eval_tokens_used ? <b className={r.id === bestRunId ? 'ok-c' : undefined}>{formatTokens(r.eval_tokens_used)}</b> : <span className="muted">—</span>}</td>
                      <td>
                        <div className="row">
                          <button type="button" className="op-link" title="详情" onClick={() => { setDetailId(r.id); setItemPage(1) }}>
                            <Eye className="ic ic-sm" />
                            <span>详情</span>
                          </button>
                          {/* 不可用的动作不渲染：运行中无重试，已结束无终止 */}
                          {!active && (
                            <button type="button" className="op-link" title="重试（从失败处）" onClick={() => setRetryTarget(r)}>
                              <RotateCw className="ic ic-sm" />
                              <span>重试</span>
                            </button>
                          )}
                          {active && (
                            <button type="button" className="op-link" title="终止该评测任务（题间生效）" onClick={() => void doCancel(r)}>
                              <StopCircle className="ic ic-sm" />
                              终止
                            </button>
                          )}
                          <button type="button" className="op-link danger" title="删除" onClick={() => setDelTarget(r)}>
                            <Trash2 className="ic ic-sm" />
                            删除
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        <EvalPager
          page={page}
          size={size}
          total={total}
          onPage={setPage}
          onSize={(s) => { setSize(s); setPage(1) }}
        />
        <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
          指标口径：忠实度 / 答案相关性 / 上下文精确率 / 上下文召回率 / RAGAS 综合分由 RAGAS 计算；QA 异常率 = 判题失败与超时占比；Token 用量含被测应答与评测 Judge。<b className="ok-c">加粗</b>为当前最优运行；跨检索模式的指标不可直接对比。
        </p>
      </div>

      {/* ---- 新建评测任务抽屉 ---- */}
      <CreateRunDrawer
        open={drawerCreate}
        onClose={() => setDrawerCreate(false)}
        sets={sets}
        llms={llms}
        collections={collections}
        qaConfig={(qaConfig?.retrieval_config ?? null) as Record<string, unknown> | null}
        provider={vecProvider}
        db={vecDb}
        onProvider={setVecProvider}
        onDb={setVecDb}
        onSubmit={(p) => void submitRun(p)}
        busy={createRun.isPending}
      />

      {/* ---- 任务详情抽屉 ---- */}
      <EvalDrawer
        open={detailId != null}
        onClose={() => { setDetailId(null); setActiveItem(null) }}
        wide
        title={detail?.name ?? `run-${detailId ?? ''}`}
        sub={detail ? `${detail.eval_set_name ?? `#${detail.eval_set_id}`} · run-${detail.id} · ${formatRelativeTime(detail.created_at)}` : '—'}
        icon={<List className="ic-lg" style={{ color: 'var(--primary)' }} />}
        badge={detail ? <EvalStatusBadge status={detail.status} /> : null}
        footer={
          <>
            {!detail || statusMeta(detail.status).active ? null : (
              <button
                type="button"
                className="btn"
                title="重试（从失败处）"
                onClick={() => setRetryTarget(detail)}
              >
                <RotateCw className="ic" />
                重试
              </button>
            )}
            <button type="button" className="btn danger" onClick={() => detail && setDelTarget(detail)}>
              <Trash2 className="ic" />
              删除
            </button>
            <span className="flex1" />
            <Link className="btn primary" to={`/eval/runs/${detailId ?? ''}`}>
              <BarChart3 className="ic" />
              查看分析看板
            </Link>
          </>
        }
      >
        {detail ? (
          <>
            <div className="spread" style={{ marginBottom: 14 }}>
              <span className="muted" style={{ fontSize: '12.5px' }}>
                进度 <b className="num" style={{ color: 'var(--foreground)' }}>{detail.scored_items}/{detail.total_items}</b>
              </span>
              <span className="num muted" style={{ fontSize: 12 }}>{detailProgressPct}%</span>
            </div>
            <div className="progress thin" style={{ marginBottom: 18 }}>
              <i style={{ width: `${detailProgressPct}%` }} />
            </div>

            {/* 指标卡（紧凑：给逐题结果让空间） */}
            <div className="grid g4f" style={{ gap: 8, marginBottom: 10 }}>
              {[
                { icon: <Target className="ic ic-sm" />, k: '忠实度', v: formatScore(detail.avg_faithfulness) },
                { icon: <Quote className="ic ic-sm" />, k: '答案相关性', v: formatScore(detail.avg_answer_relevancy) },
                { icon: <Filter className="ic ic-sm" />, k: '上下文精确率', v: formatScore(detail.avg_context_precision) },
                { icon: <Layers className="ic ic-sm" />, k: '上下文召回率', v: formatScore(detail.avg_context_recall) },
                { icon: <AlertTriangle className="ic ic-sm" style={{ color: 'var(--warn)' }} />, k: 'QA 异常率', v: formatErrorRate(detail.qa_error_rate) },
                { icon: <Sigma className="ic ic-sm" style={{ color: 'var(--primary)' }} />, k: 'RAGAS 综合分', v: formatScore(detail.avg_ragas_score) },
                { icon: <Cpu className="ic ic-sm" />, k: 'Token 用量', v: formatTokens(detail.eval_tokens_used) },
              ].map((s) => (
                <div key={s.k} className="stat" style={{ padding: '8px 12px' }}>
                  <div className="k" style={{ fontSize: 11.5 }}>{s.icon}{s.k}</div>
                  <div className="v num" style={{ fontSize: 15.5, marginTop: 2 }}>{s.v}</div>
                </div>
              ))}
            </div>

            {/* 快照区（默认折叠，点开查看） */}
            <FormSection
              icon={<Database className="ic ic-sm" style={{ color: 'var(--muted-fg)' }} />}
              title="运行环境（快照）"
              open={secEnv}
              onOpen={setSecEnv}
            >
              <KvGrid rows={envSnapshotRows(detail)} />
            </FormSection>
            <FormSection
              icon={<SlidersHorizontal className="ic ic-sm" style={{ color: 'var(--muted-fg)' }} />}
              title="检索参数（快照）"
              open={secParam}
              onOpen={setSecParam}
            >
              <KvGrid rows={paramSnapshotRows(detail)} />
            </FormSection>

            <div className="row" style={{ gap: 7, fontSize: 13, fontWeight: 600, margin: '14px 0 6px' }}>
              <List className="ic ic-sm" style={{ color: 'var(--muted-fg)' }} />
              逐题结果
              <span className="muted" style={{ fontSize: 11.5, fontWeight: 400 }}>点击行查看逐题详情</span>
            </div>
            {runItems.length === 0 ? (
              <div className="muted" style={{ fontSize: 12.5 }}>暂无逐题结果{statusMeta(detail.status).active ? '（运行中，完成后可下钻）' : ''}</div>
            ) : (
              <>
                <div className="table-wrap">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th className="num">case#</th>
                        <th>问题</th>
                        <th className="num" title="faithfulness">F</th>
                        <th className="num" title="answer_relevancy">AR</th>
                        <th className="num" title="context_precision">CP</th>
                        <th className="num" title="context_recall">CR</th>
                        <th>状态</th>
                      </tr>
                    </thead>
                    <tbody>
                      {runItems.map((it: EvalRunItemResp) => (
                        <tr
                          key={it.id}
                          style={{ cursor: 'pointer' }}
                          title="点击查看逐题详情"
                          onClick={() => setActiveItem(it)}
                        >
                          <td className="num">#{it.eval_set_item_id}</td>
                          <td><span className="truncate" style={{ display: 'block', maxWidth: 260 }}>{it.question}</span></td>
                          <td className="num">{formatScore(it.faithfulness)}</td>
                          <td className="num">{formatScore(it.answer_relevancy)}</td>
                          <td className="num">{formatScore(it.context_precision)}</td>
                          <td className="num">{formatScore(it.context_recall)}</td>
                          <td>
                            <span className={`badge ${it.status === 'completed' || it.status === 'scored' ? 'ok' : it.status === 'failed' || it.status === 'error' ? 'err' : 'neutral'}`}>
                              {it.status === 'completed' || it.status === 'scored' ? <CheckCircle2 className="ic ic-sm" /> : it.status === 'failed' || it.status === 'error' ? <AlertTriangle className="ic ic-sm" /> : null}
                              {it.status === 'completed' || it.status === 'scored' ? '已判分' : it.status === 'failed' || it.status === 'error' ? '失败' : it.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <EvalPager
                  page={itemPage}
                  size={itemSize}
                  total={unwrap(runItemsQuery.data)?.total ?? runItems.length}
                  onPage={setItemPage}
                  onSize={(s) => { setItemSize(s); setItemPage(1) }}
                />
              </>
            )}

            <div className="help row" style={{ gap: 5, marginTop: 14 }}>
              <Info className="ic ic-sm" style={{ flex: 'none' }} />
              以上配置为发起时归档快照；逐题明细与 case 级差异见分析看板。
            </div>
          </>
        ) : (
          <div className="empty"><LoaderCircle className="ic ic-spin" /></div>
        )}
      </EvalDrawer>

      {/* ---- 逐题详情弹窗（共享组件：左=问题/期望/实际回答 markdown 渲染，右=命中分块折叠懒加载） ---- */}
      <CaseDetailDialog
        open={!!activeItem}
        onClose={() => setActiveItem(null)}
        runId={detailId ?? 0}
        item={activeItem}
      />

      {/* ---- 重试确认 ---- */}
      <EvalConfirmDialog
        open={!!retryTarget}
        onClose={() => setRetryTarget(null)}
        onConfirm={() => void doRetry()}
        title="确认重试"
        confirmText="确认重试"
        busy={retryRun.isPending}
      >
        将清空「<b className="mono">{retryTarget?.name ?? `run-${retryTarget?.id}`}</b>」已产出的本题结果，并按原题目<b>从失败处重新执行</b>；已完成题目不重复计费。
      </EvalConfirmDialog>

      {/* ---- 删除确认 ---- */}
      <EvalConfirmDialog
        open={!!delTarget}
        onClose={() => setDelTarget(null)}
        onConfirm={() => void doDelete()}
        title="删除评测任务"
        confirmText="确认删除"
        danger
        busy={deleteRun.isPending}
      >
        将删除评测任务「<b className="mono">{delTarget?.name ?? `run-${delTarget?.id}`}</b>」及其全部逐题结果，该操作不可撤销。
      </EvalConfirmDialog>
    </main>
  )
}
