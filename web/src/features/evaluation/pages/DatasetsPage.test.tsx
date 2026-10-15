/** DatasetsPage 渲染测试：态 1 数据集列表 + 态 2 条目管理（mock generated hooks）。 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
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
const mutationOf = (impl?: () => unknown) => ({
  mutateAsync: vi.fn(impl),
  mutate: vi.fn(),
  isPending: false,
})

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

function mockQueries() {
  vi.mocked(evalApi.useListEvalSets).mockReturnValue(queryOf(setsPage) as never)
  vi.mocked(evalApi.useListEvalSetItems).mockReturnValue(queryOf(itemsPage) as never)
}

function mockAllMutations() {
  for (const hook of [
    evalApi.useCreateEvalSetWithJson,
    evalApi.useCreateEvalSetWithFormData,
    evalApi.useDeleteEvalSet,
    evalApi.useAddEvalSetItemsWithJson,
    evalApi.useAddEvalSetItemsWithFormData,
    evalApi.useDeleteEvalSetItem,
  ]) {
    vi.mocked(hook).mockReturnValue(mutationOf() as never)
  }
}

describe('DatasetsPage', () => {
  it('态 1：渲染数据集列表（列名与行数据对齐原型）', () => {
    mockQueries()
    mockAllMutations()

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

  it('态 2（?edit=1）：系统题号只读列 + 状态筛选 + 仅保留导入题目入口', () => {
    mockQueries()
    mockAllMutations()

    renderPage('/eval/datasets?edit=1')

    expect(screen.getByRole('heading', { name: '题目管理' })).toBeInTheDocument()
    expect(screen.getByText('GraphRAG 的社区摘要分几层？')).toBeInTheDocument()

    // 题号列：系统生成 #id，不再展示外部题号（导入文件 external_id 不外显）
    expect(screen.getByRole('columnheader', { name: '题号' })).toBeInTheDocument()
    expect(screen.getByText('#11')).toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: '外部题号' })).not.toBeInTheDocument()
    expect(screen.queryByText('EXT-0037')).not.toBeInTheDocument()

    // 列表查询默认带 status=all
    expect(evalApi.useListEvalSetItems).toHaveBeenLastCalledWith(
      1,
      { page: 1, size: 20, status: 'all' },
      expect.objectContaining({ query: { enabled: true } }),
    )

    // 状态筛选（有效 / 无效）
    expect(screen.getByRole('combobox', { name: '题目状态筛选' })).toBeInTheDocument()

    // 旧入口移除：AI 抽取生成 / 粘贴导入 / 新增题目；仅保留导入题目
    expect(screen.queryByText('AI 抽取生成')).not.toBeInTheDocument()
    expect(screen.queryByText('粘贴导入')).not.toBeInTheDocument()
    expect(screen.queryByText('新增题目')).not.toBeInTheDocument()
    expect(screen.getByText('导入题目')).toBeInTheDocument()

    // 无效题目标记徽章 + 恢复操作
    expect(screen.getAllByText('无效').length).toBeGreaterThan(0)
    expect(screen.getByText('恢复')).toBeInTheDocument()
    // 副行「共 N 题」与分页总数（数字在 .num span 中）
    expect(screen.getAllByText('200').length).toBeGreaterThanOrEqual(1)
  })

  it('态 2：问题/参考答案两行截断，hover 经 title 展示全文', () => {
    mockQueries()
    mockAllMutations()

    renderPage('/eval/datasets?edit=1')

    const q = screen.getByTitle('GraphRAG 的社区摘要分几层？')
    expect(q).toHaveClass('line-clamp-2')
    expect(screen.getByTitle('3 层：局部、全局、桥接')).toHaveClass('line-clamp-2')
  })

  it('态 2：导入题目以弹窗打开（中间上传组件，左下模板 / 右下取消 + 上传并导入）', async () => {
    mockQueries()
    mockAllMutations()

    renderPage('/eval/datasets?edit=1')

    fireEvent.click(screen.getByRole('button', { name: '导入题目' }))

    // 统一上传组件 + 底部按钮布局
    expect(await screen.findByRole('button', { name: '点击选择或拖拽文件到此处' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '下载模板' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '取消' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '上传并导入' })).toBeDisabled()
    // 内联导入面板已移除
    expect(screen.queryByText('批量导入题目')).not.toBeInTheDocument()
  })

  it('编辑弹窗：元数据默认折叠为字段摘要，展开后显示 JSON 编辑器', async () => {
    mockQueries()
    mockAllMutations()

    renderPage('/eval/datasets?edit=1')

    fireEvent.click(screen.getAllByRole('button', { name: '编辑' })[0])
    expect(await screen.findByText('编辑题目 #11')).toBeInTheDocument()

    // 问题 / 参考答案已回填
    expect(screen.getByRole('textbox', { name: /问题/ })).toHaveValue('GraphRAG 的社区摘要分几层？')
    expect(screen.getByRole('textbox', { name: /参考答案/ })).toHaveValue('3 层：局部、全局、桥接')

    // 元数据默认折叠（#11 无 raw_extra）：编辑器隐藏，摘要提示展开
    expect(screen.queryByRole('textbox', { name: /元数据/ })).not.toBeInTheDocument()
    expect(screen.getByText(/展开后可编辑/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /元数据（raw_extra · JSON）/ }))
    expect(screen.getByRole('textbox', { name: /元数据/ })).toBeInTheDocument()
  })

  it('态 2：点击「无效」先弹二次确认，确认后才执行 delete + re-add', async () => {
    mockQueries()
    mockAllMutations()
    const delMutation = mutationOf(() => Promise.resolve(undefined))
    const addMutation = mutationOf(() => Promise.resolve({ data: { added: 1 } }))
    vi.mocked(evalApi.useDeleteEvalSetItem).mockReturnValue(delMutation as never)
    vi.mocked(evalApi.useAddEvalSetItemsWithJson).mockReturnValue(addMutation as never)

    renderPage('/eval/datasets?edit=1')

    // 有效题行（#11）的「无效」操作按钮（无效行显示的是「恢复」）
    fireEvent.click(screen.getByRole('button', { name: '无效' }))

    // 二次确认弹窗出现，且尚未发生任何写操作
    expect(await screen.findByText(/标记为无效，运行评测时跳过该题/)).toBeInTheDocument()
    expect(delMutation.mutateAsync).not.toHaveBeenCalled()
    expect(addMutation.mutateAsync).not.toHaveBeenCalled()

    // 确认 → delete + re-add（raw_extra.invalid = true，保留导入的 external_id）
    fireEvent.click(screen.getByRole('button', { name: '标记无效' }))
    await waitFor(() => expect(addMutation.mutateAsync).toHaveBeenCalledTimes(1))
    expect(delMutation.mutateAsync).toHaveBeenCalledWith({ setId: 1, itemId: 11 })
    expect(addMutation.mutateAsync).toHaveBeenCalledWith({
      setId: 1,
      data: {
        items: [
          expect.objectContaining({
            question: 'GraphRAG 的社区摘要分几层？',
            ground_truth: '3 层：局部、全局、桥接',
            external_id: 'EXT-0037',
            raw_extra: { invalid: true },
          }),
        ],
      },
    })
  })

  it('态 2：点击「删除」需二次确认后才执行删除', async () => {
    mockQueries()
    mockAllMutations()
    const delMutation = mutationOf(() => Promise.resolve(undefined))
    vi.mocked(evalApi.useDeleteEvalSetItem).mockReturnValue(delMutation as never)

    renderPage('/eval/datasets?edit=1')

    // 第一行（#11）的删除操作
    fireEvent.click(screen.getAllByRole('button', { name: '删除' })[0])

    expect(await screen.findByText(/该操作不可撤销/)).toBeInTheDocument()
    expect(delMutation.mutateAsync).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: '确认删除' }))
    await waitFor(() => expect(delMutation.mutateAsync).toHaveBeenCalledWith({ setId: 1, itemId: 11 }))
  })
})
