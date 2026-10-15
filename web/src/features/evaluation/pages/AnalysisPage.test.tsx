/** AnalysisPage 渲染测试：三级筛选（数据集/模式/双任务）+ 指标卡 + case 下钻服务端分页
 *  （mock generated hooks 与 echarts；多 run 对比表已移除）。 */
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/api/generated/eval/eval', () => ({
  useGetEvalRun: vi.fn(),
  useListEvalRuns: vi.fn(),
  useListEvalRunItems: vi.fn(),
  useListEvalSets: vi.fn(),
  useGetEvalRunItem: vi.fn(),
}))
vi.mock('@/features/evaluation/components/EvalChart', () => ({
  EvalChart: () => <div data-testid="eval-chart" />,
  CHART_COLORS: {
    primary: () => '#f00',
    info: () => '#0f0',
    warn: () => '#ff0',
    ok: () => '#0ff',
    muted: () => '#888',
    border: () => '#ccc',
    card: () => '#fff',
  },
}))

import * as evalApi from '@/api/generated/eval/eval'
import { Component as AnalysisPage } from './AnalysisPage'

const queryOf = (data: unknown) => ({ data, isLoading: false, isFetching: false, isError: false, error: null })

const run1042 = {
  id: 1042, eval_set_id: 1, name: '基线对比-分解族权', status: 'completed',
  total_items: 200, scored_items: 200, qa_error_rate: 0.025, citation_coverage: 0.96,
  avg_faithfulness: 0.91, avg_answer_relevancy: 0.88, avg_context_precision: 0.83, avg_context_recall: 0.79,
  avg_ragas_score: 0.85, eval_tokens_used: 3_200_000, eval_set_name: '产品FAQ · 200 条',
  retrieval_mode: 'hybrid', judge_model: 'gpt-4o-mini', created_at: '2026-10-09T06:22:00Z',
}
const run1039 = {
  ...run1042, id: 1039, name: '全量回归-TopN12',
  avg_faithfulness: 0.87, avg_answer_relevancy: 0.86, avg_context_precision: 0.84, avg_context_recall: 0.71,
  avg_ragas_score: 0.82, created_at: '2026-10-08T08:40:00Z',
}
const run1035 = { ...run1042, id: 1035, name: '向量模式对照', retrieval_mode: 'vector', created_at: '2026-10-07T08:40:00Z' }

const runItemRows = [
  { id: 1, eval_run_id: 1042, eval_set_item_id: 12, question: 'Milvus 集合的分区键是什么？', ground_truth: 'knowledge_base_id', status: 'scored', generated_answer: '按知识库 ID 分区…', retrieved_context_count: 1, faithfulness: 0.47, answer_relevancy: 0.7, context_precision: 0.6, context_recall: 0.66, ragas_score: 0.6, item_tokens_used: 900 },
  { id: 2, eval_run_id: 1042, eval_set_item_id: 187, question: 'GraphRAG 的社区摘要分几层？', ground_truth: '3 层：局部 / 全局 / 桥接', status: 'scored', generated_answer: '分为 2 层…', retrieved_context_count: 2, faithfulness: 0.41, answer_relevancy: 0.6, context_precision: 0.5, context_recall: 0.33, ragas_score: 0.46, item_tokens_used: 1200 },
]

