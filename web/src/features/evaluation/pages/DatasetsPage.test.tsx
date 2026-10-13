/** DatasetsPage 渲染测试：态 1 数据集列表 + 态 2 条目管理（mock generated hooks）。 */
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/api/generated/eval/eval', () => ({
  downloadEvalSetTemplate: vi.fn(),
  useListEvalSets: vi.fn(),
  useListEvalSetItems: vi.fn(),
  useCreateEvalSetWithJson: vi.fn(),
  useCreateEvalSetWithFormData: vi.fn(),
  useDeleteEvalSet: vi.fn(),
  useAddEvalSetItemsWithJson: vi.fn(),
  useAddEvalSetItemsWithFormData: vi.fn(),
  useDeleteEvalSetItem: vi.fn(),
}))

import * as evalApi from '@/api/generated/eval/eval'
import { Component as DatasetsPage } from './DatasetsPage'

const queryOf = (data: unknown) => ({ data, isLoading: false, isFetching: false, isError: false, error: null })
const mutationOf = () => ({ mutateAsync: vi.fn(), mutate: vi.fn(), isPending: false })

const setsPage = {
  data: {
    items: [
      { id: 1, name: '产品FAQ问答对', description: '从产品手册与 FAQ 页抽取', item_count: 200, created_at: '2026-09-12T06:00:00Z' },
      { id: 2, name: 'GraphRAG论文题集', description: '基于 GraphRAG 论文正文生成', item_count: 80, created_at: '2026-09-20T06:00:00Z' },
    ],
    total: 2,
    page: 1,
    size: 20,
  },
}

const itemsPage = {
  data: {
    items: [
      { id: 11, eval_set_id: 1, question: 'GraphRAG 的社区摘要分几层？', ground_truth: '3 层：局部、全局、桥接', external_id: 'EXT-0037', raw_extra: null, created_at: null },
      { id: 12, eval_set_id: 1, question: '旧版控制台在哪里配置知识库？', ground_truth: '设置 → 知识管理（已下线）', external_id: 'EXT-0023', raw_extra: { invalid: true }, created_at: null },
    ],
    total: 200,
    page: 1,
    size: 20,
  },
}

function renderPage(initialEntry = '/eval/datasets') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <DatasetsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('DatasetsPage', () => {
  it('态 1：渲染数据集列表（列名与行数据对齐原型）', () => {
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(queryOf(setsPage) as never)
    vi.mocked(evalApi.useListEvalSetItems).mockReturnValue(queryOf(itemsPage) as never)
    for (const m of [evalApi.useCreateEvalSetWithJson, evalApi.useCreateEvalSetWithFormData, evalApi.useDeleteEvalSet, evalApi.useAddEvalSetItemsWithJson, evalApi.useAddEvalSetItemsWithFormData, evalApi.useDeleteEvalSetItem]) {
      vi.mocked(m).mockReturnValue(mutationOf() as never)
    }

    renderPage()

    expect(screen.getByRole('heading', { name: '数据集' })).toBeInTheDocument()
    for (const col of ['数据集', '题目数', '描述', '创建时间', '操作']) {
      expect(screen.getByRole('columnheader', { name: col })).toBeInTheDocument()
    }
    expect(screen.getByText('产品FAQ问答对')).toBeInTheDocument()
    expect(screen.getByText('GraphRAG论文题集')).toBeInTheDocument()
    expect(screen.getByText('200')).toBeInTheDocument()
    expect(screen.getByText('新建数据集')).toBeInTheDocument()
    expect(screen.getByText('上传创建')).toBeInTheDocument()
    expect(screen.getByText('管理及导入 RAG 系统的离线黄金测试集，用作后续模型效果自动化评估')).toBeInTheDocument()
  })

  it('态 2（?edit=1）：渲染条目管理（外部题号 / 问题 / 参考答案 + 无效标记 + 批量导入入口）', () => {
    vi.mocked(evalApi.useListEvalSets).mockReturnValue(queryOf(setsPage) as never)
    vi.mocked(evalApi.useListEvalSetItems).mockReturnValue(queryOf(itemsPage) as never)

    renderPage('/eval/datasets?edit=1')

    expect(screen.getByRole('heading', { name: '题目管理' })).toBeInTheDocument()
    expect(screen.getByText('GraphRAG 的社区摘要分几层？')).toBeInTheDocument()
    expect(screen.getByText('EXT-0037')).toBeInTheDocument()
    expect(screen.getByText('无效题目在运行评测时跳过')).toBeInTheDocument()
    // 无效题目标记徽章 + 恢复操作
    expect(screen.getAllByText('无效').length).toBeGreaterThan(0)
    expect(screen.getByText('批量导入')).toBeInTheDocument()
    expect(screen.getByText('粘贴导入')).toBeInTheDocument()
    // 副行「共 N 题」与分页总数（数字在 .num span 中）
    expect(screen.getAllByText('200').length).toBeGreaterThanOrEqual(1)
  })
})
