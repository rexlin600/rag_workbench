/** AnalysisPage 渲染测试：指标卡行 + RunCompareTable（Δ最优）+ case 下钻（mock generated hooks 与 echarts）。 */
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/api/generated/eval/eval', () => ({
  useGetEvalRun: vi.fn(),
  useListEvalRuns: vi.fn(),
  useListEvalRunItems: vi.fn(),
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
  id: 1042, eval_set_id: 1, name: '基线对比-混合-0.35阈值', status: 'completed',
  total_items: 200, scored_items: 200, qa_error_rate: 0.025, citation_coverage: 0.96,
  avg_faithfulness: 0.91, avg_answer_relevancy: 0.88, avg_context_precision: 0.83, avg_context_recall: 0.79,
  avg_ragas_score: 0.85, eval_tokens_used: 3_200_000, eval_set_name: '产品FAQ · 200 条',
  retrieval_mode: 'hybrid', judge_model: 'gpt-4o-mini', created_at: '2026-10-09T06:22:00Z',
}
const run1039 = {
  ...run1042, id: 1039, name: '全量回归-TopN12', status: 'completed',
  avg_faithfulness: 0.87, avg_answer_relevancy: 0.86, avg_context_precision: 0.84, avg_context_recall: 0.71,
  avg_ragas_score: 0.82, retrieval_mode: 'vector', created_at: '2026-10-08T08:40:00Z',
}

const runItems = {
  data: {
    items: [
      { id: 1, eval_run_id: 1042, eval_set_item_id: 187, question: 'GraphRAG 的社区摘要分几层？', ground_truth: '3 层：局部 / 全局 / 桥接', status: 'completed', generated_answer: '分为 2 层…', retrieved_contexts: ['doc12#c87', 'doc12#c91'], faithfulness: 0.41, answer_relevancy: 0.6, context_precision: 0.5, context_recall: 0.33, ragas_score: 0.46, item_tokens_used: 1200 },
      { id: 2, eval_run_id: 1042, eval_set_item_id: 12, question: 'Milvus 集合的分区键是什么？', ground_truth: 'knowledge_base_id', status: 'completed', generated_answer: '按知识库 ID 分区…', retrieved_contexts: ['doc05#c12'], faithfulness: 0.47, answer_relevancy: 0.7, context_precision: 0.6, context_recall: 0.66, ragas_score: 0.6, item_tokens_used: 900 },
    ],
    total: 2,
    page: 1,
    size: 100,
  },
}

describe('AnalysisPage', () => {
  it('渲染指标卡（含引用覆盖）+ 多 run 对比表（Δ最优）+ case 下钻表', async () => {
    vi.mocked(evalApi.useGetEvalRun).mockReturnValue(queryOf({ data: run1042 }) as never)
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(
      queryOf({ data: { items: [run1042, run1039], total: 2, page: 1, size: 50 } }) as never,
    )
    vi.mocked(evalApi.useListEvalRunItems).mockReturnValue(queryOf(runItems) as never)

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
    // 多 run 对比表：Δ最优列 + run 行
    expect(screen.getByTitle('四指标相对最优的平均差')).toBeInTheDocument()
    expect(screen.getAllByText('run-1042').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('run-1039').length).toBeGreaterThanOrEqual(1)
    // case 下钻：最差 F 升序 + 问题行 + case# 列
    expect(screen.getByText('case 下钻')).toBeInTheDocument()
    expect(screen.getByText('按 F 升序')).toBeInTheDocument()
    expect(screen.getByText('#187')).toBeInTheDocument()
    expect(screen.getByText('#12')).toBeInTheDocument()
    expect(screen.getByText('GraphRAG 的社区摘要分几层？')).toBeInTheDocument()
    expect(screen.getByText('最差 20 条')).toBeInTheDocument()
  })
})