describe('AnalysisPage', () => {
  it('三级筛选 + 导出独立右上 + 指标卡（vs 默认对比任务）+ 图表；多 run 对比表已移除', () => {
    vi.mocked(evalApi.useGetEvalRun).mockReturnValue(queryOf({ data: run1042 }) as never)
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(
      queryOf({ data: { items: [{ id: 1, name: '产品FAQ · 200 条' }], total: 1, page: 1, size: 100 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRuns).mockImplementation(((params?: { eval_set_id?: number }) =>
      queryOf({
        data: params?.eval_set_id
          ? { items: [run1042, run1039], total: 2, page: 1, size: 100 }
          : { items: [run1042, run1039, run1035], total: 3, page: 1, size: 100 },
      }) as never) as never)
    vi.mocked(evalApi.useListEvalRunItems).mockReturnValue(
      queryOf({ data: { items: runItemRows, total: 2, page: 1, size: 10 } }) as never,
    )

    render(
      <MemoryRouter initialEntries={['/eval/runs/1042']}>
        <Routes>
          <Route path="/eval/runs/:id" element={<AnalysisPage />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByRole('heading', { name: '分析看板' })).toBeInTheDocument()
    // 5 张指标卡（F / AR / CP / CR / 引用覆盖）
    expect(screen.getByText('faithfulness 忠实度')).toBeInTheDocument()
    expect(screen.getByText('context_recall 召回率')).toBeInTheDocument()
    expect(screen.getByText('citation_coverage 引用覆盖')).toBeInTheDocument()
    // echarts 图表位（柱 + 雷达）
    expect(screen.getAllByTestId('eval-chart').length).toBe(2)
    // 导出按钮独立在页头右侧；对比任务缺省 = 同上下文最新的另一条
    expect(screen.getByRole('button', { name: '导出' })).toBeInTheDocument()
    // 每张指标卡都有 δ vs 默认对比任务
    expect(screen.getAllByText('vs run-1039').length).toBe(5)
    // 三级筛选：数据集 / 检索模式 / 任务A / 对比任务B
    expect(screen.getByLabelText('按数据集筛选')).toHaveValue('1')
    expect(screen.getByLabelText('按检索模式筛选')).toHaveValue('hybrid')
    expect(screen.getByLabelText('选择任务 A')).toHaveValue('1042')
    expect(screen.getByLabelText('选择对比任务 B')).toHaveValue('1039')
    // 多 run 对比区块已移除
    expect(screen.queryByText('多 run 对比')).not.toBeInTheDocument()
    expect(screen.queryByTitle('四指标相对最优的平均差')).not.toBeInTheDocument()
  })

  it('case 下钻走服务端分页：默认每页 10、按 F 升序、翻页透传 page/size/sort', () => {
    vi.mocked(evalApi.useGetEvalRun).mockReturnValue(queryOf({ data: run1042 }) as never)
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(
      queryOf({ data: { items: [{ id: 1, name: '产品FAQ · 200 条' }], total: 1, page: 1, size: 100 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRuns).mockImplementation((() =>
      queryOf({ data: { items: [run1042, run1039], total: 2, page: 1, size: 100 } }) as never) as never)
    const itemCalls: Array<{ page?: number; size?: number; sort?: string }> = []
    vi.mocked(evalApi.useListEvalRunItems).mockImplementation(((_runId: number, params?: { page?: number; size?: number; sort?: string }) => {
      itemCalls.push({ ...(params ?? {}) })
      return queryOf({ data: { items: runItemRows, total: 25, page: params?.page ?? 1, size: params?.size ?? 10 } }) as never
    }) as never)

    render(
      <MemoryRouter initialEntries={['/eval/runs/1042']}>
        <Routes>
          <Route path="/eval/runs/:id" element={<AnalysisPage />} />
        </Routes>
      </MemoryRouter>,
    )

    // 默认查询参数：第 1 页 × 10 条 × F 升序（最差优先）
    expect(itemCalls[0]).toEqual({ page: 1, size: 10, sort: 'faithfulness' })
    expect(screen.getByText('case 下钻')).toBeInTheDocument()
    expect(screen.getByText('按 F 升序 · 最差优先')).toBeInTheDocument()
    expect(screen.getByText('GraphRAG 的社区摘要分几层？')).toBeInTheDocument()
    expect(screen.getByText('Milvus 集合的分区键是什么？')).toBeInTheDocument()
    // 服务端分页器：默认每页 10，翻第 2 页
    expect(screen.getByLabelText('每页行数').textContent).toContain('10')
    fireEvent.click(screen.getByRole('link', { name: '下一页' }))
    expect(itemCalls[itemCalls.length - 1]).toMatchObject({ page: 2, size: 10, sort: 'faithfulness' })
  })
})
