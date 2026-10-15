/** AnalysisIndexPage — /eval/analysis 侧边栏「分析看板」入口。
 *  分析看板本体是 /eval/runs/:id（:id = 任务A，?compare= 对比任务B）。
 *  默认进入：第一个有 run 的数据集 → 图谱检索（该数据集无 graph run 时退回其最新 run）
 *  → 该上下文最新的两个任务对比。无任何 run 时展示引导空态。 */
import { Link, Navigate } from 'react-router'
import { BarChart3, LoaderCircle } from 'lucide-react'
import { useListEvalRuns, useListEvalSets } from '@/api/generated/eval/eval'
import { unwrap } from '../lib'
import { EvalEmpty } from '../components/EvalBits'

export function Component() {
  const runsQuery = useListEvalRuns({ page: 1, size: 100 })
  const setsQuery = useListEvalSets({ page: 1, size: 100 })
  const runs = unwrap(runsQuery.data)?.items ?? []
  const sets = unwrap(setsQuery.data)?.items ?? []

  /* ---- 默认落点：第一个能凑齐「同数据集 · 同模式 ≥2 条」的数据集（图谱优先，
 *  否则该数据集最新 run 所属模式）→ 该上下文最新两条任务；
 *  所有数据集都凑不齐时退回第一个有 run 的数据集的单任务（不跨模式对比）。 ---- */
  const target = (() => {
    if (runs.length === 0) return null
    const setOrder: number[] = [...sets.map((s) => s.id)]
    for (const r of runs) {
      if (!setOrder.includes(r.eval_set_id)) setOrder.push(r.eval_set_id)
    }
    const pairOf = (pool: typeof runs) => (pool.length >= 2 ? { a: pool[0].id, b: pool[1].id } : null)
    let firstWithRuns: { a: number; b?: number } | null = null
    for (const setId of setOrder) {
      const inSet = runs.filter((r) => r.eval_set_id === setId)
      if (inSet.length === 0) continue
      if (!firstWithRuns) firstWithRuns = { a: inSet[0].id }
      const graphPair = pairOf(inSet.filter((r) => r.retrieval_mode === 'graph'))
      if (graphPair) return graphPair
      const byMode = new Map<string, typeof runs>()
      for (const r of inSet) {
        const modeKey = r.retrieval_mode ?? 'hybrid'
        byMode.set(modeKey, [...(byMode.get(modeKey) ?? []), r])
      }
      for (const [, bucket] of byMode) {
        const pair = pairOf(bucket)
        if (pair) return pair
      }
    }
    return firstWithRuns
  })()

  if (runsQuery.isLoading || setsQuery.isLoading) {
    return (
      <main className="page">
        <div className="card row" style={{ padding: '34px 16px', justifyContent: 'center', gap: 8, color: 'var(--muted-fg)', fontSize: 13 }}>
          <LoaderCircle className="ic ic-spin" />
          加载中...
        </div>
      </main>
    )
  }

  if (target) {
    return <Navigate to={`/eval/runs/${target.a}${target.b ? `?compare=${target.b}` : ''}`} replace />
  }

  return (
    <main className="page">
      <div className="page-head">
        <div className="breadcrumb"><span>评测分析</span><span>/</span>分析看板</div>
        <h1>分析看板</h1>
        <p className="muted" style={{ fontSize: '12.5px', margin: '2px 0 0' }}>双任务指标对比与逐题 case 下钻</p>
      </div>
      <div className="content">
        <div className="card">
          <EvalEmpty
            title="暂无可分析的评测任务"
            hint="先发起一次评测任务，运行完成后即可进入分析看板双任务对比指标、下钻 case 明细"
            icon={<BarChart3 className="ic" />}
          />
          <div style={{ display: 'flex', justifyContent: 'center', padding: '0 0 20px' }}>
            <Link className="btn primary" to="/eval/runs">
              前往评测任务
            </Link>
          </div>
        </div>
      </div>
    </main>
  )
}
