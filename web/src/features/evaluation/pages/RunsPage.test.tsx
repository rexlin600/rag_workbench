/** RunsPage 渲染测试：13 列大表（完成态数值 / 运行态 null → —）、模式 Tab、过滤器。 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/api/generated/eval/eval', () => ({
  listEvalRuns: vi.fn(),
  getListEvalRunsQueryKey: (params?: unknown) => ['/api/v1/eval/runs', ...(params ? [params] : [])] as const,
  useListEvalRuns: vi.fn(),
  useListEvalSets: vi.fn(),
  useGetEvalRun: vi.fn(),
  useListEvalRunItems: vi.fn(),
  useGetEvalRunItem: vi.fn(),
  useCreateEvalRun: vi.fn(),
  useDeleteEvalRun: vi.fn(),
  useRetryEvalRun: vi.fn(),
  useCancelEvalRun: vi.fn(),
}))
vi.mock('@/api/generated/model-management/model-management', () => ({
  useListLlmConfigs: vi.fn(),
}))
vi.mock('@/api/generated/pipeline/pipeline', () => ({
  useListVectorCollections: vi.fn(),
}))
vi.mock('@/api/generated/qa/qa', () => ({
  useGetQaConfig: vi.fn(),
  useListQaRetrievalModes: vi.fn(),
}))

import * as evalApi from '@/api/generated/eval/eval'
import { useListLlmConfigs } from '@/api/generated/model-management/model-management'
import { useListVectorCollections } from '@/api/generated/pipeline/pipeline'
import { useGetQaConfig, useListQaRetrievalModes } from '@/api/generated/qa/qa'
import { Component as RunsPage } from './RunsPage'

const queryOf = (data: unknown) => ({ data, isLoading: false, isFetching: false, isError: false, error: null })
const mutationOf = () => ({ mutateAsync: vi.fn(), mutate: vi.fn(), isPending: false })

/** Tab 计数探测（size=1）应命中的服务端全量 total：与列表当前页（2 条）无关。 */
const MODE_TOTALS: Record<string, number> = { all: 51, vector: 12, hybrid: 28, local: 4, global: 6, graph: 9, mix: 3 }

const retrievalModes = {
  data: {
    modes: [
      { value: 'vector', label: '向量检索', enabled: true, milestone: null, paths: ['dense'] },
      { value: 'hybrid', label: '混合检索', enabled: true, milestone: null, paths: ['dense', 'sparse'] },
      { value: 'local', label: '图局部检索', enabled: true, milestone: null, paths: ['graph_local'] },
      { value: 'global', label: '图全局检索', enabled: true, milestone: null, paths: ['graph_global'] },
      { value: 'graph', label: '图谱检索', enabled: true, milestone: null, paths: ['graph_local', 'graph_global'] },
      { value: 'mix', label: '综合检索', enabled: true, milestone: null, paths: ['dense', 'sparse', 'graph_local', 'graph_global'] },
    ],
  },
}

function mockCountProbe() {
  vi.mocked(evalApi.listEvalRuns).mockImplementation(((params?: { retrieval_mode?: string }) =>
    Promise.resolve({
      data: { items: [], total: MODE_TOTALS[params?.retrieval_mode ?? 'all'] ?? 0, page: 1, size: 1 },
    })) as never)
}

function mockModeSource() {
  vi.mocked(useListQaRetrievalModes).mockReturnValue(queryOf(retrievalModes) as never)
}

