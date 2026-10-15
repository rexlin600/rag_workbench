/**
 * 知识库设置侧栏（Weknora 直配 · 创建/编辑同一套）。
 *
 * 左侧固定分组导航（基础 / 索引与解析 / 存储），右侧呈现当前分组配置；
 * 创建走 POST /knowledge-bases/direct，编辑走 PUT /{id}/config——保存即
 * 生效，结构性变更返回 409 requires_index_migration 引导走索引迁移。
 * 下拉选项只列出 config-options 返回的已启用资源；度量随向量实例收窄。
 */
import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateKnowledgeBaseDirect,
  useGetKnowledgeBaseConfig,
  useListKnowledgeBaseConfigOptions,
  useUpdateKnowledgeBaseConfig,
  getListKnowledgeBasesQueryKey,
} from '@/api/generated/pipeline/pipeline'
import { apiErrorMessage } from '@/lib/apiError'
import { PipelineDrawer } from '@/features/pipeline/components/PipelineShell'
import { cn } from '@/lib/utils'

type Options = {
  file_storages?: Array<{ id: number; display_name: string; is_builtin?: boolean }>
  default_storage_instance_id?: number | null
  embedding_models?: Array<{ id: number; model_display_name: string; dimension?: number | null; enabled?: boolean }>
  llm_models?: Array<{ id: number; model_display_name: string }>
  rerank_models?: Array<{ id: number; model_display_name: string }>
  vector_databases?: Array<{ id: number; vector_db_name: string; allowed_metrics?: string[]; hybrid_native?: boolean; parent_child?: boolean }>
  parsing_engines?: Array<{ id: number; display_name: string; supported_formats?: string[]; is_builtin?: boolean }>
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
  model_bindings: Array<{ role: BindingRole; config_id: number }>
  parser_bindings: Array<{ format_group: FormatGroup; parsing_engine_id?: number | null }>
  index: { vector_database_id: number; distance_metric: string; hybrid_enabled?: boolean; parent_child_enabled?: boolean }
  processing: { chunk_strategy_code: string; chunk_params: Record<string, unknown> }
  media: { image_enabled?: boolean; vision_model_id?: number | null; audio_enabled?: boolean; asr_model_id?: number | null }
  graph: { enabled?: boolean; graph_store_id?: number | null; graph_extract_llm_config_id?: number | null }
}

const FORMAT_GROUP_LABEL: Record<string, string> = {
  pdf: 'PDF 文档', word: 'Word 文档', presentation: '演示文稿',
  spreadsheet: '表格与 CSV', markdown_text: 'Markdown 与文本', structured: '结构化文件',
}
const CHUNK_LABEL: Record<string, string> = {
  simple: '递归文本切块 · simple', layered: 'Markdown 标题分层 · layered',
  semantic: '语义切块 · semantic', parent_child: '父子切块 · parent_child',
  record: '结构化记录透传 · record', no_chunk: '不切块 · no_chunk',
}
const GROUPS: Array<{ section: string; items: Array<{ key: string; label: string }> }> = [
  { section: '基础', items: [
    { key: 'basic', label: '基本信息' }, { key: 'models', label: '模型配置' }, { key: 'vector', label: '向量存储' },
  ] },
  { section: '索引与解析', items: [
    { key: 'parser', label: '解析引擎' }, { key: 'chunking', label: '分块设置' },
    { key: 'image', label: '图像处理' }, { key: 'audio', label: '音频处理' },
    { key: 'graph', label: '知识图谱' },
  ] },
  { section: '存储', items: [{ key: 'storage', label: '存储引擎' }] },
]

const DEFAULT_CONFIG: Config = {
  name: '', description: '', storage_instance_id: 0,
  model_bindings: [], parser_bindings: [],
  index: { vector_database_id: 0, distance_metric: 'COSINE' },
  processing: { chunk_strategy_code: 'simple', chunk_params: {} },
  media: {}, graph: {},
}

