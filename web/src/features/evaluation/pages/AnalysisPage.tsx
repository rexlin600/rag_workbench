/** AnalysisPage — /eval/runs/:id 分析看板（:id = 任务A，?compare= 对比任务B）。
 *  评测按「数据集 × 检索模式」组织：页头下一行三级筛选（数据集 → 检索模式 →
 *  任务A / 对比任务B，候选 = 同数据集同模式的最近任务），导出独立在页头右侧。
 *  指标卡行（F/AR/CP/CR/引用覆盖 + δ vs B）+ 柱状/雷达图（A vs B）+
 *  case 下钻（服务端分页：按 F 升序最差优先，每页 5/10/20/50/100/200，默认 10）。 */
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import {
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  Download,
  Eye,
  Filter,
  LayoutGrid,
  List,
  LoaderCircle,
  MessageSquareText,
  Search,
  Target,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import type { EChartsOption } from 'echarts'
import {
  useGetEvalRun,
  useListEvalRunItems,
  useListEvalRuns,
  useListEvalSets,
} from '@/api/generated/eval/eval'
import type { EvalRunItemResp, EvalRunResp } from '@/api/generated/model'
import { formatScore } from '@/lib/format'
import { EVAL_MODES, modeLabel, runsParams, unwrap } from '../lib'
import { EvalModePill, EvalPager, EvalStatusBadge } from '../components/EvalBits'
import { CaseDetailDialog } from '../components/CaseDetailDialog'
import { CHART_COLORS, EvalChart } from '../components/EvalChart'

const METRIC_KEYS = ['faithfulness', 'answer_relevancy', 'context_precision', 'context_recall'] as const
type MetricKey = (typeof METRIC_KEYS)[number] | 'ragas_score' | 'citationCoverage'

const METRIC_META: { key: MetricKey; short: string; label: string }[] = [
  { key: 'faithfulness', short: 'F', label: 'faithfulness 忠实度' },
  { key: 'answer_relevancy', short: 'AR', label: 'answer_relevancy 相关性' },
  { key: 'context_precision', short: 'CP', label: 'context_precision 精确率' },
  { key: 'context_recall', short: 'CR', label: 'context_recall 召回率' },
  { key: 'citationCoverage', short: '引用覆盖', label: 'citation_coverage 引用覆盖' },
]

/** case 下钻每页条数（默认 10；上限 200 对齐后端 PaginationParams）。 */
const CASE_SIZE_OPTIONS = [5, 10, 20, 50, 100, 200] as const

function delta(cur: number | null | undefined, base: number | null | undefined): { text: string; up: boolean } | null {
  if (cur == null || base == null) return null
  const d = cur - base
  return { text: `${d >= 0 ? '+' : ''}${d.toFixed(2)}`, up: d >= 0 }
}

/** run 级聚合指标（后端联表口径，不再是前端逐题自算）。 */
function metricOf(r: EvalRunResp | null | undefined, key: MetricKey): number | null {
  if (!r) return null
  const runLevel: Record<MetricKey, number | null | undefined> = {
    faithfulness: r.avg_faithfulness,
    answer_relevancy: r.avg_answer_relevancy,
    context_precision: r.avg_context_precision,
    context_recall: r.avg_context_recall,
    ragas_score: r.avg_ragas_score,
    citationCoverage: r.citation_coverage,
  }
  return runLevel[key] ?? null
}

/** 四指标均分（对比两 run 谁更优）。 */
function meanScoreOf(r: EvalRunResp): number | null {
  const vals = METRIC_KEYS.map((k) => metricOf(r, k)).filter((v): v is number => v != null)
  if (!vals.length) return null
  return vals.reduce((a, b) => a + b, 0) / vals.length
}

/** 在 run 池（最新在前）按偏好模式依次挑一个：数据集/模式切换的落点任务。 */
function pickRun(pool: EvalRunResp[], preferredModes: (string | null | undefined)[]): EvalRunResp | undefined {
  for (const mode of preferredModes) {
    if (!mode) continue
    const hit = pool.find((r) => r.retrieval_mode === mode)
    if (hit) return hit
  }
  return pool[0]
}

export function Component() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const runId = Number(id) || 0
  const compareParam = Number(searchParams.get('compare')) || 0

  /* ---- 数据源：任务A / 题集下拉 / 同上下文任务候选 / 近期 runs（跨上下文跳转落点） ---- */
  const runQuery = useGetEvalRun(runId)
  const run = unwrap(runQuery.data) ?? null
  const setsQuery = useListEvalSets({ page: 1, size: 100 })
  const sets = useMemo(() => unwrap(setsQuery.data)?.items ?? [], [setsQuery.data])
  const recentQuery = useListEvalRuns({ page: 1, size: 100 })
  const recentRuns = useMemo(() => unwrap(recentQuery.data)?.items ?? [], [recentQuery.data])

  const mode = run?.retrieval_mode ?? ''
  const candidatesQuery = useListEvalRuns(runsParams({ page: 1, size: 100, mode, evalSetId: run?.eval_set_id }), {
    query: { enabled: !!run },
  })
  const taskOptions = useMemo(() => {
    const list = unwrap(candidatesQuery.data)?.items ?? []
    if (run && !list.some((r) => r.id === run.id)) return [run, ...list]
    return list
  }, [candidatesQuery.data, run])

  /* ---- 对比任务B：URL 参数优先，缺省 = 同上下文最新的另一条（最新两个任务默认对比） ---- */
  const compareId = useMemo<number | ''>(() => {
    if (compareParam && compareParam !== runId) {
      // 列表未加载完时信任 URL（直达深链）；加载完后要求确实存在（防脏参数）
      const known = recentRuns.some((r) => r.id === compareParam) || taskOptions.some((r) => r.id === compareParam)
      if (known || recentRuns.length === 0) return compareParam
    }
    return taskOptions.find((r) => r.id !== runId)?.id ?? ''
  }, [compareParam, runId, recentRuns, taskOptions])
  const compareRun = useMemo(
    () => taskOptions.find((r) => r.id === compareId) ?? recentRuns.find((r) => r.id === compareId) ?? null,
    [taskOptions, recentRuns, compareId],
  )
  useEffect(() => {
    const wanted = compareId === '' ? null : String(compareId)
    if ((searchParams.get('compare') ?? null) === wanted) return
    setSearchParams(
      (prev) => {
        if (wanted) prev.set('compare', wanted)
        else prev.delete('compare')
        return prev
      },
      { replace: true },
    )
  }, [compareId, searchParams, setSearchParams])

  const selectedRuns = useMemo(() => {
    const arr: EvalRunResp[] = []
    if (run) arr.push(run)
    if (compareRun && compareRun.id !== run?.id) arr.push(compareRun)
    return arr
  }, [run, compareRun])

  /* ---- 汇总条：两任务中谁更优（四指标均分） ---- */
  const { bestRunId, worstRunId } = useMemo(() => {
    let bestId: number | null = null
    let worstId: number | null = null
    let bestVal = -Infinity
    let worstVal = Infinity
    for (const r of selectedRuns) {
      const v = meanScoreOf(r)
      if (v == null) continue
      if (v > bestVal) {
        bestVal = v
        bestId = r.id
      }
      if (v < worstVal) {
        worstVal = v
        worstId = r.id
      }
    }
    return { bestRunId: bestId, worstRunId: worstId }
  }, [selectedRuns])

  /* ---- 筛选跳转：数据集/模式切换落到该上下文的最优最新任务，任务A/B 在同上下文内切换 ---- */
  const goRun = (nextId: number, keepCompare: boolean) => {
    const qs = keepCompare ? searchParams.toString() : ''
    navigate(`/eval/runs/${nextId}${qs ? `?${qs}` : ''}`)
  }
  const onDatasetChange = (nextSetId: number) => {
    if (!run || nextSetId === run.eval_set_id) return
    const inSet = recentRuns.filter((r) => r.eval_set_id === nextSetId)
    const target = pickRun(inSet, [run.retrieval_mode, 'graph'])
    if (target) goRun(target.id, false)
  }
  const onModeChange = (nextMode: string) => {
    if (!run || nextMode === run.retrieval_mode) return
    const inSet = recentRuns.filter((r) => r.eval_set_id === run.eval_set_id && r.retrieval_mode === nextMode)
    const target = inSet.find((r) => r.id !== runId) ?? inSet[0]
    if (target) goRun(target.id, false)
  }
  const onTaskAChange = (nextId: number) => {
    if (nextId === runId) return
    goRun(nextId, nextId !== compareId)
  }
  const onTaskBChange = (value: string) => {
    const next = new URLSearchParams(searchParams)
    if (value === '') next.delete('compare')
    else next.set('compare', value)
    setSearchParams(next)
  }

  /** 该数据集下各模式任务数（legacy 未归档按 hybrid 计，对齐后端过滤口径）；空模式置灰。 */
  const modeOptions = useMemo(() => {
    const inSet = recentRuns.filter((r) => r.eval_set_id === run?.eval_set_id)
    return EVAL_MODES.map((m) => ({
      ...m,
      count: inSet.filter((r) => (r.retrieval_mode ?? 'hybrid') === m.value).length,
    }))
  }, [recentRuns, run?.eval_set_id])

  /** 对比候选 = 同上下文任务（排除 A）；当前对比 run 跨上下文时补插，保证下拉如实反映。 */
  const compareOptions = useMemo(() => {
    const list = taskOptions.filter((r) => r.id !== runId)
    if (compareRun && compareRun.id !== runId && !list.some((r) => r.id === compareRun.id)) {
      return [compareRun, ...list]
    }
    return list
  }, [taskOptions, compareRun, runId])

  /* ---- 导出对比表 CSV（run 级聚合，A/B 两行） ---- */
  const exportCsv = () => {
    const header = ['run', 'dataset', 'mode', 'judge_model', 'F', 'AR', 'CP', 'CR', 'RAGAS', 'cases']
    const lines = selectedRuns.map((r) =>
      [
        `run-${r.id}`,
        r.eval_set_name ?? '',
        modeLabel(r.retrieval_mode),
        r.judge_model ?? '',
        METRIC_KEYS.map((k) => metricOf(r, k)?.toFixed(3) ?? ''),
        metricOf(r, 'ragas_score')?.toFixed(3) ?? '',
        r.total_items != null ? String(r.total_items) : '',
      ]
        .flat()
        .map((v) => `"${String(v).replace(/"/g, '""')}"`)
        .join(','),
    )
    const csv = [header.join(','), ...lines].join('\n')
    const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `run-${runId}-compare.csv`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    toast.success(`已导出 run-${runId}-compare.csv`)
  }

  /* ---- ScoreCharts（echarts 柱 / 雷达，A vs B） ---- */
  const barOption = useMemo<EChartsOption>(
    () => ({
      grid: { left: 36, right: 12, top: 30, bottom: 26 },
      tooltip: { trigger: 'axis', valueFormatter: (v) => Number(v).toFixed(3) },
      legend: { top: 0, right: 0, textStyle: { color: CHART_COLORS.muted(), fontSize: 11 } },
      xAxis: { type: 'category', data: ['F', 'AR', 'CP', 'CR'], axisLine: { lineStyle: { color: CHART_COLORS.border() } }, axisLabel: { color: CHART_COLORS.muted() } },
      yAxis: { type: 'value', max: 100, splitLine: { lineStyle: { color: CHART_COLORS.border() } }, axisLabel: { color: CHART_COLORS.muted() } },
      series: selectedRuns.map((r) => ({
        name: `run-${r.id}`,
        type: 'bar',
        barMaxWidth: 26,
        itemStyle: { color: r.id === runId ? CHART_COLORS.primary() : CHART_COLORS.info(), borderRadius: [3, 3, 0, 0] },
        data: METRIC_KEYS.map((k) => Math.round((metricOf(r, k) ?? 0) * 1000) / 10),
      })),
    }),
    [selectedRuns, runId],
  )
  const radarOption = useMemo<EChartsOption>(
    () => ({
      tooltip: { valueFormatter: (v) => Number(v).toFixed(3) },
      legend: { top: 0, right: 0, textStyle: { color: CHART_COLORS.muted(), fontSize: 11 } },
      radar: {
        indicator: [
          { name: 'F', max: 1 },
          { name: 'AR', max: 1 },
          { name: 'CP', max: 1 },
          { name: 'CR', max: 1 },
          { name: 'RAGAS', max: 1 },
        ],
        splitLine: { lineStyle: { color: CHART_COLORS.border() } },
        axisLine: { lineStyle: { color: CHART_COLORS.border() } },
        axisName: { color: CHART_COLORS.muted(), fontSize: 11 },
      },
      series: [
        {
          type: 'radar',
          data: selectedRuns.map((r, i) => ({
            name: `run-${r.id}`,
            value: [...METRIC_KEYS, 'ragas_score'].map((k) => metricOf(r, k as MetricKey) ?? 0),
            itemStyle: { color: i === 0 ? CHART_COLORS.primary() : CHART_COLORS.info() },
            lineStyle: { color: i === 0 ? CHART_COLORS.primary() : CHART_COLORS.info() },
            areaStyle: { opacity: 0.12 },
          })),
        },
      ],
    }),
    [selectedRuns],
  )

  /* ---- case 下钻：服务端分页（按 F 升序最差优先，null 恒最后） ---- */
  const [casePage, setCasePage] = useState(1)
  const [caseSize, setCaseSize] = useState(10)
  useEffect(() => {
    setCasePage(1)
  }, [runId, caseSize])
  const itemsQuery = useListEvalRunItems(runId, { page: casePage, size: caseSize, sort: 'faithfulness' })
  const itemsPage = unwrap(itemsQuery.data)
  const drillItems = itemsPage?.items ?? []
  const drillTotal = itemsPage?.total ?? 0
  const [activeCase, setActiveCase] = useState<EvalRunItemResp | null>(null)

  return (
    <main className="page">
      <div className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>评测分析</span><span>/</span>
              <Link to="/eval/runs">评测任务</Link><span>/</span>分析看板 · run-{runId}
            </div>
            <h1>分析看板</h1>
            <div className="row" style={{ gap: 10, marginTop: 2 }}>
              <span className="mono muted" style={{ fontSize: '12.5px' }}>run-{runId}</span>
              {run ? (
                <>
                  <span className="badge neutral">{run.eval_set_name ?? `#${run.eval_set_id}`}</span>
                  <EvalStatusBadge status={run.status} />
                  <EvalModePill mode={run.retrieval_mode} />
                </>
              ) : null}
            </div>
          </div>
          <div className="actions">
            <button type="button" className="btn" onClick={exportCsv} title="导出 A/B 对比表 CSV（run 级聚合）">
              <Download className="ic" />
              导出
            </button>
          </div>
        </div>
      </div>

      <div className="content">
        {/* 三级筛选：数据集 → 检索模式 → 任务A / 对比任务B（同数据集同模式内切换） */}
        <div className="toolbar" role="group" aria-label="分析对象筛选">
          <Filter className="ic muted" />
          <span className="muted" style={{ fontSize: 12 }}>数据集</span>
          <select
            className="select"
            style={{ width: 190 }}
            aria-label="按数据集筛选"
            value={run?.eval_set_id ?? ''}
            onChange={(e) => onDatasetChange(Number(e.target.value))}
          >
            {sets.length === 0 ? <option value={run?.eval_set_id ?? ''}>{run?.eval_set_name ?? '—'}</option> : null}
            {sets.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
          <span className="muted" style={{ fontSize: 12 }}>检索模式</span>
          <select
            className="select"
            style={{ width: 130 }}
            aria-label="按检索模式筛选"
            value={mode}
            onChange={(e) => onModeChange(e.target.value)}
          >
            {modeOptions.map((m) => (
              <option
                key={m.value}
                value={m.value}
                disabled={m.count === 0 && m.value !== mode}
              >
                {m.label}
                {m.count > 0 ? ` (${m.count})` : ''}
              </option>
            ))}
          </select>
          <span className="muted" style={{ fontSize: 12 }}>任务</span>
          <select
            className="select"
            style={{ width: 220 }}
            aria-label="选择任务 A"
            value={runId || ''}
            onChange={(e) => onTaskAChange(Number(e.target.value))}
          >
            {taskOptions.length === 0 ? <option value={runId}>run-{runId}</option> : null}
            {taskOptions.map((r) => (
              <option key={r.id} value={r.id}>
                run-{r.id} · {r.name ?? ''}
              </option>
            ))}
          </select>
          <span className="muted" style={{ fontSize: 12 }}>对比</span>
          <select
            className="select"
            style={{ width: 220 }}
            aria-label="选择对比任务 B"
            value={compareId}
            onChange={(e) => onTaskBChange(e.target.value)}
          >
            <option value="">不对比</option>
            {compareOptions.map((r) => (
              <option key={r.id} value={r.id}>
                run-{r.id} · {r.name ?? ''}
              </option>
            ))}
          </select>
          <span className="spacer" />
          <span className="muted" style={{ fontSize: 12 }}>
            同数据集 · 同检索模式下共 <span className="num">{Math.max(taskOptions.length, run ? 1 : 0)}</span> 个任务
          </span>
        </div>

        {/* 指标卡行（vs 对比任务B） */}
        <div className="grid g4" style={{ marginBottom: 16 }}>
          {METRIC_META.map((m) => {
            const cur = metricOf(run, m.key)
            const base = compareRun ? metricOf(compareRun, m.key) : null
            const d = compareRun ? delta(cur, base) : null
            const icon =
              m.key === 'faithfulness' ? <CheckCircle2 className="ic ic-sm" />
                : m.key === 'answer_relevancy' ? <MessageSquareText className="ic ic-sm" />
                  : m.key === 'context_precision' ? <Filter className="ic ic-sm" />
                    : m.key === 'context_recall' ? <Search className="ic ic-sm" />
                      : <Target className="ic ic-sm" />
            return (
              <div className="stat" key={m.key}>
                <div className="k">{icon}{m.label}</div>
                <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-end' }}>
                  <div className="v">{formatScore(cur)}</div>
                </div>
                {d ? (
                  <span className={`delta ${d.up ? 'up' : 'down'}`}>
                    {d.up ? <ArrowUpRight className="ic ic-sm" /> : <ArrowDownRight className="ic ic-sm" />}
                    {d.text}
                    <span className="muted" style={{ fontWeight: 400 }}> vs run-{compareRun?.id}</span>
                  </span>
                ) : null}
              </div>
            )
          })}
        </div>

        {/* ScoreCharts：柱（A/B × 4 指标） + 雷达（A vs B） */}
        <div className="grid" style={{ gridTemplateColumns: '3fr 2fr', marginBottom: 16 }}>
          <div className="card">
            <div className="card-h">
              <BarChart3 className="ic muted" />
              <h3>指标对比</h3>
              <span className="spacer" />
              <span className="muted" style={{ fontSize: 11.5 }}>条高 = 指标分值 ×100</span>
            </div>
            <div className="card-b">
              <EvalChart option={barOption} height={240} ariaLabel="两任务四指标柱状对比" />
            </div>
          </div>
          <div className="card">
            <div className="card-h">
              <LayoutGrid className="ic muted" />
              <h3>指标画像（雷达）</h3>
              <span className="spacer" />
              <span className="muted" style={{ fontSize: 11.5 }}>F / AR / CP / CR / RAGAS</span>
            </div>
            <div className="card-b">
              <EvalChart option={radarOption} height={240} ariaLabel="任务 A 与对比任务 B 指标雷达" />
            </div>
          </div>
        </div>

        {/* 汇总条 */}
        <div className="row wrap" style={{ gap: 16, background: 'var(--secondary)', border: '1px solid var(--border)', borderRadius: 'var(--radius)', padding: '9px 14px', marginBottom: 16, fontSize: '12.5px' }}>
          <span className="row" style={{ gap: 6 }}>
            <TrendingUp className="ic muted" />
            最优 <b className="num">{bestRunId != null ? `run-${bestRunId}` : '—'}</b>
          </span>
          <span className="muted">·</span>
          <span className="row" style={{ gap: 6 }}>
            <TrendingDown className="ic muted" />
            最差 <b className="num">{worstRunId != null ? `run-${worstRunId}` : '—'}</b>
          </span>
          <span className="muted">·</span>
          <span className="row" style={{ gap: 6 }}>
            <CheckCircle2 className="ic muted" />
            口径 run 级聚合 · {run?.total_items ?? 0} case · {selectedRuns.length} run
          </span>
          <span style={{ flex: 1 }} />
          <span className="muted" style={{ fontSize: 11.5 }}>跨检索模式的指标不可直接对比</span>
        </div>

        {/* case 下钻（服务端分页） */}
        <div className="card">
          <div className="card-h">
            <List className="ic muted" />
            <h3>case 下钻</h3>
            <span className="badge neutral">按 F 升序 · 最差优先</span>
          </div>
          <div className="card-b">
            {itemsQuery.isLoading ? (
              <div className="row" style={{ justifyContent: 'center', padding: 24, color: 'var(--muted-fg)', fontSize: 13 }}>
                <LoaderCircle className="ic ic-spin" />
                加载逐题结果...
              </div>
            ) : drillItems.length === 0 ? (
              <div className="muted" style={{ fontSize: 12.5, padding: '8px 2px' }}>
                暂无逐题结果（run 未完成或无抽样明细）。
              </div>
            ) : (
              <>
                <div className="table-wrap" style={{ border: 0, boxShadow: 'none' }}>
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th className="num">case#</th>
                        <th style={{ minWidth: 200 }}>问题</th>
                        <th style={{ minWidth: 150 }}>期望</th>
                        <th style={{ minWidth: 260 }}>实际回答（截断）</th>
                        <th className="num">F 分</th>
                        <th className="num">命中分块</th>
                        <th style={{ width: 56 }}>操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      {drillItems.map((it) => (
                        <tr key={it.id}>
                          <td className="num">#{it.eval_set_item_id}</td>
                          <td><span className="truncate" style={{ display: 'block', maxWidth: 240 }}>{it.question}</span></td>
                          <td><span className="truncate" style={{ display: 'block', maxWidth: 180 }}>{it.ground_truth}</span></td>
                          <td>
                            <span className="truncate" style={{ display: 'block', maxWidth: 340 }}>
                              {it.generated_answer || (it.error_message ? `⚠ ${it.error_message}` : '—')}
                            </span>
                          </td>
                          <td className="num">
                            {it.faithfulness == null ? <span className="muted">—</span> : (
                              <b className={it.faithfulness < 0.6 ? 'err-c' : undefined}>{formatScore(it.faithfulness)}</b>
                            )}
                          </td>
                          <td className="num">{it.retrieved_context_count ?? '—'}</td>
                          <td>
                            <button type="button" className="btn ghost icon sm" title="查看 case" onClick={() => setActiveCase(it)}>
                              <Eye className="ic ic-sm" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <EvalPager
                  page={casePage}
                  size={caseSize}
                  total={drillTotal}
                  onPage={setCasePage}
                  onSize={setCaseSize}
                  sizeOptions={CASE_SIZE_OPTIONS}
                />
              </>
            )}
          </div>
        </div>
      </div>

      {/* case 详情弹窗（共享组件：markdown 渲染 + 命中分块右侧折叠懒加载） */}
      <CaseDetailDialog
        open={!!activeCase}
        onClose={() => setActiveCase(null)}
        runId={runId}
        item={activeCase}
      />
    </main>
  )
}
