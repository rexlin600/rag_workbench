import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ChevronRight, Info, Save, Search, SlidersHorizontal, X } from 'lucide-react'
import type { Preset } from '@/api/generated/model'

export type RetrievalMode = 'vector' | 'hybrid' | 'local' | 'global' | 'graph' | 'mix'

export const RETRIEVAL_MODES: { value: RetrievalMode; label: string; desc: string; full?: boolean }[] = [
  { value: 'hybrid', label: '混合检索', desc: '向量 + 关键词 RRF 融合，通用场景默认' },
  { value: 'vector', label: '稠密检索', desc: '语义相近优先，适合改述与同义问法' },
  { value: 'local', label: '本地检索', desc: '以命中实体为中心聚合邻接证据，适合具体事实型问题' },
  { value: 'graph', label: '图谱检索', desc: '实体关系扩展，适合关联与溯源类问题' },
  { value: 'global', label: '全局检索', desc: '基于社区摘要做全库级召回，适合对比 / 综述类问题' },
  { value: 'mix', label: '混合模式', desc: '多路召回自动融合（vector + local + global）', full: true },
]

export const retrievalModeLabel = (value: string): string =>
  RETRIEVAL_MODES.find((m) => m.value === value)?.label ?? value

export interface KbOption {
  /** studio_collection_metadata.id（列表契约暂缺时为 undefined） */
  id?: number
  key: string
  name: string
  embedding: string
  dimension: number | null
  provider: string
  db: string
}

export interface RerankModelOption {
  id: number
  label: string
}

export interface PresetFormValues {
  name: string
  description: string
  enabled: boolean
  knowledge_base_ids: number[]
  kbWithoutId: number
  retrieval_config: Preset['retrieval_config']
  context_config: Preset['context_config']
}

export interface PresetDrawerProps {
  open: boolean
  mode: 'create' | 'edit'
  preset: Preset | null
  kbOptions: KbOption[]
  rerankModels: RerankModelOption[]
  saving: boolean
  onClose: () => void
  onSubmit: (values: PresetFormValues) => void
}

interface FormState {
  name: string
  description: string
  enabled: boolean
  kbKeys: string[]
  retainedKbIds: number[]
  topN: number
  topK: number
  threshold: number
  mode: RetrievalMode
  rerank: boolean
  rerankModelId: number | null
  rerankTopN: number
  parentInject: boolean
  parentMode: 'window' | 'full'
  parentWindow: number
  parentMax: number
}

function initialState(preset: Preset | null): FormState {
  return {
    name: preset?.name ?? '',
    description: preset?.description ?? '',
    enabled: preset?.enabled ?? true,
    kbKeys: [],
    retainedKbIds: preset?.knowledge_base_ids ?? [],
    topN: preset?.retrieval_config.top_k ?? 8,
    topK: preset?.retrieval_config.retrieve_n ?? 24,
    threshold: preset?.retrieval_config.similarity_threshold ?? 0.35,
    mode: (preset?.retrieval_config.retrieval_mode as RetrievalMode) ?? 'hybrid',
    rerank: preset?.retrieval_config.enable_rerank ?? false,
    rerankModelId: preset?.retrieval_config.rerank_model_id ?? null,
    rerankTopN: preset?.retrieval_config.rerank_top_n ?? 8,
    parentInject: preset?.context_config.enable_parent_context ?? false,
    parentMode: preset?.context_config.parent_inject_mode ?? 'window',
    parentWindow: preset?.context_config.parent_window_tokens ?? 600,
    parentMax: preset?.context_config.parent_max_tokens ?? 8000,
  }
}