export function KBSettingsDialog({
  open, onClose, kbId,
}: { open: boolean; onClose: () => void; kbId?: number }) {
  const editing = kbId != null && kbId > 0
  const queryClient = useQueryClient()
  const options = useListKnowledgeBaseConfigOptions()
  const opts: Options = (options.data?.data ?? {}) as Options
  const existing = useGetKnowledgeBaseConfig(kbId!, { query: { enabled: editing && open } })
  const create = useCreateKnowledgeBaseDirect()
  const update = useUpdateKnowledgeBaseConfig()

  const [group, setGroup] = useState('basic')
  const [cfg, setCfg] = useState<Config>(DEFAULT_CONFIG)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setGroup('basic')
    if (editing && existing.data?.data) {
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
    } else if (!editing) {
      setCfg({ ...DEFAULT_CONFIG, storage_instance_id: opts.default_storage_instance_id ?? 0 })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, editing, existing.data?.data])

  const bindingOf = (role: BindingRole) => cfg.model_bindings.find((b) => b.role === role)
  const setBinding = (role: BindingRole, configId: number | null) => {
    setCfg((c) => ({
      ...c,
      model_bindings: [
        ...c.model_bindings.filter((b) => b.role !== role),
        ...(configId != null ? [{ role, config_id: configId } as { role: BindingRole; config_id: number }] : []),
      ],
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

  const save = async () => {
    if (!cfg.name.trim()) return toast.error('请填写知识库名称')
    if (!cfg.storage_instance_id) return toast.error('请选择文件存储实例')
    if (!bindingOf('embedding')) return toast.error('RAG 知识库必须绑定嵌入模型（模型配置分组）')
    if (!cfg.index.vector_database_id) return toast.error('请选择向量数据库实例（向量存储分组）')
    setSaving(true)
    try {
      const payload = { ...cfg, name: cfg.name.trim(), description: cfg.description.trim() || null }
      if (editing) {
        await update.mutateAsync({ kbId: kbId!, data: payload })
        toast.success('知识库配置已保存')
      } else {
        await create.mutateAsync({ data: payload })
        toast.success('知识库已创建，可继续上传文档进行加工')
      }
      await queryClient.invalidateQueries({ queryKey: getListKnowledgeBasesQueryKey() })
      onClose()
    } catch (err) {
      const msg = apiErrorMessage(err) || '保存失败'
      const detail = (err as { response?: { data?: { detail?: Record<string, unknown> } } })?.response?.data?.detail
      if (detail && Array.isArray(detail.errors)) {
        const first = detail.errors[0] as { field?: string; message?: string }
        toast.error(`${first.field ?? '配置错误'}：${first.message ?? msg}`, { duration: 6000 })
      } else if (detail && detail.requires_index_migration) {
        toast.error(`结构性变更需要索引迁移：${((detail.changed_fields as string[]) ?? []).join('、')}`, { duration: 8000 })
      } else {
        toast.error(msg)
      }
    } finally {
      setSaving(false)
    }
  }

  const label = (id: number | null | undefined, list: Array<{ id: number; display_name?: string; model_display_name?: string; name?: string }> | undefined) =>
    list?.find((x) => x.id === id)?.display_name ?? list?.find((x) => x.id === id)?.model_display_name ?? list?.find((x) => x.id === id)?.name ?? '—'

  return (
    <PipelineDrawer
      open={open}
      onClose={onClose}
      wide
      title={editing ? '管理知识库配置' : '新建知识库'}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button type="button" className="btn primary" disabled={saving} onClick={() => void save()}>
            {editing ? '保存配置' : '创建知识库'}
          </button>
        </>
      }
    >
      <div className="kb-settings">
        <nav className="kb-settings-nav" aria-label="知识库设置分区">
          {GROUPS.map((sec) => (
            <div key={sec.section}>
              <div className="kb-settings-sec">{sec.section}</div>
              {sec.items.map((it) => (
                <button
                  key={it.key}
                  type="button"
                  className={cn('kb-settings-item', group === it.key && 'active')}
                  onClick={() => setGroup(it.key)}
                >
                  {it.label}
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="kb-settings-body">
          {group === 'basic' ? (
            <>
              <div className="field"><span className="label">知识库名称 *</span>
                <input className="input" value={cfg.name} onChange={(e) => setCfg({ ...cfg, name: e.target.value })} /></div>
              <div className="field"><span className="label">描述</span>
                <textarea className="input" value={cfg.description} onChange={(e) => setCfg({ ...cfg, description: e.target.value })} /></div>
              <div className="field"><span className="label">知识库类型</span>
                <select className="select" disabled value="rag"><option value="rag">文档知识库（RAG）</option><option disabled>FAQ 知识库（即将推出）</option></select>
                <p className="hint">当前仅支持 RAG + 向量索引；Wiki 类型预留。</p></div>
            </>
          ) : null}
          {group === 'models' ? (
            <>
              <SettingRow label="Embedding 嵌入模型 *" help="用于文本向量化；创建索引后变更需走索引迁移">
                <select className="select" value={bindingOf('embedding')?.config_id ?? ''} onChange={(e) => setBinding('embedding', Number(e.target.value) || null)}>
                  <option value="">请选择（必填）</option>
                  {(opts.embedding_models ?? []).filter((m) => m.enabled !== false).map((m) => (
                    <option key={m.id} value={m.id}>{m.model_display_name}{m.dimension ? ` · ${m.dimension} 维` : ''}</option>
                  ))}
                </select>
              </SettingRow>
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
              <SettingRow label="图谱抽取 LLM" help="开启知识图谱时必填">
                <select className="select" value={bindingOf('graph_extract')?.config_id ?? ''} onChange={(e) => setBinding('graph_extract', Number(e.target.value) || null)}>
                  <option value="">不绑定</option>
                  {(opts.llm_models ?? []).map((m) => <option key={m.id} value={m.id}>{m.model_display_name}</option>)}
                </select>
              </SettingRow>
            </>
          ) : null}
          {group === 'vector' ? (
            <>
              <SettingRow label="向量数据库实例 *" help="只展示已启用且运行时已适配的实例">
                <select className="select" value={cfg.index.vector_database_id || ''}
                  onChange={(e) => setCfg({ ...cfg, index: { ...cfg.index, vector_database_id: Number(e.target.value), distance_metric: 'COSINE' } })}>
                  <option value="">请选择（必填）</option>
                  {(opts.vector_databases ?? []).map((v) => <option key={v.id} value={v.id}>{v.vector_db_name}</option>)}
                </select>
              </SettingRow>
              <SettingRow label="距离度量" help={vectorDb ? `${vectorDb.vector_db_name} 支持的度量已随实例收窄` : '选择实例后收窄选项'}>
                <select className="select" value={cfg.index.distance_metric} onChange={(e) => setCfg({ ...cfg, index: { ...cfg.index, distance_metric: e.target.value } })}>
                  {allowedMetrics.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </SettingRow>
              <SettingRow label="混合检索" help={vectorDb?.hybrid_native ? 'BM25 + 向量 RRF' : '该实例不支持原生混合检索'}>
                <input type="checkbox" disabled={!vectorDb?.hybrid_native} checked={!!cfg.index.hybrid_enabled}
                  onChange={(e) => setCfg({ ...cfg, index: { ...cfg.index, hybrid_enabled: e.target.checked } })} />
              </SettingRow>
              <SettingRow label="父子分块字段" help={vectorDb?.parent_child ? '写入 chunk_level / parent_id' : '该实例不支持父子分块'}>
                <input type="checkbox" disabled={!vectorDb?.parent_child} checked={!!cfg.index.parent_child_enabled}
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
                    {(opts.parsing_engines ?? []).map((p) => <option key={p.id} value={p.id}>{p.display_name}</option>)}
                  </select>
                </SettingRow>
              ))}
            </>
          ) : null}
          {group === 'chunking' ? (
            <>
              <SettingRow label="分块策略" help="对应当前 ChunkStrategyFactory 注册码；修改走新索引修订">
                <select className="select" value={cfg.processing.chunk_strategy_code}
                  onChange={(e) => setCfg({ ...cfg, processing: { ...cfg.processing, chunk_strategy_code: e.target.value } })}>
                  {(opts.chunk_strategies ?? Object.keys(CHUNK_LABEL)).map((c) => (
                    <option key={c} value={c}>{CHUNK_LABEL[c] ?? c}</option>
                  ))}
                </select>
              </SettingRow>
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
                <SettingRow label="视觉模型 *" help={(opts.media_models?.vision?.length ?? 0) > 0 ? '仅列出已启用的视觉模型' : '暂无已启用视觉模型——请先在模型配置 → 媒体模型中创建'}>
                  <select className="select" value={cfg.media.vision_model_id ?? ''} onChange={(e) => setCfg({ ...cfg, media: { ...cfg.media, vision_model_id: Number(e.target.value) || null } })}>
                    <option value="">请选择</option>
                    {(opts.media_models?.vision ?? []).map((m) => <option key={m.id} value={m.id}>{m.model_display_name}</option>)}
                  </select>
                </SettingRow>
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
                  <SettingRow label="图谱抽取 LLM *" help="从「模型配置」分组绑定 graph_extract 角色">
                    <span className="mono">{label(bindingOf('graph_extract')?.config_id, opts.llm_models)}</span>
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
    </PipelineDrawer>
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
