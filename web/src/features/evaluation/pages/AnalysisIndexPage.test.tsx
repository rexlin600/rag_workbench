/** AnalysisIndexPage 回归：默认进入「第一个有 run 的数据集 → 图谱检索 → 最新两任务对比」；
 *  数据集无 graph run 时退回其最新 run；无 run 时空态引导（P0 404 修复）。 */
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/api/generated/eval/eval', () => ({
  useListEvalRuns: vi.fn(),
  useListEvalSets: vi.fn(),
}))

import * as evalApi from '@/api/generated/eval/eval'
import { Component as AnalysisIndexPage } from './AnalysisIndexPage'

const queryOf = (data: unknown, extra?: Record<string, unknown>) => ({
  data, isLoading: false, isFetching: false, isError: false, error: null, ...extra,
})

function TargetProbe() {
  const loc = useLocation()
  return <div>落点：{loc.pathname}{loc.search}</div>
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/eval/analysis" element={<AnalysisIndexPage />} />
        <Route path="/eval/runs/:id" element={<TargetProbe />} />
      </Routes>
    </MemoryRouter>,
  )
}

const run = (id: number, evalSetId: number, retrievalMode: string, createdAt: string) => ({
  id, eval_set_id: evalSetId, name: `run-${id}`, status: 'completed', retrieval_mode: retrievalMode, created_at: createdAt,
})

describe('AnalysisIndexPage', () => {
  it('默认进入第一个数据集的图谱模式，最新两个任务对比', () => {
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(
      queryOf({ data: { items: [{ id: 1, name: 'A 集' }, { id: 2, name: 'B 集' }], total: 2, page: 1, size: 100 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(
      queryOf({
        data: {
          items: [
            run(180, 1, 'hybrid', '2026-10-10T01:00:00Z'),
            run(179, 1, 'graph', '2026-10-09T01:00:00Z'),
            run(178, 1, 'graph', '2026-10-08T01:00:00Z'),
            run(90, 2, 'graph', '2026-10-07T01:00:00Z'),
          ],
          total: 4, page: 1, size: 100,
        },
      }) as never,
    )
    renderAt('/eval/analysis')
    // 第一个数据集（A 集）有 graph run：取其最新两条 graph 任务对比
    expect(screen.getByText('落点：/eval/runs/179?compare=178')).toBeInTheDocument()
    expect(evalApi.useListEvalRuns).toHaveBeenCalledWith({ page: 1, size: 100 })
  })

  it('数据集无 graph run 时退回该数据集最新 run，仍带第二新任务对比', () => {
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(
      queryOf({ data: { items: [{ id: 1, name: 'A 集' }], total: 1, page: 1, size: 100 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(
      queryOf({
        data: {
          items: [
            run(181, 1, 'hybrid', '2026-10-10T01:00:00Z'),
            run(180, 1, 'hybrid', '2026-10-09T01:00:00Z'),
          ],
          total: 2, page: 1, size: 100,
        },
      }) as never,
    )
    renderAt('/eval/analysis')
    expect(screen.getByText('落点：/eval/runs/181?compare=180')).toBeInTheDocument()
  })

  it('对比必须同模式：第一个数据集凑不齐同模式两条时跳到下一个能凑齐的', () => {
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(
      queryOf({ data: { items: [{ id: 1, name: 'A 集' }, { id: 2, name: 'B 集' }], total: 2, page: 1, size: 100 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(
      queryOf({
        data: {
          items: [
            run(51, 1, 'mix', '2026-10-10T02:00:00Z'),
            run(50, 1, 'hybrid', '2026-10-10T01:00:00Z'),
            run(60, 2, 'graph', '2026-10-09T02:00:00Z'),
            run(59, 2, 'graph', '2026-10-09T01:00:00Z'),
          ],
          total: 4, page: 1, size: 100,
        },
      }) as never,
    )
    renderAt('/eval/analysis')
    expect(screen.getByText('落点：/eval/runs/60?compare=59')).toBeInTheDocument()
  })

  it('所有数据集都凑不齐同模式两条时，落第一个有 run 数据集的最新单任务', () => {
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(
      queryOf({ data: { items: [{ id: 1, name: 'A 集' }], total: 1, page: 1, size: 100 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(
      queryOf({
        data: {
          items: [
            run(51, 1, 'mix', '2026-10-10T02:00:00Z'),
            run(50, 1, 'hybrid', '2026-10-10T01:00:00Z'),
          ],
          total: 2, page: 1, size: 100,
        },
      }) as never,
    )
    renderAt('/eval/analysis')
    expect(screen.getByText('落点：/eval/runs/51')).toBeInTheDocument()
  })

  it('无 run 时空态引导前往评测任务，不再 404', () => {
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(
      queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(
      queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never,
    )
    renderAt('/eval/analysis')
    expect(screen.getByRole('heading', { name: '分析看板' })).toBeInTheDocument()
    expect(screen.getByText('暂无可分析的评测任务')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '前往评测任务' })).toHaveAttribute('href', '/eval/runs')
  })
})
