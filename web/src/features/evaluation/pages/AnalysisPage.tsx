/** AnalysisPage — /eval/runs/:id 分析看板。
 *  原型 eval-analysis.html：多 run 对比 / case 下钻。
 *  指标卡行（F/AR/CP/CR/引用覆盖 + δ 对比）+ RunCompareTable（P1-15 拉逐题 items 前端自算指标矩阵，
 *  Δ最优高亮）+ ScoreCharts（echarts 柱/雷达）+ CaseDrilldown（最差 N 切换 + case 详情弹窗）。
 *  run 选择支持 URL 参数（:id）与下拉（最近 runs）。 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  Download,
  Eye,
  Filter,
  Info,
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
} from '@/api/generated/eval/eval'
import type { EvalRunItemResp, EvalRunResp } from '@/api/generated/model'
import { formatScore } from '@/lib/format'
import { cn } from '@/lib/utils'
import { computeItemMetrics, modeLabel, unwrap, type ItemMetrics } from '../lib'
import { EvalDialog, EvalModePill, EvalStatusBadge } from '../components/EvalBits'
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

/** 单个 run 的逐题指标装配（P1-15 前端自算，size 上限 100/页）。 */
function RunMetricsFetcher({ runId, onMetrics }: { runId: number; onMetrics: (runId: number, m: ItemMetrics) => void }) {
  const q = useListEvalRunItems(runId, { page: 1, size: 100 })
  const items = unwrap(q.data)?.items
  const metrics = useMemo(() => (items ? computeItemMetrics(items) : null), [items])
  useEffect(() => {
    if (metrics) onMetrics(runId, metrics)
  }, [metrics, onMetrics, runId])
  return null
}

function delta(cur: number | null | undefined, base: number | null | undefined): { text: string; up: boolean } | null {
  if (cur == null || base == null) return null
  const d = cur - base
  return { text: `${d >= 0 ? '+' : ''}${d.toFixed(2)}`, up: d >= 0 }
}

