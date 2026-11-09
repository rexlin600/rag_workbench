/**
 * 知识库设置侧栏。
 *
 * 左侧固定分组导航（基础 / 索引与解析 / 存储），右侧呈现当前分组配置；
 * 轻量创建后的资源配置走 PUT /{id}/config——首次保存建立索引合同，此后
 * 结构性配置（嵌入模型/向量维度/向量库/度量等）前后端双向锁定：
 * 前端禁用控件，服务端 409 config_locked 兜底；变更唯一出路是删除知识库
 * 后重建。分块设置不锁定——修改后仅对新上传文档生效，已入库文档沿用
 * 入库时的切块快照；解析/媒体/图谱等运行时配置可随时调整。
 * 下拉选项只列出 config-options 返回的已启用资源；度量随向量实例收窄。
 */
import { useEffect, useState } from 'react'
import {
  AudioLines, Boxes, Database, FileSearch, Image, Info, Lock, Network, Scissors, Sparkles, TriangleAlert, type LucideIcon,
} from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useGetKnowledgeBaseConfig,
  useListKnowledgeBaseConfigOptions,
  useUpdateKnowledgeBaseConfig,
} from '@/api/generated/pipeline/pipeline'
import { apiErrorMessage } from '@/lib/apiError'
import { refreshKb } from '@/lib/kbCache'
import {
  Sheet,
  SheetContent,
  SheetTitle,
} from '@/components/ui/sheet'
import { Settings2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { CHUNK_STRATEGY_LABEL as CHUNK_LABEL, metricDisplay } from '@/lib/terms'

type Options = {
  file_storages?: Array<{ id: number; display_name: string; is_builtin?: boolean }>
  default_storage_instance_id?: number | null
  embedding_models?: Array<{ id: number; model_display_name: string; dimension?: number | null; dimensions?: number[]; enabled?: boolean }>
  llm_models?: Array<{ id: number; model_display_name: string }>
  rerank_models?: Array<{ id: number; model_display_name: string }>
  vector_databases?: Array<{ id: number; vector_db_name: string; vector_db_display_name?: string; engine_type?: string; allowed_metrics?: string[]; hybrid_native?: boolean; hybrid_metric?: string | null; parent_child?: boolean }>
  parsing_engines?: Array<{ id: number; display_name: string; supported_formats?: unknown[]; is_builtin?: boolean }>
  graph_stores?: Array<{ id: number; name: string }>
  media_models?: { vision?: Array<{ id: number; model_display_name: string }>; asr?: Array<{ id: number; model_display_name: string }> }
  format_groups?: string[]
  chunk_strategies?: string[]
}

type FormatGroup = 'pdf' | 'word' | 'presentation' | 'spreadsheet' | 'markdown_text' | 'structured'
type BindingRole = 'embedding' | 'reranker' | 'summary' | 'metadata' | 'question_generation' | 'graph_extract'

type Config = {
  name: string
  description: string
  storage_instance_id: number
  model_bindings: Array<{ role: BindingRole; config_id: number; dimension?: number | null }>
  parser_bindings: Array<{ format_group: FormatGroup; parsing_engine_id?: number | null }>
  index: { vector_database_id: number; distance_metric: string; hybrid_enabled?: boolean; parent_child_enabled?: boolean }
  processing: { chunk_strategy_code: string; chunk_params: Record<string, unknown> }
  media: {
    image_enabled?: boolean; vision_model_id?: number | null; image_description_language?: string
    image_parse_instruction?: string | null; image_extract_text?: boolean; image_extract_table?: boolean
    audio_enabled?: boolean; asr_model_id?: number | null
  }
  graph: { enabled?: boolean; graph_store_id?: number | null; graph_extract_llm_config_id?: number | null }
}

const FORMAT_GROUP_LABEL: Record<string, string> = {
  pdf: 'PDF 文档', word: 'Word 文档', presentation: '演示文稿',
  spreadsheet: '表格与 CSV', markdown_text: 'Markdown 与文本', structured: '结构化文件',
}
const GROUPS: Array<{ section: string; items: Array<{ key: string; label: string; icon: LucideIcon }> }> = [
  { section: '基础', items: [
    { key: 'basic', label: '基本信息', icon: Info }, { key: 'models', label: '模型配置', icon: Sparkles }, { key: 'vector', label: '向量索引', icon: Database },
  ] },
  { section: '索引与解析', items: [
    { key: 'parser', label: '解析引擎', icon: FileSearch }, { key: 'chunking', label: '分块设置', icon: Scissors },
    { key: 'image', label: '图像处理', icon: Image }, { key: 'audio', label: '音频处理', icon: AudioLines },
    { key: 'graph', label: '知识图谱', icon: Network },
  ] },
  { section: '存储', items: [{ key: 'storage', label: '文件存储', icon: Boxes }] },
]

const DEFAULT_CONFIG: Config = {
  name: '', description: '', storage_instance_id: 0,
  model_bindings: [], parser_bindings: [],
  index: { vector_database_id: 0, distance_metric: 'COSINE' },
  processing: { chunk_strategy_code: 'simple', chunk_params: {} },
  media: {}, graph: {},
}

/** 配置首次保存后锁定（不可修改）的结构性配置分组；分块设置不锁定（仅对新文档生效）。 */
const LOCKED_GROUPS = ['models', 'vector']

/**
 * config-options 的 supported_formats 在旧实例中可能是格式组、扩展名，或
 * { extension/extensions } 对象。创建页只做展示过滤，最终可用性仍由后端校验。
 */
function supportsFormat(formats: unknown[] | undefined, formatGroup: string): boolean {
  if (!formats?.length) return true
  const extensions: Record<string, string[]> = {
    pdf: ['pdf'],
    word: ['doc', 'docx'],
    presentation: ['ppt', 'pptx'],
    spreadsheet: ['xls', 'xlsx', 'csv'],
    markdown_text: ['md', 'markdown', 'txt'],
    structured: ['json', 'jsonl', 'xml', 'yaml', 'yml'],
  }
  const normalize = (value: unknown) => String(value ?? '').trim().replace(/^\./, '').toLowerCase()
  const candidates = new Set([formatGroup, ...(extensions[formatGroup] ?? [])])
  return formats.some((item) => {
    if (typeof item === 'string') return candidates.has(normalize(item))
    if (!item || typeof item !== 'object') return false
    const record = item as { format_group?: unknown; extension?: unknown; extensions?: unknown }
    if (candidates.has(normalize(record.format_group)) || candidates.has(normalize(record.extension))) return true
    return Array.isArray(record.extensions) && record.extensions.some((value) => candidates.has(normalize(value)))
  })
}

export function KBSettingsDialog({
  open, onClose, kbId,
}: { open: boolean; onClose: () => void; kbId: number }) {
  const queryClient = useQueryClient()
  const options = useListKnowledgeBaseConfigOptions()
  const opts: Options = (options.data?.data ?? {}) as Options
  const existing = useGetKnowledgeBaseConfig(kbId, { query: { enabled: open } })
  // 锁定信号：配置行已存在（即首次保存已完成，与文档数无关；与后端 save()
  // 锁门槛同口径）。加载中视为未锁定，保存时由服务端 409 兜底
  const structuralLocked = !!existing.data?.data
  const update = useUpdateKnowledgeBaseConfig()

  const [group, setGroup] = useState('basic')
  const [cfg, setCfg] = useState<Config>(DEFAULT_CONFIG)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setGroup('basic')
    if (existing.data?.data) {
      const d = existing.data.data as Record<string, unknown>
      setCfg({
        name: String(d.name ?? ''),
        description: String(d.description ?? ''),
        storage_instance_id: Number(d.storage_instance_id ?? opts.default_storage_instance_id ?? 0),
        model_bindings: (d.model_bindings as Config['model_bindings']) ?? [],
        parser_bindings: (d.parser_bindings as Config['parser_bindings']) ?? [],
        index: (d.index as Config['index']) ?? { vector_database_id: 0, distance_metric: 'COSINE' },
        processing: (d.processing as Config['processing']) ?? { chunk_strategy_code: 'simple', chunk_params: {} },
        media: (d.media as Config['media']) ?? {},
        graph: (d.graph as Config['graph']) ?? {},
      })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, existing.data?.data])

  const bindingOf = (role: BindingRole) => cfg.model_bindings.find((b) => b.role === role)
  const setBinding = (role: BindingRole, configId: number | null, dimension?: number | null) => {
    setCfg((c) => ({
      ...c,
      model_bindings: [
        ...c.model_bindings.filter((b) => b.role !== role),
        ...(configId != null
          ? [{
              role,
              config_id: configId,
              // 维度仅对 embedding 有意义；切换模型时由调用方传入重置后的档位
              ...(role === 'embedding' ? { dimension: dimension ?? null } : {}),
            } as { role: BindingRole; config_id: number; dimension?: number | null }]
          : []),
      ],
      graph: role === 'graph_extract'
        ? { ...c.graph, graph_extract_llm_config_id: configId }
        : c.graph,
    }))
  }
  const setParser = (group_: FormatGroup, engineId: number | null) => {
    setCfg((c) => ({
      ...c,
      parser_bindings: [
        ...c.parser_bindings.filter((b) => b.format_group !== group_),
        ...(engineId != null ? [{ format_group: group_, parsing_engine_id: engineId } as { format_group: FormatGroup; parsing_engine_id: number }] : []),
      ],
    }))
  }
  const vectorDb = opts.vector_databases?.find((v) => v.id === cfg.index.vector_database_id)
  const allowedMetrics = vectorDb?.allowed_metrics ?? ['COSINE', 'IP', 'L2']
  // 距离度量统一展示（terms.ts metricDisplay）：大写代码 + 中文 + 引擎原生别名；
  // DashVector 的 dotproduct（即 IP）为唯一支持稀疏检索的度量
  const metricHelp = !vectorDb
    ? '选择实例后按引擎能力展示'
    : vectorDb.engine_type === 'dashvector'
      ? 'DashVector 原生度量：COSINE / dotproduct（=IP，唯一支持稀疏检索）/ euclidean（=L2）'
      : vectorDb.engine_type === 'milvus'
        ? 'Milvus 原生支持 COSINE / IP / L2 三种度量；勾选混合检索后走 BM25 + 向量 RRF'
        : vectorDb.engine_type === 'pgvector'
          ? 'pgvector 支持 COSINE（余弦）/ IP（内积 <#>）/ L2（欧氏 <->）；混合检索需实例声明 native'
          : `${vectorDb.vector_db_display_name || vectorDb.vector_db_name} 支持的度量已随实例收窄`
  // 嵌入维度档位：后端下发的 dimensions 为降序多档列表；单档模型无可选项
  const embeddingModel = opts.embedding_models?.find((m) => m.id === bindingOf('embedding')?.config_id)
  const embeddingDimChoices = embeddingModel?.dimensions ?? []
  const embeddingDimension = bindingOf('embedding')?.dimension ?? embeddingModel?.dimension ?? null

  const save = async () => {
    if (!cfg.name.trim()) return toast.error('请填写知识库名称')
    if (!cfg.storage_instance_id) return toast.error('请选择文件存储实例')
    if (!bindingOf('embedding')) return toast.error('RAG 知识库必须绑定嵌入模型（模型配置分组）')
    if (!cfg.index.vector_database_id) return toast.error('请选择向量数据库实例（向量存储分组）')
    if (cfg.media.image_enabled && !cfg.media.vision_model_id) return toast.error('启用图像处理后，请绑定视觉模型')
    if (cfg.media.audio_enabled && !cfg.media.asr_model_id) return toast.error('启用音频处理后，请绑定 ASR 模型')
    if (cfg.graph.enabled && !cfg.graph.graph_store_id) return toast.error('启用知识图谱后，请绑定图数据库实例')
    if (cfg.graph.enabled && !bindingOf('graph_extract')) return toast.error('启用知识图谱后，请绑定图谱抽取 LLM')
    setSaving(true)
    try {
      const payload = { ...cfg, name: cfg.name.trim(), description: cfg.description.trim() || null }
      await update.mutateAsync({ kbId, data: payload })
      // 失效本库明细族（明细/配置/attempts 等）+ 列表 + config-options，
      // 否则重开设置或回到工作台仍展示保存前的旧配置
      await refreshKb(queryClient, kbId)
      onClose()
    } catch (err) {
      const msg = apiErrorMessage(err) || '保存失败'
      const detail = (err as { response?: { data?: { detail?: Record<string, unknown> } } })?.response?.data?.detail
      if (detail && Array.isArray(detail.errors)) {
        const first = detail.errors[0] as { field?: string; message?: string }
        toast.error(`${first.field ?? '配置错误'}：${first.message ?? msg}`, { duration: 6000 })
      } else if (detail && detail.config_locked) {
        toast.error(`结构性配置已锁定不可修改（涉及：${((detail.changed_fields as string[]) ?? []).join('、')}）；如需变更请删除知识库后重建`, { duration: 8000 })
      } else {
        toast.error(msg)
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="管理知识库配置"
        className="flex w-[min(880px,94vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(880px,94vw)]"
      >
        {/* 抽屉头部 */}
        <div className="drawer-h flex-row items-center gap-2.5 pr-12">
          <div className="w-8 h-8 rounded-lg bg-primary/10 text-primary flex items-center justify-center shrink-0">
            <Settings2 className="w-4 h-4" />
          </div>
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] font-semibold text-foreground leading-snug">管理知识库配置</SheetTitle>
            <p className="text-xs text-muted-fg mt-0.5">
              结构性配置（嵌入模型/向量库）保存后锁定不可修改；分块/解析/媒体/图谱等保存即生效，仅对新上传文档生效。
            </p>
          </div>
          <span className="badge muted hidden sm:inline-flex">首次保存建立索引合同，此后锁定不可变</span>
        </div>

        {/* 对话框主体：左侧分类 + 右侧表单 */}
        <div className="flex-1 min-h-0 grid grid-cols-[190px_1fr] divide-x divide-border overflow-hidden">
          <nav className="p-3 bg-secondary/20 overflow-y-auto flex flex-col gap-3" aria-label="知识库设置分区">
            {GROUPS.map((sec) => (
              <div key={sec.section}>
                <div className="px-2 py-1 text-[11px] font-semibold text-muted-fg uppercase tracking-wider">
                  {sec.section}
                </div>
                <div className="space-y-0.5 mt-0.5">
                  {sec.items.map((it) => (
                    <button
                      key={it.key}
                      type="button"
                      className={cn(
                        'flex items-center gap-2.5 w-full px-2.5 py-2 text-xs font-medium rounded-md transition-colors text-left border-0 cursor-pointer',
                        group === it.key
                          ? 'bg-primary/10 text-primary font-semibold'
                          : 'bg-transparent text-foreground/80 hover:bg-secondary/60 hover:text-foreground'
                      )}
                      onClick={() => setGroup(it.key)}
                    >
                      <it.icon className="w-4 h-4 shrink-0" aria-hidden="true" />
                      <span className="truncate">{it.label}</span>
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </nav>

          <div className="p-6 overflow-y-auto space-y-4">
            <div className="pb-3 border-b border-border">
              <h3 className="text-sm font-semibold text-foreground">
                {GROUPS.flatMap((section) => section.items).find((item) => item.key === group)?.label}
              </h3>
              <p className="text-xs text-muted-fg mt-1">
                {structuralLocked && LOCKED_GROUPS.includes(group)
                  ? '配置保存后本分组的结构性配置已锁定；如需变更请删除知识库后重建。'
                  : group === 'chunking'
                    ? '分块设置可随时调整；修改后仅对新上传文档生效，已入库文档沿用入库时的切块快照。'
                    : '首次保存后本分组的结构性配置将永久锁定；分块、解析、媒体、图谱等运行时配置可随时调整。'}
              </p>
            </div>
            {structuralLocked && LOCKED_GROUPS.includes(group) ? (
              <div
                className="kb-locked-banner"
                role="note"
                style={{
                  display: 'flex', alignItems: 'center', gap: 8, padding: '8px 12px',
                  borderRadius: 8, fontSize: 12.5, color: 'var(--muted-foreground, #6b7280)',
                  background: 'var(--muted, rgba(0,0,0,0.04))', border: '1px dashed var(--border, #d4d4d8)',
                }}
              >
                <Lock className="ic ic-xs" style={{ flexShrink: 0 }} aria-hidden="true" />
                <span>结构性配置保存后永久锁定（嵌入模型 / 向量维度 / 向量库 / 度量）；分块设置不锁定，修改后仅对新上传文档生效。如需变更结构性配置请删除知识库后重建。</span>
              </div>
            ) : null}
          {group === 'basic' ? (
            <>
              <div className="field"><span className="label">知识库名称 *</span>
                <input className="input" value={cfg.name} onChange={(e) => setCfg({ ...cfg, name: e.target.value })} /></div>
              <div className="field"><span className="label">描述</span>
                <textarea className="textarea" value={cfg.description} onChange={(e) => setCfg({ ...cfg, description: e.target.value })} /></div>
              <div className="field"><span className="label">知识库类型</span>
                <select className="select" disabled value="rag"><option value="rag">文档知识库（RAG）</option><option disabled>Wiki 知识库（即将推出）</option></select>
                <p className="hint">当前仅支持 RAG + 向量索引；Wiki 类型已预留但不可创建。</p></div>
            </>
          ) : null}
          {group === 'models' ? (
            <>
              <SettingRow label="Embedding 嵌入模型 *" help={structuralLocked ? '保存后锁定，不可修改' : '用于文本向量化；保存后锁定，如需更换请删除知识库后重建'}>
                <select className="select" disabled={structuralLocked} value={bindingOf('embedding')?.config_id ?? ''}
                  onChange={(e) => {
                    const nextId = Number(e.target.value) || null
                    // 切换模型后维度回落该模型默认档位（最大维度），避免跨模型残留
                    const nextModel = opts.embedding_models?.find((m) => m.id === nextId)
                    setBinding('embedding', nextId, nextModel?.dimension ?? null)
                  }}>
                  <option value="">请选择（必填）</option>
                  {(opts.embedding_models ?? []).filter((m) => m.enabled !== false).map((m) => (
                    <option key={m.id} value={m.id}>{m.model_display_name}{m.dimension ? ` · ${m.dimension} 维` : ''}</option>
                  ))}
                </select>
              </SettingRow>
              {(embeddingDimChoices.length > 1 && bindingOf('embedding')) ? (
                <SettingRow label="向量维度" help={structuralLocked ? '保存后锁定，不可修改' : '须为该模型支持的档位；保存后锁定'}>
                  <select className="select" disabled={structuralLocked} value={embeddingDimension ?? ''}
                    onChange={(e) => setBinding('embedding', bindingOf('embedding')?.config_id ?? null, Number(e.target.value) || null)}>
                    {embeddingDimChoices.map((d) => <option key={d} value={d}>{d} 维</option>)}
                  </select>
                </SettingRow>
              ) : null}
              <SettingRow label="重排模型" help="可选，混合检索结果重排序">
                <select className="select" value={bindingOf('reranker')?.config_id ?? ''} onChange={(e) => setBinding('reranker', Number(e.target.value) || null)}>
                  <option value="">不启用重排</option>
                  {(opts.rerank_models ?? []).map((m) => <option key={m.id} value={m.id}>{m.model_display_name}</option>)}
                </select>
              </SettingRow>
              <SettingRow label="摘要 LLM" help="文档摘要富化（异步，不阻塞可查询）">
                <select className="select" value={bindingOf('summary')?.config_id ?? ''} onChange={(e) => setBinding('summary', Number(e.target.value) || null)}>
                  <option value="">不启用</option>
                  {(opts.llm_models ?? []).map((m) => <option key={m.id} value={m.id}>{m.model_display_name}</option>)}
                </select>
              </SettingRow>
            </>
          ) : null}
          {group === 'vector' ? (
            <>
              <SettingRow label="向量数据库实例 *" help={structuralLocked ? '保存后锁定，不可修改' : '只展示已启用且运行时已适配的实例'}>
                <select className="select" disabled={structuralLocked} value={cfg.index.vector_database_id || ''}
                  onChange={(e) => setCfg({ ...cfg, index: { ...cfg.index, vector_database_id: Number(e.target.value), distance_metric: 'COSINE', hybrid_enabled: false } })}>
                  <option value="">请选择（必填）</option>
                  {(opts.vector_databases ?? []).map((v) => (
                    <option key={v.id} value={v.id}>{v.vector_db_display_name || v.vector_db_name}</option>
                  ))}
                </select>
              </SettingRow>
              <SettingRow label="距离度量" help={structuralLocked ? '保存后锁定，不可修改' : metricHelp}>
                <select className="select" disabled={structuralLocked} value={cfg.index.distance_metric} onChange={(e) => setCfg({ ...cfg, index: { ...cfg.index, distance_metric: e.target.value } })}>
                  {allowedMetrics.map((m) => (
                    <option key={m} value={m}>{metricDisplay(m, vectorDb?.engine_type)}</option>
                  ))}
                </select>
              </SettingRow>
              <SettingRow label="混合检索" help={
                structuralLocked
                  ? '保存后锁定，不可修改'
                  : !vectorDb
                    ? '选择实例后按能力开放'
                    : vectorDb.hybrid_native
                      ? (vectorDb.hybrid_metric ? `已启用（该引擎混合检索固定 ${vectorDb.hybrid_metric} 度量）` : '稠密 + 稀疏原生融合')
                      : '该实例不支持原生混合检索'
              }>
                <input type="checkbox" disabled={structuralLocked || !vectorDb?.hybrid_native} checked={!!cfg.index.hybrid_enabled}
                  onChange={(e) => {
                    // DashVector 等引擎混合检索固定 dotproduct（IP）：勾选时自动切换度量
                    const forcedMetric = vectorDb?.hybrid_metric
                    setCfg({
                      ...cfg,
                      index: {
                        ...cfg.index,
                        hybrid_enabled: e.target.checked,
                        distance_metric: e.target.checked && forcedMetric ? forcedMetric : cfg.index.distance_metric,
                      },
                    })
                  }} />
              </SettingRow>
              <SettingRow label="父子分块字段" help={structuralLocked ? '保存后锁定，不可修改' : vectorDb?.parent_child ? '写入 chunk_level / parent_id，支持父块上下文回捞' : '该实例不支持父子分块'}>
                <input type="checkbox" disabled={structuralLocked || !vectorDb?.parent_child} checked={!!cfg.index.parent_child_enabled}
                  onChange={(e) => setCfg({ ...cfg, index: { ...cfg.index, parent_child_enabled: e.target.checked } })} />
              </SettingRow>
            </>
          ) : null}
          {group === 'parser' ? (
            <>
              {(opts.format_groups ?? []).map((g) => (
                <SettingRow key={g} label={FORMAT_GROUP_LABEL[g] ?? g} help="未配置时使用该格式组内置默认解析器">
                  <select className="select" value={cfg.parser_bindings.find((b) => b.format_group === g)?.parsing_engine_id ?? ''}
                    onChange={(e) => setParser(g as FormatGroup, Number(e.target.value) || null)}>
                    <option value="">内置默认</option>
                    {(opts.parsing_engines ?? []).filter((p) => supportsFormat(p.supported_formats, g)).map((p) => <option key={p.id} value={p.id}>{p.display_name}</option>)}
                  </select>
                </SettingRow>
              ))}
            </>
          ) : null}
          {group === 'chunking' ? (
            <>
              <SettingRow label="分块策略" help="对应当前 ChunkStrategyFactory 注册码；修改保存后仅对新上传文档生效">
                <select className="select" value={cfg.processing.chunk_strategy_code}
                  onChange={(e) => setCfg({ ...cfg, processing: { ...cfg.processing, chunk_strategy_code: e.target.value } })}>
                  {(opts.chunk_strategies ?? Object.keys(CHUNK_LABEL)).map((c) => (
                    <option key={c} value={c}>{CHUNK_LABEL[c] ?? c}</option>
                  ))}
                </select>
              </SettingRow>
              {/* 与索引分组的父子分块字段联动（服务端保存时同规则硬校验）：
                  字段已建出而策略不产父子层级时，文档 chunk_level 为空，
                  检索按 chunk_level='child' 过滤会导致这些文档不可检索 */}
              {cfg.index.parent_child_enabled && cfg.processing.chunk_strategy_code !== 'parent_child' ? (
                <div className="callout warn" style={{ marginTop: 4 }}>
                  <TriangleAlert className="ic-sm" />
                  索引已启用父子分块字段，分块策略需选择「{CHUNK_LABEL.parent_child ?? 'parent_child'}」，
                  否则新入库文档不可检索。
                </div>
              ) : null}
              {cfg.processing.chunk_strategy_code === 'simple' ? (
                <div className="form-grid">
                  <div className="field"><span className="label">块大小（字符）</span>
                    <input className="input" type="number" value={Number(cfg.processing.chunk_params.chunk_size ?? 800)}
                      onChange={(e) => setCfg({ ...cfg, processing: { ...cfg.processing, chunk_params: { ...cfg.processing.chunk_params, chunk_size: Number(e.target.value) } } })} /></div>
                  <div className="field"><span className="label">块重叠（字符）</span>
                    <input className="input" type="number" value={Number(cfg.processing.chunk_params.chunk_overlap ?? 80)}
                      onChange={(e) => setCfg({ ...cfg, processing: { ...cfg.processing, chunk_params: { ...cfg.processing.chunk_params, chunk_overlap: Number(e.target.value) } } })} /></div>
                </div>
              ) : (
                <p className="hint">该策略的高级参数按需在 JSON 中维护（当前版本提供策略切换与 simple 常用参数）。</p>
              )}
            </>
          ) : null}
          {group === 'image' ? (
            <>
              <SettingRow label="启用图像处理" help="图片作为持久对象保存，主索引可查询后独立富化">
                <input type="checkbox" checked={!!cfg.media.image_enabled}
                  onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, image_enabled: e.target.checked } })} />
              </SettingRow>
              {cfg.media.image_enabled ? (
                <>
                  <SettingRow label="视觉模型 *" help={(opts.media_models?.vision?.length ?? 0) > 0 ? '仅列出已启用的视觉模型' : '暂无已启用视觉模型——请先在模型配置 → 媒体模型中创建'}>
                    <select className="select" value={cfg.media.vision_model_id ?? ''} onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, vision_model_id: Number(e.target.value) || null } })}>
                      <option value="">请选择</option>
                      {(opts.media_models?.vision ?? []).map((m) => <option key={m.id} value={m.id}>{m.model_display_name}</option>)}
                    </select>
                  </SettingRow>
                  <SettingRow label="图片描述语言" help="自动随文档语言推断；也可强制指定输出语言。">
                    <select className="select" value={cfg.media.image_description_language ?? 'auto'} onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, image_description_language: e.target.value } })}>
                      <option value="auto">自动</option><option value="zh-CN">中文（简体）</option><option value="en">English</option>
                    </select>
                  </SettingRow>
                  <SettingRow label="图片解析要求" help="用于图片描述、OCR 与结构化信息提取；每个文档上传时可按白名单覆写。">
                    <textarea className="textarea" placeholder="例如：提取图中的表格、流程关系与关键数值" value={cfg.media.image_parse_instruction ?? ''}
                      onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, image_parse_instruction: e.target.value || null } })} />
                  </SettingRow>
                  <SettingRow label="提取内容" help="启用后会将图片中的文字或表格结果纳入后续检索与富化。">
                    <div className="kb-toggle-pair"><label><input className="checkbox" type="checkbox" checked={cfg.media.image_extract_text ?? true} onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, image_extract_text: e.target.checked } })} />提取文字</label><label><input className="checkbox" type="checkbox" checked={!!cfg.media.image_extract_table} onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, image_extract_table: e.target.checked } })} />提取表格</label></div>
                  </SettingRow>
                </>
              ) : null}
            </>
          ) : null}
          {group === 'audio' ? (
            <>
              <SettingRow label="启用音频语音识别" help="音频先转写为文本，再进入解析/分块/索引主链">
                <input type="checkbox" checked={!!cfg.media.audio_enabled}
                  onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, audio_enabled: e.target.checked } })} />
              </SettingRow>
              {cfg.media.audio_enabled ? (
                <SettingRow label="ASR 模型 *" help={(opts.media_models?.asr?.length ?? 0) > 0 ? '仅列出已启用的 ASR 模型' : '暂无已启用 ASR 模型——请先在模型配置 → 媒体模型中创建'}>
                  <select className="select" value={cfg.media.asr_model_id ?? ''} onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, asr_model_id: Number(e.target.value) || null } })}>
                    <option value="">请选择</option>
                    {(opts.media_models?.asr ?? []).map((m) => <option key={m.id} value={m.id}>{m.model_display_name}</option>)}
                  </select>
                </SettingRow>
              ) : null}
            </>
          ) : null}
          {group === 'graph' ? (
            <>
              <SettingRow label="启用知识图谱" help="图谱抽取在 RAG 主索引可查询后异步执行，不阻塞问答">
                <input type="checkbox" checked={!!cfg.graph.enabled}
                  onChange={(e) => setCfg({ ...cfg, graph: { ...cfg.graph, enabled: e.target.checked } })} />
              </SettingRow>
              {cfg.graph.enabled ? (
                <>
                  <SettingRow label="图数据库实例 *" help="实例在「数据与扩展 → 图数据库」管理页维护；此处仅绑定">
                    <select className="select" value={cfg.graph.graph_store_id ?? ''} onChange={(e) => setCfg({ ...cfg, graph: { ...cfg.graph, graph_store_id: Number(e.target.value) || null } })}>
                      <option value="">请选择</option>
                      {(opts.graph_stores ?? []).map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
                    </select>
                  </SettingRow>
                  <SettingRow label="图谱抽取 LLM *" help="文档实体/关系抽取所用模型；仅在此处配置，模型配置分组不再重复展示">
                    <select className="select" value={bindingOf('graph_extract')?.config_id ?? ''} onChange={(e) => setBinding('graph_extract', Number(e.target.value) || null)}>
                      <option value="">请选择</option>
                      {(opts.llm_models ?? []).map((m) => <option key={m.id} value={m.id}>{m.model_display_name}</option>)}
                    </select>
                  </SettingRow>
                </>
              ) : null}
            </>
          ) : null}
          {group === 'storage' ? (
            <>
              <SettingRow label="文件存储实例 *" help="文档/图片/产物默认写入位置；实例在「数据与扩展 → 文件存储」维护">
                <select className="select" value={cfg.storage_instance_id || ''} onChange={(e) => setCfg({ ...cfg, storage_instance_id: Number(e.target.value) })}>
                  <option value="">请选择</option>
                  {(opts.file_storages ?? []).map((f) => <option key={f.id} value={f.id}>{f.display_name}{f.is_builtin ? '（内置）' : ''}</option>)}
                </select>
              </SettingRow>
              <p className="hint">切换实例只影响新对象；历史对象经「存储迁移」受控复制并切换主副本。</p>
            </>
          ) : null}
          </div>
        </div>

        {/* 抽屉底栏 */}
        <div className="drawer-f shrink-0 justify-between">
          <div className="text-xs text-muted-fg">
            修改将自动生成并维护配置版本
          </div>
          <div className="flex items-center gap-2">
            <button type="button" className="btn sm" onClick={onClose}>
              取消
            </button>
            <button
              type="button"
              className="btn sm primary"
              disabled={saving}
              onClick={() => void save()}
            >
              {saving ? '保存中...' : '保存配置'}
            </button>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  )
}

function SettingRow({ label, help, children }: { label: string; help?: string; children: React.ReactNode }) {
  return (
    <div className="kb-setting-row">
      <div className="kb-setting-info">
        <b>{label}</b>
        {help ? <p>{help}</p> : null}
      </div>
      <div className="kb-setting-control">{children}</div>
    </div>
  )
}
