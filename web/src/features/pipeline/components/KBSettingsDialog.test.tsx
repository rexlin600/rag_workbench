/** KBSettingsDialog 结构配置锁定：配置首次保存（配置行存在）后，模型配置/
 * 向量索引禁用并展示锁定提示（与文档数无关）；分块设置不锁定（修改后仅
 * 对新上传文档生效）；未配置（无配置行）时全部可编辑。 */
import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { KBSettingsDialog } from '@/features/pipeline/components/KBSettingsDialog'

vi.mock('@/api/generated/pipeline/pipeline', async () => {
  const { pipelineApiMock: mock } = await import('@/features/pipeline/test-support/apiMocks')
  return mock()
})
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const queryResult = (data: unknown) => ({
  data: { data },
  isLoading: false,
  isPending: false,
  isError: false,
  error: null,
  refetch: vi.fn(),
})

const CFG = {
  name: '测试库', description: '', storage_instance_id: 1,
  model_bindings: [{ role: 'embedding', config_id: 11, dimension: 1024 }],
  parser_bindings: [],
  index: { vector_database_id: 21, distance_metric: 'COSINE', hybrid_enabled: false, parent_child_enabled: false },
  processing: { chunk_strategy_code: 'simple', chunk_params: { chunk_size: 800, chunk_overlap: 80 } },
  media: {}, graph: {},
}

const OPTS = {
  file_storages: [{ id: 1, display_name: '本地存储', is_builtin: true }],
  default_storage_instance_id: 1,
  embedding_models: [{ id: 11, model_display_name: 'bge-m3', dimension: 1024, dimensions: [], enabled: true }],
  llm_models: [],
  rerank_models: [],
  vector_databases: [{
    id: 21, vector_db_name: 'PostgreSQL', vector_db_display_name: 'PG 主库', engine_type: 'pgvector',
    allowed_metrics: ['COSINE', 'IP', 'L2'], hybrid_native: true, hybrid_metric: null, parent_child: true,
  }],
  parsing_engines: [],
  graph_stores: [],
  media_models: {},
  format_groups: [],
  chunk_strategies: ['simple'],
}

async function renderDialog(config: Record<string, unknown> | undefined) {
  const pipeline = await import('@/api/generated/pipeline/pipeline')
  // 稳定引用：dialog effect 依赖 existing.data?.data，逐渲染新建对象会无限重渲染
  const cfgResult = config === undefined ? queryResult(undefined) : queryResult(structuredClone(config))
  const optsResult = queryResult(OPTS)
  vi.mocked(pipeline.useGetKnowledgeBaseConfig).mockReturnValue(cfgResult as never)
  vi.mocked(pipeline.useListKnowledgeBaseConfigOptions).mockReturnValue(optsResult as never)

  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <KBSettingsDialog open onClose={vi.fn()} kbId={1} />
    </QueryClientProvider>,
  )
}

describe('KBSettingsDialog · 结构配置锁定（配置保存后）', () => {
  afterEach(async () => {
    const pipeline = await import('@/api/generated/pipeline/pipeline')
    vi.mocked(pipeline.useGetKnowledgeBaseConfig).mockReset()
    vi.mocked(pipeline.useListKnowledgeBaseConfigOptions).mockReset()
  })

  it('配置已保存：向量索引控件禁用并展示锁定提示；分块设置不锁', async () => {
    await renderDialog(CFG)

    // 向量索引分组：结构性配置禁用 + 锁定横幅
    fireEvent.click(screen.getByRole('button', { name: '向量索引' }))
    expect(screen.getByRole('note')).toHaveTextContent('结构性配置保存后永久锁定')
    const vectorGroup = screen.getByText('向量数据库实例 *').closest('.kb-setting-row')!
      .parentElement as HTMLElement
    for (const select of within(vectorGroup).getAllByRole('combobox')) {
      expect(select).toBeDisabled()
    }
    for (const checkbox of within(vectorGroup).getAllByRole('checkbox')) {
      expect(checkbox).toBeDisabled()
    }

    // 模型配置分组：嵌入模型/维度锁定（重排/摘要等运行时绑定不锁）
    fireEvent.click(screen.getByRole('button', { name: '模型配置' }))
    const embedSelect = within(
      screen.getByText('Embedding 嵌入模型 *').closest('.kb-setting-row')!,
    ).getByRole('combobox')
    expect(embedSelect).toBeDisabled()

    // 分块设置分组：不锁定，保持可编辑（修改后仅对新上传文档生效）
    fireEvent.click(screen.getByRole('button', { name: '分块设置' }))
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
    const chunkingSelect = within(
      screen.getByText('分块策略').closest('.kb-setting-row')!,
    ).getByRole('combobox')
    expect(chunkingSelect).toBeEnabled()
    const sizeField = screen.getByText('块大小（字符）').closest('.field') as HTMLElement
    expect(within(sizeField).getByRole('spinbutton')).toBeEnabled()
    const overlapField = screen.getByText('块重叠（字符）').closest('.field') as HTMLElement
    expect(within(overlapField).getByRole('spinbutton')).toBeEnabled()
  })

  it('未配置（无配置行）：同组控件保持可编辑，无锁定提示', async () => {
    await renderDialog(undefined)

    fireEvent.click(screen.getByRole('button', { name: '向量索引' }))
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
    const vectorGroup = screen.getByText('向量数据库实例 *').closest('.kb-setting-row')!
      .parentElement as HTMLElement
    for (const select of within(vectorGroup).getAllByRole('combobox')) {
      expect(select).toBeEnabled()
    }
  })
})