export function Component() {
  const { id } = useParams()
  const navigate = useNavigate()
  const runId = Number(id) || 0

  const runQuery = useGetEvalRun(runId)
  const run = unwrap(runQuery.data) ?? null
  const runsQuery = useListEvalRuns({ page: 1, size: 50 })
  const recentRuns = useMemo(() => unwrap(runsQuery.data)?.items ?? [], [runsQuery.data])

  const itemsQuery = useListEvalRunItems(runId, { page: 1, size: 100 })
  const items = useMemo(() => unwrap(itemsQuery.data)?.items ?? [], [itemsQuery.data])

  /* ---- 对比 run 选择（当前 run 默认入选；候选 = 同数据集最近完成 run，兜底最近 run） ---- */
  const candidates = useMemo(() => {
    const sameSet = recentRuns.filter((r) => r.eval_set_id === run?.eval_set_id && r.id !== runId)
    const pool = sameSet.length > 0 ? sameSet : recentRuns.filter((r) => r.id !== runId)
    return pool.slice(0, 6)
  }, [recentRuns, run?.eval_set_id, runId])
  const [selected, setSelected] = useState<number[]>([])
  const [compareId, setCompareId] = useState<number | ''>('')
  useEffect(() => {
    if (selected.length === 0 && candidates.length > 0) {
      setSelected(candidates.slice(0, 2).map((r) => r.id))
      setCompareId(candidates[0]?.id ?? '')
    }
  }, [candidates, selected.length])

  /* ---- P1-15：逐题 items 前端自算指标矩阵 ---- */
  const [metricsMap, setMetricsMap] = useState<Record<number, ItemMetrics>>({})
  const onMetrics = useCallback((rid: number, m: ItemMetrics) => {
    setMetricsMap((prev) => (prev[rid] === m ? prev : { ...prev, [rid]: m }))
  }, [])

  const metricOf = useCallback(
    (r: EvalRunResp | null | undefined, key: MetricKey): number | null => {
      const fromItems = r ? metricsMap[r.id]?.[key as keyof ItemMetrics] : undefined
      if (typeof fromItems === 'number') return fromItems
      const runLevel: Record<string, number | null | undefined> = {
        faithfulness: r?.avg_faithfulness,
        answer_relevancy: r?.avg_answer_relevancy,
        context_precision: r?.avg_context_precision,
        context_recall: r?.avg_context_recall,
        ragas_score: r?.avg_ragas_score,
        citationCoverage: r?.citation_coverage,
      }
      return runLevel[key] ?? null
    },
    [metricsMap],
  )

  const selectedRuns = useMemo(
    () => [run, ...candidates.filter((r) => selected.includes(r.id))].filter((r): r is EvalRunResp => Boolean(r)),
    [run, candidates, selected],
  )
  const compareRun = useMemo(
    () => selectedRuns.find((r) => r.id === compareId) ?? selectedRuns.find((r) => r.id !== runId) ?? null,
    [selectedRuns, compareId, runId],
  )

  /* ---- Δ最优：每列最优值加粗高亮；行 Δ = 四指标相对最优行的平均差 ---- */
  const bestByCol = useMemo(() => {
    const out = {} as Record<MetricKey, number>
    for (const m of METRIC_KEYS) {
      out[m] = Math.max(...selectedRuns.map((r) => metricOf(r, m) ?? -1), -1)
    }
    return out
  }, [selectedRuns, metricOf])
  const bestRowId = useMemo(() => {
    let bestId: number | null = null
    let bestVal = -Infinity
    for (const r of selectedRuns) {
      const rows = METRIC_KEYS.map((k) => metricOf(r, k)).filter((v): v is number => v != null)
      if (!rows.length) continue
      const v = rows.reduce((a, b) => a + b, 0) / rows.length
      if (v > bestVal) {
        bestVal = v
        bestId = r.id
      }
    }
    return bestId
  }, [selectedRuns, metricOf])
  const worstRowId = useMemo(() => {
    let worstId: number | null = null
    let worstVal = Infinity
    for (const r of selectedRuns) {
      const rows = METRIC_KEYS.map((k) => metricOf(r, k)).filter((v): v is number => v != null)
      if (!rows.length) continue
      const v = rows.reduce((a, b) => a + b, 0) / rows.length
      if (v < worstVal) {
        worstVal = v
        worstId = r.id
      }
    }
    return worstId
  }, [selectedRuns, metricOf])
  const rowDelta = (r: EvalRunResp): number | null => {
    const best = selectedRuns.find((x) => x.id === bestRowId)
    if (!best || best.id === r.id) return null
    const diffs = METRIC_KEYS.map((k) => {
      const a = metricOf(r, k)
      const b = metricOf(best, k)
      return a != null && b != null ? a - b : null
    }).filter((v): v is number => v != null)
    return diffs.length ? diffs.reduce((x, y) => x + y, 0) / diffs.length : null
  }

  /* ---- case 下钻 ---- */
  const [worstOnly, setWorstOnly] = useState(true)
  const [activeCase, setActiveCase] = useState<EvalRunItemResp | null>(null)
  const sortedItems = useMemo(() => {
    const arr = [...items]
    arr.sort((a, b) => (a.faithfulness ?? 2) - (b.faithfulness ?? 2))
    return arr
  }, [items])
  const drillItems = worstOnly ? sortedItems.slice(0, 20) : sortedItems

  /* ---- 导出对比表 CSV（前端拼装） ---- */
  const exportCsv = () => {
    const header = ['run', 'dataset', 'mode', 'judge_model', 'F', 'AR', 'CP', 'CR', 'RAGAS', 'sample']
    const lines = selectedRuns.map((r) =>
      [
        `run-${r.id}`,
        r.eval_set_name ?? '',
        modeLabel(r.retrieval_mode),
        r.judge_model ?? '',
        METRIC_KEYS.map((k) => metricOf(r, k)?.toFixed(3) ?? ''),
        (metricOf(r, 'ragas_score')?.toFixed(3) ?? ''),
        metricsMap[r.id]?.sampleCount ?? '',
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

  /* ---- ScoreCharts（echarts 柱 / 雷达） ---- */
  const barOption = useMemo<EChartsOption>(
    () => ({
      grid: { left: 36, right: 12, top: 30, bottom: 26 },
      tooltip: { trigger: 'axis', valueFormatter: (v) => Number(v).toFixed(3) },
      legend: { top: 0, right: 0, textStyle: { color: CHART_COLORS.muted(), fontSize: 11 } },
      xAxis: { type: 'category', data: ['F', 'AR', 'CP', 'CR'], axisLine: { lineStyle: { color: CHART_COLORS.border() } }, axisLabel: { color: CHART_COLORS.muted() } },
      yAxis: { type: 'value', max: 100, splitLine: { lineStyle: { color: CHART_COLORS.border() } }, axisLabel: { color: CHART_COLORS.muted() } },
      series: selectedRuns.map((r, i) => ({
        name: `run-${r.id}`,
        type: 'bar',
        barMaxWidth: 26,
        itemStyle: { color: r.id === runId ? CHART_COLORS.primary() : i === 1 ? CHART_COLORS.info() : CHART_COLORS.muted(), borderRadius: [3, 3, 0, 0] },
        data: METRIC_KEYS.map((k) => Math.round((metricOf(r, k) ?? 0) * 1000) / 10),
      })),
    }),
    [selectedRuns, metricOf, runId],
  )
  const radarRuns = [run, compareRun].filter((r): r is EvalRunResp => Boolean(r))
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
          data: radarRuns.map((r, i) => ({
            name: `run-${r.id}`,
            value: [...METRIC_KEYS, 'ragas_score'].map((k) => metricOf(r, k as MetricKey) ?? 0),
            itemStyle: { color: i === 0 ? CHART_COLORS.primary() : CHART_COLORS.info() },
            lineStyle: { color: i === 0 ? CHART_COLORS.primary() : CHART_COLORS.info() },
            areaStyle: { opacity: 0.12 },
          })),
        },
      ],
    }),
    [radarRuns, metricOf],
  )

  const sampleCount = metricsMap[runId]?.sampleCount ?? items.length

  return (
    <main className="page">
      {/* 拉取逐题指标（对比表/图表共用） */}
      {selectedRuns.map((r) => (
        <RunMetricsFetcher key={`${r.id}`} runId={r.id} onMetrics={onMetrics} />
      ))}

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
            <select
              className="select"
              style={{ width: 220 }}
              aria-label="切换当前 run"
              value={runId || ''}
              onChange={(e) => navigate(`/eval/runs/${e.target.value}`)}
            >
              {recentRuns.length === 0 ? <option value={runId}>run-{runId}</option> : null}
              {recentRuns.map((r) => (
                <option key={r.id} value={r.id}>
                  run-{r.id} · {r.name ?? ''} · {r.eval_set_name ?? ''}
                </option>
              ))}
            </select>
            <button type="button" className="btn" onClick={exportCsv} title="导出对比表 CSV（前端拼装）">
              <Download className="ic" />
              导出
            </button>
            <label className="row" style={{ gap: 8, cursor: 'pointer' }}>
              <span className="muted" style={{ fontSize: '12.5px' }}>
                对比 {compareRun ? <span className="mono">run-{compareRun.id}</span> : '—'}
              </span>
              <select
                className="select"
                style={{ width: 150 }}
                aria-label="选择对比基准 run"
                value={compareId}
                onChange={(e) => setCompareId(e.target.value === '' ? '' : Number(e.target.value))}
              >
                <option value="">不对比</option>
                {candidates.map((r) => (
                  <option key={r.id} value={r.id}>run-{r.id} · {r.name ?? ''}</option>
                ))}
              </select>
            </label>
          </div>
        </div>
      </div>

      <div className="content">
        {/* 指标卡行（vs 对比基准） */}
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

        {/* ScoreCharts：柱（多 run × 4 指标） + 雷达（当前 vs 基准） */}
        <div className="grid" style={{ gridTemplateColumns: '3fr 2fr', marginBottom: 16 }}>
          <div className="card">
            <div className="card-h">
              <BarChart3 className="ic muted" />
              <h3>多 run 指标对比</h3>
              <span className="spacer" />
              <span className="muted" style={{ fontSize: 11.5 }}>条高 = 指标分值 ×100</span>
            </div>
            <div className="card-b">
              <EvalChart option={barOption} height={240} ariaLabel="多 run 四指标柱状对比" />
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
              <EvalChart option={radarOption} height={240} ariaLabel="当前 run 与基准 run 指标雷达" />
            </div>
          </div>
        </div>

        {/* RunCompareTable（P1-15：拉 items 自算指标矩阵，Δ最优高亮） */}
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-h">
            <Activity className="ic muted" />
            <h3>多 run 对比</h3>
            <span className="badge neutral">前端自算 · 每页至多 100 case</span>
            <span className="spacer" />
            <div className="row wrap" style={{ gap: 6 }}>
              {candidates.map((r) => (
                <label key={r.id} className={cn('chip', selected.includes(r.id) && 'on')} style={{ gap: 6 }}>
                  <input
                    type="checkbox"
                    className="checkbox"
                    checked={selected.includes(r.id)}
                    onChange={(e) =>
                      setSelected((prev) => (e.target.checked ? [...prev, r.id] : prev.filter((x) => x !== r.id)))
                    }
                  />
                  <span className="mono">run-{r.id}</span>
                </label>
              ))}
            </div>
          </div>
          <div className="card-b">
            <div className="table-wrap" style={{ border: 0, boxShadow: 'none' }}>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>运行</th>
                    <th>配置</th>
                    {METRIC_KEYS.map((k) => (
                      <th key={k} className="num" title={k}>{METRIC_META.find((m) => m.key === k)?.short}</th>
                    ))}
                    <th className="num" title="四指标相对最优的平均差">Δ最优</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedRuns.map((r) => {
                    const isBest = r.id === bestRowId
                    const d = rowDelta(r)
                    return (
                      <tr key={r.id} className={cn(r.id === runId && 'selected')}>
                        <td>
                          <span className="cell-main mono">run-{r.id}</span>
                          <div className="cell-sub">{r.name ?? ''}</div>
                        </td>
                        <td>
                          {r.judge_model ?? '—'} · {modeLabel(r.retrieval_mode)}检索
                          <div className="cell-sub">{metricsMap[r.id] ? `自算 ${metricsMap[r.id].sampleCount} case` : 'run 级均值'}</div>
                        </td>
                        {METRIC_KEYS.map((k) => {
                          const v = metricOf(r, k)
                          const best = v != null && v === bestByCol[k]
                          return (
                            <td className="num" key={k}>
                              {v == null ? <span className="muted">—</span> : <b className={best ? 'ok-c' : undefined}>{formatScore(v)}</b>}
                            </td>
                          )
                        })}
                        <td className="num">
                          {isBest ? (
                            <span className="badge ok"><span className="dot" />最优</span>
                          ) : d == null ? (
                            <span className="muted">—</span>
                          ) : (
                            <span className="err-c">{d >= 0 ? '+' : ''}{d.toFixed(2)}</span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <div className="help row" style={{ gap: 5, marginTop: 6 }}>
              <Info className="ic ic-sm" style={{ flex: 'none' }} />
              指标由逐题 items 前端自算（P1-15）；加粗 = 该列最优；跨检索模式的指标不可直接对比。
            </div>
          </div>
        </div>

        {/* 汇总条 */}
        <div className="row wrap" style={{ gap: 16, background: 'var(--secondary)', border: '1px solid var(--border)', borderRadius: 'var(--radius)', padding: '9px 14px', marginBottom: 16, fontSize: '12.5px' }}>
          <span className="row" style={{ gap: 6 }}>
            <TrendingUp className="ic muted" />
            最优 <b className="num">{bestRowId != null ? `run-${bestRowId}` : '—'}</b>
          </span>
          <span className="muted">·</span>
          <span className="row" style={{ gap: 6 }}>
            <TrendingDown className="ic muted" />
            最差 <b className="num">{worstRowId != null ? `run-${worstRowId}` : '—'}</b>
          </span>
          <span className="muted">·</span>
          <span className="row" style={{ gap: 6 }}>
            <CheckCircle2 className="ic muted" />
            口径 {sampleCount > 0 ? sampleCount : totalItemsOf(run)} case · {selectedRuns.length} run
          </span>
          <span style={{ flex: 1 }} />
          <span className="muted" style={{ fontSize: 11.5 }}>P1-15 · 指标自算不含未完成 run</span>
        </div>

        {/* case 下钻 */}
        <div className="card">
          <div className="card-h">
            <List className="ic muted" />
            <h3>case 下钻</h3>
            <span className="badge neutral">按 F 升序</span>
            <span className="spacer" />
            <div className="seg">
              <button type="button" className={cn(worstOnly && 'on')} onClick={() => setWorstOnly(true)}>最差 20 条</button>
              <button type="button" className={cn(!worstOnly && 'on')} onClick={() => setWorstOnly(false)}>全部 {items.length}</button>
            </div>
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
                        <td className="num">{it.retrieved_contexts?.length ?? '—'}</td>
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
            )}
          </div>
        </div>
      </div>

      {/* case 详情弹窗 */}
      <EvalDialog
        open={!!activeCase}
        onClose={() => setActiveCase(null)}
        title={activeCase ? `case #${activeCase.eval_set_item_id}` : 'case'}
        badge={activeCase ? <span className="badge neutral mono">F {formatScore(activeCase.faithfulness)}</span> : null}
        icon={<Eye className="ic" />}
        footer={<button type="button" className="btn" onClick={() => setActiveCase(null)}>关闭</button>}
      >
        {activeCase ? (
          <>
            <div style={{ padding: '9px 0', borderTop: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.05em', color: 'var(--muted-fg)', marginBottom: 3 }}>问题</div>
              <div style={{ fontSize: 13, lineHeight: 1.6 }}>{activeCase.question}</div>
            </div>
            <div style={{ padding: '9px 0', borderTop: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.05em', color: 'var(--muted-fg)', marginBottom: 3 }}>期望答案</div>
              <div style={{ fontSize: 13, lineHeight: 1.6 }}>{activeCase.ground_truth}</div>
            </div>
            <div style={{ padding: '9px 0', borderTop: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.05em', color: 'var(--muted-fg)', marginBottom: 3 }}>实际回答</div>
              <div style={{ fontSize: 13, lineHeight: 1.6 }}>{activeCase.generated_answer || '—'}</div>
              {activeCase.error_message ? <div className="err-c" style={{ fontSize: 12, marginTop: 4 }}>⚠ {activeCase.error_message}</div> : null}
            </div>
            <div style={{ padding: '9px 0 4px', borderTop: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.05em', color: 'var(--muted-fg)', marginBottom: 3 }}>
                命中分块 · <span className="num">{activeCase.retrieved_contexts?.length ?? 0}</span>
              </div>
              <div className="mono" style={{ fontSize: 12, lineHeight: 1.7, whiteSpace: 'pre-wrap' }}>
                {activeCase.retrieved_contexts?.length ? activeCase.retrieved_contexts.map((c, i) => `[${i + 1}] ${c.length > 160 ? `${c.slice(0, 160)}…` : c}`).join('\n') : '—'}
              </div>
            </div>
          </>
        ) : null}
      </EvalDialog>
    </main>
  )
}

/** run 级 total_items 兜底展示。 */
function totalItemsOf(run: EvalRunResp | null): number {
  return run?.total_items ?? 0
}