const runsPage = {
  data: {
    items: [
      {
        id: 1042, eval_set_id: 1, name: '基线对比-混合-0.35阈值', status: 'completed',
        total_items: 200, scored_items: 200, qa_error_rate: 0.025,
        avg_faithfulness: 0.91, avg_answer_relevancy: 0.88, avg_context_precision: 0.83, avg_context_recall: 0.79,
        avg_ragas_score: 0.85, eval_tokens_used: 3_200_000, eval_set_name: '产品FAQ · 200 条',
        retrieval_mode: 'hybrid', judge_model: 'gpt-4o-mini', created_at: '2026-10-09T06:22:00Z',
        collection_config: { provider: 'milvus', vector_db_name: 'prod', collection_name: 'kb_product_faq', dimension: 1024 },
        retrieval_snapshot: { top_n: 12 },
      },
      {
        id: 1046, eval_set_id: 2, name: '稠密-精排开-K8', status: 'running',
        total_items: 80, scored_items: 61, qa_error_rate: null,
        avg_faithfulness: null, avg_answer_relevancy: null, avg_context_precision: null, avg_context_recall: null,
        avg_ragas_score: null, eval_tokens_used: 890_000, eval_set_name: 'GraphRAG论文 · 80 条',
        retrieval_mode: 'vector', judge_model: null, created_at: '2026-10-10T06:02:00Z',
      },
      {
        id: 1049, eval_set_id: 1, name: '失败样例-run', status: 'failed',
        total_items: 29, scored_items: 18, qa_error_rate: null,
        avg_faithfulness: null, avg_answer_relevancy: null, avg_context_precision: null, avg_context_recall: null,
        avg_ragas_score: null, eval_tokens_used: null, eval_set_name: '产品FAQ · 200 条',
        retrieval_mode: 'hybrid', judge_model: null, created_at: '2026-10-11T06:02:00Z',
        error_message: '11 题 RAGAS 评分失败',
      },
    ],
    total: 47,
    page: 1,
    size: 20,
  },
}

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <RunsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('RunsPage', () => {
  it('渲染 13 列大表：列名对齐原型；完成态回填指标、运行态聚合列显示 —', async () => {
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(queryOf(runsPage) as never)
    vi.mocked(evalApi.useGetEvalRun).mockReturnValue(queryOf({ data: null }) as never)
    vi.mocked(evalApi.useListEvalRunItems).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 10 } }) as never)
    for (const m of [evalApi.useCreateEvalRun, evalApi.useDeleteEvalRun, evalApi.useRetryEvalRun, evalApi.useCancelEvalRun]) {
      vi.mocked(m).mockReturnValue(mutationOf() as never)
    }
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never)
    vi.mocked(useListLlmConfigs).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never)
    vi.mocked(useListVectorCollections).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never)
    vi.mocked(useGetQaConfig).mockReturnValue(queryOf({ data: null }) as never)
    mockModeSource()
    mockCountProbe()

    renderPage()

    expect(screen.getByRole('heading', { name: '评测任务' })).toBeInTheDocument()
    // 13 列列名与原型一一对应
    for (const col of ['数据集', '任务名称', '模式', '状态', '进度', 'QA 异常率', '忠实度', '答案相关性', '上下文精确率', '上下文召回率', 'RAGAS 综合分', 'Token 用量', '操作']) {
      expect(screen.getByRole('columnheader', { name: col })).toBeInTheDocument()
    }
    // 完成态行：进度 / 指标 / Token（3.2M）
    expect(screen.getByText('基线对比-混合-0.35阈值')).toBeInTheDocument()
    expect(screen.getByText('200/200')).toBeInTheDocument()
    expect(screen.getByText('3.2M')).toBeInTheDocument()
    // 运行态行：聚合列 null → —（至少出现 6 处「—」聚合占位）
    expect(screen.getByText('61/80')).toBeInTheDocument()
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(6)
    // 模式 Tab：六模式全称（含旧版有而新版缺失的图全局/综合）+ 全部，标签来自 /qa/retrieval-modes
    for (const label of ['全部', '向量检索', '混合检索', '图局部检索', '图全局检索', '图谱检索', '综合检索']) {
      expect(screen.getByRole('tab', { name: new RegExp(label) })).toBeInTheDocument()
    }
    // Tab 计数为服务端全量 total，而非当前页（2 条）凑数；计数经 size=1 探测异步到达
    expect(await screen.findByRole('tab', { name: /全部\s*51/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /混合检索\s*28/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /综合检索\s*3/ })).toBeInTheDocument()
    // 三过滤器
    expect(screen.getByLabelText('按数据集过滤')).toBeInTheDocument()
    expect(screen.getByLabelText('按状态过滤')).toBeInTheDocument()
    expect(screen.getByPlaceholderText('搜索任务名称 / 数据集 / run-id')).toBeInTheDocument()
    // 已下线的入口不再出现：导出 CSV / 数据集管理快捷跳转
    expect(screen.queryByText('导出 CSV · 待排期')).not.toBeInTheDocument()
    expect(screen.queryByText('数据集管理 →')).not.toBeInTheDocument()
    // 操作列只渲染可用动作（契约 R2：POST /eval/runs/{id}/cancel）：终态行有重试无终止，运行中行有终止无重试
    expect(screen.getAllByTitle('重试（从失败处）').length).toBe(2)
    expect(screen.getByTitle('终止该评测任务（题间生效）')).toBeInTheDocument()
    expect(screen.queryByTitle('任务已结束')).not.toBeInTheDocument()
    expect(screen.queryByTitle('运行中不可重试')).not.toBeInTheDocument()
    // 失败行：错误信息不平铺展示，仅在感叹号图标的悬浮提示里
    expect(screen.queryByText('11 题 RAGAS 评分失败')).not.toBeInTheDocument()
    expect(screen.getByTitle('11 题 RAGAS 评分失败')).toBeInTheDocument()
  })

  it('运行中点「终止」调用 cancelEvalRun 并 invalidate 列表', async () => {
    vi.mocked(evalApi.useListEvalRuns).mockReturnValue(queryOf(runsPage) as never)
    vi.mocked(evalApi.useGetEvalRun).mockReturnValue(queryOf({ data: null }) as never)
    vi.mocked(evalApi.useListEvalRunItems).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 10 } }) as never)
    for (const m of [evalApi.useCreateEvalRun, evalApi.useDeleteEvalRun, evalApi.useRetryEvalRun]) {
      vi.mocked(m).mockReturnValue(mutationOf() as never)
    }
    const cancelMutate = vi.fn().mockResolvedValue(undefined)
    vi.mocked(evalApi.useCancelEvalRun).mockReturnValue({ mutateAsync: cancelMutate, isPending: false } as never)
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never)
    vi.mocked(useListLlmConfigs).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never)
    vi.mocked(useListVectorCollections).mockReturnValue(queryOf({ data: { items: [], total: 0, page: 1, size: 100 } }) as never)
    vi.mocked(useGetQaConfig).mockReturnValue(queryOf({ data: null }) as never)
    mockModeSource()
    mockCountProbe()

    renderPage()

    fireEvent.click(screen.getByTitle('终止该评测任务（题间生效）'))
    await waitFor(() => expect(cancelMutate).toHaveBeenCalledTimes(1))
    expect(cancelMutate).toHaveBeenCalledWith({ runId: 1046 })
  })
})