/** 模版配置抽屉（新建 / 编辑复用）：①基本信息 ②知识库 ③检索 ④上下文，四节折叠。 */
export function PresetDrawer(props: PresetDrawerProps) {
  const { open, mode, preset, kbOptions, rerankModels, onClose } = props
  const [form, setForm] = useState<FormState>(() => initialState(preset))
  const [kbSearch, setKbSearch] = useState('')

  useEffect(() => {
    if (open) {
      setForm(initialState(preset))
      setKbSearch('')
    }
  }, [open, preset])

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((f) => ({ ...f, [key]: value }))

  // 知识库：选项与既有 id 的匹配（列表暂缺元数据 id 时保留原 id 行）
  const optionById = useMemo(() => {
    const map = new Map<number, KbOption>()
    for (const o of kbOptions) if (o.id != null) map.set(o.id, o)
    return map
  }, [kbOptions])

  useEffect(() => {
    if (!open) return
    setForm((f) => {
      const retained = f.retainedKbIds.filter((id) => !optionById.has(id))
      const kbKeys = [
        ...f.retainedKbIds.flatMap((id) => {
          const o = optionById.get(id)
          return o ? [o.key] : []
        }),
        ...f.kbKeys.filter((k) => !f.retainedKbIds.some((id) => optionById.get(id)?.key === k)),
      ]
      return retained.length !== f.retainedKbIds.length || kbKeys.length !== f.kbKeys.length
        ? { ...f, retainedKbIds: retained, kbKeys }
        : f
    })
  }, [open, optionById])

  const selectedOptions = kbOptions.filter((o) => form.kbKeys.includes(o.key))
  const selectedRows: KbOption[] = [
    ...form.retainedKbIds.map((id) => ({
      id,
      key: `id:${id}`,
      name: `知识库 #${id}`,
      embedding: '—',
      dimension: null,
      provider: '',
      db: '',
    })),
    ...selectedOptions,
  ]
  const selectedWithoutId = selectedOptions.filter((o) => o.id == null).length
  const mixedEmbeddings = [...new Set(selectedOptions.map((o) => o.embedding))].filter((e) => e && e !== '—')

  const q = kbSearch.trim().toLowerCase()
  const visibleOptions = q
    ? kbOptions.filter(
        (o) => o.name.toLowerCase().includes(q) || o.embedding.toLowerCase().includes(q),
      )
    : kbOptions
  const visibleRows = q
    ? selectedRows.filter((r) => r.name.toLowerCase().includes(q) || r.embedding.toLowerCase().includes(q))
    : selectedRows

  // 校验：top_k ≤ rerank_top_n ≤ retrieve_n（前端提示，后端 422 兜底）
  const orderError =
    form.rerank && (form.topN > form.rerankTopN || form.rerankTopN > form.topK)
      ? `需满足 TopN（${form.topN}）≤ 重排 TopK（${form.rerankTopN}）≤ 候选 TopK（${form.topK}）`
      : null
  const nameError = form.name.trim() ? null : '请填写模板名'

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  const submit = () => {
    if (nameError || orderError) return
    props.onSubmit({
      name: form.name.trim(),
      description: form.description.trim(),
      enabled: form.enabled,
      knowledge_base_ids: [...form.retainedKbIds, ...selectedOptions.flatMap((o) => (o.id != null ? [o.id] : []))],
      kbWithoutId: selectedWithoutId,
      retrieval_config: {
        ...(preset?.retrieval_config ?? {}),
        top_k: form.topN,
        retrieve_n: form.topK,
        similarity_threshold: form.threshold,
        retrieval_mode: form.mode,
        enable_rerank: form.rerank,
        rerank_model_id: form.rerank ? form.rerankModelId : null,
        rerank_top_n: form.rerank ? form.rerankTopN : undefined,
      },
      context_config: {
        enable_parent_context: form.parentInject,
        inject_parent_content: form.parentInject,
        parent_inject_mode: form.parentMode,
        parent_window_tokens: form.parentWindow,
        parent_max_tokens: form.parentMax,
      },
    })
  }

  const toggleKb = (key: string) => {
    setForm((f) => ({
      ...f,
      kbKeys: f.kbKeys.includes(key) ? f.kbKeys.filter((k) => k !== key) : [...f.kbKeys, key],
    }))
  }

  return (
    <>
      <div className="mask" style={{ opacity: 1, pointerEvents: 'auto' }} onClick={props.onClose} aria-hidden="true" />
      <div className="drawer w-lg" data-open role="dialog" aria-label="问答模板配置">
        <div className="drawer-h">
          <SlidersHorizontal className="ic-lg" style={{ color: 'var(--primary)' }} />
          <div>
            <h3>{mode === 'create' ? '新建模板' : '模板配置'}</h3>
            <div className="cell-sub" style={{ fontSize: 12, color: 'var(--muted-fg)' }}>
              {mode === 'edit'
                ? `当前编辑：${preset?.name ?? ''}；保存后即时生效于问答页下拉`
                : '配置知识库、检索与上下文；保存后出现在问答页下拉'}
            </div>
          </div>
          <span className="spacer" />
          <button type="button" className="btn ghost icon" onClick={props.onClose} title="关闭" aria-label="关闭">
            <X className="ic" />
          </button>
        </div>

        <div className="drawer-b">
          {/* ── ① 基本信息（默认展开） ── */}
          <details className="sec" open>
            <Summary no={1} title="基本信息" />
            <div className="sec-b">
              <div className="grid" style={{ gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '8px 16px' }}>
                <div className="field">
                  <label className="label" htmlFor="ps-name">
                    模板名<span className="req">*</span>
                  </label>
                  <input
                    id="ps-name"
                    className={'input' + (nameError ? ' err' : '')}
                    value={form.name}
                    maxLength={200}
                    placeholder="如：合同条款审查"
                    onChange={(e) => set('name', e.target.value)}
                  />
                  {nameError ? (
                    <span className="err-msg">{nameError}</span>
                  ) : (
                    <span className="help">展示在问答页的模板选择器中</span>
                  )}
                </div>
                <div className="field">
                  <label className="label" htmlFor="ps-desc">
                    说明
                  </label>
                  <textarea
                    id="ps-desc"
                    className="textarea"
                    rows={2}
                    style={{ minHeight: 56 }}
                    value={form.description}
                    onChange={(e) => set('description', e.target.value)}
                  />
                  <span className="help">用简短文字说明模板适用场景</span>
                </div>
              </div>

              <div className="field spread" style={{ marginBottom: 0 }}>
                <div>
                  <span className="label" style={{ margin: 0 }}>
                    启用
                  </span>
                  <span className="help" style={{ marginTop: 2 }}>
                    停用后问答页下拉中立即移除
                  </span>
                </div>
                <input
                  type="checkbox"
                  role="switch"
                  className="switch"
                  id="ps-enable"
                  checked={form.enabled}
                  aria-label="启用该模板"
                  onChange={(e) => set('enabled', e.target.checked)}
                />
              </div>
            </div>
          </details>

          {/* ── ② 知识库（默认展开） ── */}
          <details className="sec" open>
            <Summary no={2} title="知识库" cnt={`已选 ${selectedRows.length} 个`} />
            <div className="sec-b">
              <div className="field" style={{ marginBottom: 10 }}>
                <div className="search-wrap">
                  <Search className="ic" />
                  <input
                    className="input with-ic"
                    placeholder="搜索知识库名称 / 嵌入模型…"
                    autoComplete="off"
                    value={kbSearch}
                    onChange={(e) => setKbSearch(e.target.value)}
                  />
                </div>
              </div>

              <div>
                {visibleRows.map((r) => (
                  <div
                    key={r.key}
                    className="kb-sel"
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 10,
                      minWidth: 0,
                      border: '1px solid var(--border)',
                      borderRadius: 'var(--radius-sm)',
                      padding: '8px 10px',
                      marginTop: 8,
                      background: 'var(--card)',
                    }}
                  >
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontWeight: 500, fontSize: 13 }} className="truncate">
                        {r.name}
                      </div>
                      {r.provider ? (
                        <div className="muted" style={{ fontSize: 11.5, marginTop: 1 }}>
                          {r.provider}/{r.db}
                        </div>
                      ) : null}
                    </div>
                    {r.embedding !== '—' ? <span className="badge neutral mono">{r.embedding}</span> : null}
                    <span className="num dim">{r.dimension != null ? `${r.dimension} 维` : '—'}</span>
                    <button
                      type="button"
                      className="btn ghost icon sm"
                      title="移除该知识库"
                      aria-label={`移除 ${r.name}`}
                      onClick={() => {
                        if (r.id != null && !optionById.has(r.id)) {
                          set('retainedKbIds', form.retainedKbIds.filter((id) => id !== r.id))
                        } else {
                          setForm((f) => ({ ...f, kbKeys: f.kbKeys.filter((k) => k !== r.key) }))
                        }
                      }}
                    >
                      <X className="ic-sm ic" />
                    </button>
                  </div>
                ))}
                {selectedRows.length === 0 && (
                  <p className="muted" style={{ fontSize: 12, margin: '4px 0 0' }}>
                    未选择知识库时按模版默认（全库检索）。
                  </p>
                )}
              </div>

              <div className="field" style={{ marginTop: 12, marginBottom: 0 }}>
                <span className="label">添加知识库</span>
                {kbOptions.length === 0 ? (
                  <p className="muted" style={{ fontSize: 12, margin: 0 }}>
                    暂无可用知识库（向量库 collection 列表为空或服务未就绪）。
                  </p>
                ) : (
                  <div className="row wrap">
                    {visibleOptions.map((o) => {
                      const on = form.kbKeys.includes(o.key)
                      return (
                        <button
                          key={o.key}
                          type="button"
                          className={'chip' + (on ? ' on' : '')}
                          onClick={() => toggleKb(o.key)}
                          aria-pressed={on}
                        >
                          {o.name}
                          <span className="muted">· {o.embedding}</span>
                        </button>
                      )
                    })}
                  </div>
                )}
                <span className="help">
                  点击选中 / 取消；不选则按模版默认。已选库使用不同嵌入模型时将按库分组召回后 RRF 融合。
                </span>
              </div>

              {mixedEmbeddings.length >= 2 && (
                <div className="callout warn" style={{ marginTop: 12, padding: '8px 12px', fontSize: 12.5 }}>
                  <AlertTriangle className="ic-sm ic" style={{ color: 'var(--warn)', flex: 'none', marginTop: 2 }} />
                  <div className="flex1">
                    <b>嵌入一致性</b>：所选 {selectedRows.length} 个库使用不同嵌入模型（
                    {mixedEmbeddings.map((e) => (
                      <span key={e} className="mono">
                        {e}{' '}
                      </span>
                    ))}
                    ）——混合检索时将按库分组召回后融合（RRF），图谱检索不受影响；建议优先选择同嵌入族的库。
                  </div>
                </div>
              )}

              {selectedWithoutId > 0 && (
                <div className="callout info" style={{ marginTop: 12, padding: '8px 12px', fontSize: 12.5 }}>
                  <Info className="ic-sm ic" style={{ color: 'var(--info)', flex: 'none', marginTop: 2 }} />
                  <div className="flex1">
                    {selectedWithoutId} 个所选知识库暂无元数据 ID（collection 列表契约待补充 id 字段），保存时不会计入
                    knowledge_base_ids。
                  </div>
                </div>
              )}
            </div>
          </details>

          {/* ── ③ 检索配置（默认折叠） ── */}
          <details className="sec">
            <Summary
              no={3}
              title="检索配置"
              cnt={`${retrievalModeLabel(form.mode)} · TopN ${form.topN} · ${
                form.rerank ? '重排开' : '重排关'
              }`}
            />
            <div className="sec-b">
              <div className="field" style={{ marginBottom: 6 }}>
                <span className="label" style={{ margin: 0 }}>
                  召回
                </span>
              </div>
              <div className="grid" style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '8px 16px' }}>
                <div className="field">
                  <label className="label" htmlFor="ps-topn">
                    TopN
                  </label>
                  <input
                    id="ps-topn"
                    className="input num"
                    type="number"
                    min={1}
                    max={50}
                    value={form.topN}
                    onChange={(e) => set('topN', Number(e.target.value) || 0)}
                  />
                  <span className="help">最终进入上下文的分块数</span>
                </div>
                <div className="field">
                  <label className="label" htmlFor="ps-thresh">
                    相似度阈值
                  </label>
                  <input
                    id="ps-thresh"
                    className="input num"
                    type="number"
                    min={0}
                    max={1}
                    step={0.05}
                    value={form.threshold}
                    onChange={(e) => set('threshold', Number(e.target.value))}
                  />
                  <span className="help">低于该分数的候选直接丢弃</span>
                </div>
                <div className="field">
                  <label className="label" htmlFor="ps-topk">
                    候选 TopK
                  </label>
                  <input
                    id="ps-topk"
                    className="input num"
                    type="number"
                    min={1}
                    max={100}
                    value={form.topK}
                    onChange={(e) => set('topK', Number(e.target.value) || 0)}
                  />
                  <span className="help">召回阶段拉取的候选池大小</span>
                </div>
              </div>

              <div className="field">
                <span className="label">检索模式</span>
                <div className="radio-grid" role="radiogroup" aria-label="检索模式" style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}>
                  {RETRIEVAL_MODES.map((m) => (
                    <label
                      key={m.value}
                      className="radio-opt"
                      style={{
                        display: 'block',
                        border: '1px solid var(--border)',
                        borderRadius: 'var(--radius-sm)',
                        padding: '8px 11px',
                        cursor: 'pointer',
                        minWidth: 0,
                        background: form.mode === m.value ? 'color-mix(in oklab, var(--primary) 5%, var(--card))' : undefined,
                        borderColor: form.mode === m.value ? 'var(--primary)' : undefined,
                        gridColumn: m.full ? '1 / -1' : undefined,
                      }}
                    >
                      <span className="rt" style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 13, fontWeight: 500 }}>
                        <input
                          type="radio"
                          className="radio"
                          name="ps-retrieval"
                          value={m.value}
                          checked={form.mode === m.value}
                          onChange={() => set('mode', m.value)}
                        />
                        {m.label}
                      </span>
                      <span className="rd" style={{ display: 'block', fontSize: 11.5, color: 'var(--muted-fg)', margin: '2px 0 0 22px' }}>
                        {m.desc}
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="field" style={{ marginBottom: 6 }}>
                <span className="label" style={{ margin: 0 }}>
                  重排序
                </span>
              </div>
              <div className="field spread" style={{ marginBottom: 10 }}>
                <span className="help" style={{ margin: 0 }}>
                  二阶段精排，略增时延
                </span>
                <input
                  type="checkbox"
                  role="switch"
                  className="switch"
                  id="ps-rerank-on"
                  checked={form.rerank}
                  aria-label="启用重排序"
                  onChange={(e) => set('rerank', e.target.checked)}
                />
              </div>
              {form.rerank && (
                <div className="grid" style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '8px 16px' }}>
                  <div className="field">
                    <label className="label" htmlFor="ps-rerank">
                      重排序模型
                    </label>
                    <select
                      id="ps-rerank"
                      className="select"
                      value={form.rerankModelId != null ? String(form.rerankModelId) : ''}
                      onChange={(e) => set('rerankModelId', e.target.value ? Number(e.target.value) : null)}
                    >
                      <option value="">不重排</option>
                      {rerankModels.map((m) => (
                        <option key={m.id} value={String(m.id)}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                    <span className="help">二阶段精排模型</span>
                  </div>
                  <div className="field">
                    <label className="label" htmlFor="ps-rerank-k">
                      重排 TopK
                    </label>
                    <input
                      id="ps-rerank-k"
                      className={'input num' + (orderError ? ' err' : '')}
                      type="number"
                      min={1}
                      max={200}
                      value={form.rerankTopN}
                      onChange={(e) => set('rerankTopN', Number(e.target.value) || 0)}
                    />
                    <span className="help">精排后保留的条数</span>
                  </div>
                </div>
              )}
              {orderError && (
                <div className="err-msg" style={{ marginBottom: 6 }}>
                  <AlertTriangle className="ic-sm ic" />
                  {orderError}
                </div>
              )}
            </div>
          </details>

          {/* ── ④ 上下文（默认折叠；父块注入默认关闭） ── */}
          <details className="sec">
            <Summary no={4} title="上下文" cnt={`父块注入 · ${form.parentInject ? '开' : '关'}`} />
            <div className="sec-b">
              <div className="field spread" style={{ marginBottom: 0 }}>
                <div>
                  <span className="label" style={{ margin: 0 }}>
                    父块注入
                  </span>
                  <span className="help" style={{ marginTop: 2 }}>
                    小块检索命中、大块（父块）喂给 LLM（small-to-big）；开启后可配置注入模式与 token 上限
                  </span>
                </div>
                <input
                  type="checkbox"
                  role="switch"
                  className="switch"
                  id="ps-parent"
                  aria-label="启用父块注入"
                  checked={form.parentInject}
                  onChange={(e) => set('parentInject', e.target.checked)}
                />
              </div>

              {form.parentInject && (
                <div
                  className="subpanel"
                  style={{
                    border: '1px dashed var(--border)',
                    borderRadius: 'var(--radius-sm)',
                    padding: '12px 12px 0',
                    marginTop: 10,
                    background: 'color-mix(in oklab, var(--muted) 30%, var(--card))',
                  }}
                >
                  <div className="grid" style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '8px 16px' }}>
                    <div className="field">
                      <label className="label" htmlFor="ps-parent-src">
                        注入模式
                      </label>
                      <select
                        id="ps-parent-src"
                        className="select"
                        value={form.parentMode}
                        onChange={(e) => set('parentMode', e.target.value as 'window' | 'full')}
                      >
                        <option value="window">命中位置窗口</option>
                        <option value="full">父块全文</option>
                      </select>
                      <span className="help">对应 parent_inject_mode；全文超长时按上限截断</span>
                    </div>
                    <div className="field">
                      <label className="label" htmlFor="ps-parent-win">
                        窗口大小 · tokens
                      </label>
                      <input
                        id="ps-parent-win"
                        className="input num"
                        type="number"
                        min={100}
                        max={4000}
                        value={form.parentWindow}
                        onChange={(e) => set('parentWindow', Number(e.target.value) || 0)}
                      />
                      <span className="help">window 模式以命中位置为中心截取</span>
                    </div>
                    <div className="field">
                      <label className="label" htmlFor="ps-parent-max">
                        全文上限 · tokens
                      </label>
                      <input
                        id="ps-parent-max"
                        className="input num"
                        type="number"
                        min={512}
                        max={32000}
                        value={form.parentMax}
                        onChange={(e) => set('parentMax', Number(e.target.value) || 0)}
                      />
                      <span className="help">full 模式单个父块最多注入的 token 数</span>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </details>

          <div className="help row wrap" style={{ gap: 5, marginTop: 12 }}>
            <Info className="ic-sm ic" style={{ flex: 'none' }} />
            应答<b>模型与思考强度</b>在问答页右下角即时选择，无需在模板中绑定。
          </div>
        </div>

        <div className="drawer-f">
          <button type="button" className="btn" onClick={props.onClose} disabled={props.saving}>
            取消
          </button>
          <button
            type="button"
            className="btn primary"
            onClick={submit}
            disabled={Boolean(nameError || orderError) || props.saving}
            title={orderError ?? undefined}
          >
            <Save className="ic-sm ic" />
            {props.saving ? '保存中…' : '保存模板'}
          </button>
        </div>
      </div>
    </>
  )
}

function Summary({ no, title, cnt }: { no: number; title: string; cnt?: string }) {
  return (
    <summary
      style={{
        listStyle: 'none',
        cursor: 'pointer',
        userSelect: 'none',
        display: 'flex',
        alignItems: 'center',
        gap: 8,
        padding: '13px 2px',
        fontSize: 14.5,
        fontWeight: 600,
      }}
    >
      <span
        className="sec-no"
        style={{
          width: 20,
          height: 20,
          borderRadius: 5,
          flex: 'none',
          background: 'var(--primary)',
          color: 'var(--primary-fg)',
          fontFamily: 'var(--font-mono)',
          fontSize: 11,
          fontWeight: 600,
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        {no}
      </span>
      {title}
      {cnt ? (
        <span className="cnt" style={{ fontSize: 11.5, fontWeight: 400, color: 'var(--muted-fg)', marginLeft: 2 }}>
          {cnt}
        </span>
      ) : null}
      <ChevronRight className="ic-sm ic" style={{ marginLeft: 'auto', color: 'var(--muted-fg)' }} />
    </summary>
  )
}
