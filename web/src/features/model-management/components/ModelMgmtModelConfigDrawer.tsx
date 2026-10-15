/**
 * 新建/编辑 · 模型配置抽屉（大模型 / 嵌入模型 / 重排序模型共用，按 kind 差异化字段）。
 * 表单按 1 基础配置（名称/厂商/模型/BaseURL/凭据/特性）→ 2 模型参数（选中厂商、模型后
 * 自动回填的上下文/价格/维度 + 默认参数）→ 3 其他 分区；
 * - CatalogPicker：厂商 → 目录模型联动，「手动输入…」仅自定义厂商可见；
 * - 选中目录模型自动回填上下文/最大输出/价格/能力/默认参数（编辑态按 provider+model_name
 *   匹配目录条目补齐行数据不含的价格）；「手动输入…」仅自定义厂商可见；
 * - 绑定凭据（R3 显式绑定）：候选 = 同厂商（别名组）+ 注册表能力匹配的 active 凭据
 *   （ModelMgmtCredentialSelect）；需鉴权厂商必选，本地/免鉴权可不绑；
 * - 保存 = create 或 update（编辑态），成功后失效列表并 toast。
 */
import type { ReactNode } from 'react'
import { ChevronDown, Info, PlugZap } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateEmbeddingConfig,
  useCreateLlmConfig,
  useCreateRerankConfig,
  useUpdateEmbeddingConfig,
  useUpdateLlmConfig,
  useUpdateRerankConfig,
} from '@/api/generated/model-management/model-management'
import type {
  CatalogModel,
  EmbeddingConfigCreateReq,
  EmbeddingConfigView,
  LLMConfigCreateReq,
  LLMConfigView,
  RerankConfigCreateReq,
  RerankConfigView,
} from '@/api/generated/model'
import { formatPricePerMillion } from '@/lib/format'
import {
  EMBEDDING_PARAM_FIELDS,
  LLM_PARAM_FIELDS,
  RERANK_PARAM_FIELDS,
  formatTokenCount,
  matchCatalogModel,
} from '../lib/catalog'
import { CUSTOM_PROVIDER, MANUAL_MODEL, buildCatalogSnapshotCard, CatalogPicker, type CatalogPickerMode, type SnapshotCard } from './ModelMgmtCatalogPicker'
import { ModelMgmtCredentialSelect } from './ModelMgmtCredentialSelect'
import { ModelMgmtDynamicParamsForm } from './ModelMgmtDynamicParamsForm'
import { ModelMgmtDialog, ModelMgmtDrawer } from './ModelMgmtOverlay'
import { ModelMgmtSnapshotDrawer } from './ModelMgmtSnapshotDrawer'

export type ModelConfigKind = 'llm' | 'embedding' | 'rerank'

const KIND_TITLES: Record<ModelConfigKind, string> = {
  llm: '大模型配置',
  embedding: '嵌入模型配置',
  rerank: '重排序模型配置',
}

const LIST_KEYS: Record<ModelConfigKind, string> = {
  llm: '/api/v1/llm/configs',
  embedding: '/api/v1/embedding/configs',
  rerank: '/api/v1/rerank/configs',
}

/** 编辑态预填数据（父组件把三类 View 归一成该形态）。 */
export interface ModelConfigInitial {
  id: number
  name: string
  provider: string
  providerDisplayName: string
  modelName: string
  baseUrl: string
  /** R3 绑定的凭据 ID（null = 未绑定） */
  credentialId: number | null
  contextMax: string
  maxOutput: string
  inputPrice: string
  outputPrice: string
  /** 嵌入模型支持维度（多选，恒按从大到小排序） */
  dimensions: number[]
  vision: boolean
  reasoning: boolean
  json: boolean
  func: boolean
  supportedParams: string[]
  normalize: boolean
  params: Record<string, unknown>
}

interface Draft {
  name: string
  provider: string
  providerDisplayName: string
  modelId: string
  manualModelName: string
  baseUrl: string
  /** R3 绑定的凭据 ID（null = 未绑定） */
  credentialId: number | null
  description: string
  contextMax: string
  maxOutput: string
  inputPrice: string
  outputPrice: string
  dimensions: number[]
  vision: boolean
  reasoning: boolean
  json: boolean
  func: boolean
  supportedParams: string[]
  normalize: boolean
  params: Record<string, unknown>
}

function emptyDraft(): Draft {
  return {
    name: '',
    provider: 'openai',
    providerDisplayName: 'OpenAI',
    // '' = 待选：待厂商目录加载后由 CatalogPicker 自动选中首个条目并回填
    modelId: '',
    manualModelName: '',
    baseUrl: '',
    credentialId: null,
    description: '',
    contextMax: '',
    maxOutput: '',
    inputPrice: '',
    outputPrice: '',
    dimensions: [],
    vision: false,
    reasoning: false,
    json: false,
    func: false,
    supportedParams: [],
    normalize: true,
    params: {},
  }
}

function initialToDraft(init: ModelConfigInitial): Draft {
  return {
    ...emptyDraft(),
    name: init.name,
    provider: init.provider || 'custom',
    providerDisplayName: init.providerDisplayName,
    modelId: MANUAL_MODEL,
    manualModelName: init.modelName,
    baseUrl: init.baseUrl,
    credentialId: init.credentialId,
    contextMax: init.contextMax,
    maxOutput: init.maxOutput,
    inputPrice: init.inputPrice,
    outputPrice: init.outputPrice,
    dimensions: init.dimensions,
    vision: init.vision,
    reasoning: init.reasoning,
    json: init.json,
    func: init.func,
    supportedParams: init.supportedParams,
    normalize: init.normalize,
    params: init.params,
  }
}

function numOrNull(raw: string): number | null {
  const n = Number.parseFloat(raw)
  return Number.isFinite(n) ? n : null
}

function perMillionInputToPerToken(raw: string): number | null {
  const n = numOrNull(raw)
  return n === null ? null : n / 1_000_000
}

/** 抽屉分区容器（1 基础配置 → 2 模型参数 → 3 其他）。 */
function FormSection({ index, title, hint, children }: { index: number; title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="mm-sec">
      <div className="mm-sec-h">
        <span className="mm-sec-i">{index}</span>
        <span className="mm-sec-t">{title}</span>
        {hint ? <span className="mm-sec-hint">{hint}</span> : null}
      </div>
      <div className="mm-sec-b">{children}</div>
    </section>
  )
}

/** 维度统一降序（从大到小）展示与存储。 */
function sortDimsDesc(dims: number[]): number[] {
  return [...dims].sort((a, b) => b - a)
}

/**
 * 嵌入模型维度多选（chip 点选）：目录条目带 dimensions 时全部候选平铺点选，
 * 手动/目录外以「+ 添加维度」补录；列表恒按从大到小排序，
 * 「· 默认」标注运行时默认维度（目录默认值，缺省为最大维度）。
 */
function DimensionsPicker({
  value,
  suggestions,
  defaultDimension,
  onChange,
}: {
  value: number[]
  suggestions: number[]
  /** 运行时默认维度（默认参数 dimensions），用于「· 默认」标注 */
  defaultDimension?: number
  onChange: (next: number[]) => void
}) {
  const [promptOpen, setPromptOpen] = useState(false)
  const [dimInput, setDimInput] = useState('')
  /* 严格正整数（拒绝小数/负数/科学计数法），且不与已选重复 */
  const parsed = Math.trunc(Number(dimInput.trim()))
  const valid = dimInput.trim() !== '' && Number.isFinite(parsed) && parsed > 0 && String(parsed) === dimInput.trim()
  const duplicated = valid && value.includes(parsed)
  const closePrompt = () => {
    setPromptOpen(false)
    setDimInput('')
  }
  const submit = () => {
    if (!valid || duplicated) return
    onChange(sortDimsDesc([...value, parsed]))
    closePrompt()
  }
  const toggle = (dim: number) => {
    onChange(sortDimsDesc(value.includes(dim) ? value.filter((v) => v !== dim) : [...value, dim]))
  }
  const openPrompt = () => {
    setDimInput('')
    setPromptOpen(true)
  }
  const pending = suggestions.filter((d) => !value.includes(d))
  return (
    <div className="row wrap" style={{ gap: 6 }}>
      {value.map((dim) => (
        <span
          key={dim}
          className="chip on"
          role="button"
          tabIndex={0}
          title={dim === defaultDimension ? '默认维度（点击移除）' : '点击移除'}
          onClick={() => toggle(dim)}
          onKeyDown={(e) => e.key === 'Enter' && toggle(dim)}
        >
          {dim}
          {dim === defaultDimension ? ' · 默认' : ''} ×
        </span>
      ))}
      {pending.map((dim) => (
        <span
          key={dim}
          className="chip"
          role="button"
          tabIndex={0}
          title="点击选择该维度"
          onClick={() => toggle(dim)}
          onKeyDown={(e) => e.key === 'Enter' && toggle(dim)}
        >
          {dim}
        </span>
      ))}
      <span
        className="chip"
        role="button"
        tabIndex={0}
        onClick={openPrompt}
        onKeyDown={(e) => e.key === 'Enter' && openPrompt()}
      >
        + 添加维度
      </span>

      {/* 添加维度：域内风格小弹窗（替代原生 prompt），Enter 确认 / Esc 取消 */}
      <ModelMgmtDialog
        open={promptOpen}
        onClose={closePrompt}
        title="添加维度"
        label="添加维度"
        width={360}
        footer={
          <>
            <button type="button" className="btn" onClick={closePrompt}>
              取消
            </button>
            <button type="button" className="btn primary" disabled={!valid || duplicated} onClick={submit}>
              添加
            </button>
          </>
        }
      >
        <div className="field">
          <span className="label">维度</span>
          <input
            className="input"
            type="number"
            min={1}
            step={1}
            placeholder="如 1024"
            autoFocus
            value={dimInput}
            onChange={(e) => setDimInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && submit()}
          />
          <span className="help">
            {duplicated ? '该维度已在列表中' : '正整数；添加后按从大到小排序'}
          </span>
        </div>
      </ModelMgmtDialog>
    </div>
  )
}

export function ModelMgmtModelConfigDrawer({
  open,
  onClose,
  kind,
  initial,
  catalogModels = [],
}: {
  open: boolean
  onClose: () => void
  kind: ModelConfigKind
  /** 编辑态预填（null = 新建） */
  initial: ModelConfigInitial | null
  /** 目录条目（编辑态按 provider+model_name 匹配回填价格等行数据不含的字段） */
  catalogModels?: CatalogModel[]
}) {
  const editing = !!initial
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  const [snapshotOpen, setSnapshotOpen] = useState(false)
  const [selectedCatalog, setSelectedCatalog] = useState<CatalogModel | undefined>(undefined)
  const queryClient = useQueryClient()

  const createLlm = useCreateLlmConfig()
  const updateLlm = useUpdateLlmConfig()
  const createEmbedding = useCreateEmbeddingConfig()
  const updateEmbedding = useUpdateEmbeddingConfig()
  const createRerank = useCreateRerankConfig()
  const updateRerank = useUpdateRerankConfig()

  useEffect(() => {
    if (!open) return
    setOthersExpanded(false)
    if (!initial) {
      setDraft(emptyDraft())
      setSelectedCatalog(undefined)
      return
    }
    const d = initialToDraft(initial)
    if (d.provider !== CUSTOM_PROVIDER) {
      const matched = matchCatalogModel(catalogModels, initial.provider, initial.modelName)
      if (matched) {
        d.modelId = matched.id
        // 行数据不含价格：目录快照回填（空缺才补，不覆盖已存值）
        if (matched.cost?.input_per_1m != null) d.inputPrice = String(matched.cost.input_per_1m)
        if (kind === 'llm' && matched.cost?.output_per_1m != null) d.outputPrice = String(matched.cost.output_per_1m)
        if (!d.contextMax && matched.context_window != null) d.contextMax = String(matched.context_window)
        if (kind === 'llm' && !d.maxOutput && matched.max_output_tokens != null) d.maxOutput = String(matched.max_output_tokens)
        if (kind === 'embedding' && !d.dimensions.length) {
          // 行数据已存维度优先；仅行数据无维度时按目录快照回填（单值目录回退单元素）
          d.dimensions = sortDimsDesc(
            matched.dimensions?.length ? matched.dimensions : matched.dimension != null ? [matched.dimension] : [],
          )
        }
        setSelectedCatalog(matched)
      } else {
        // 目录外模型（如网关代理名）：保持手动口径，模型下拉以「（目录外）」兜底展示
        d.modelId = MANUAL_MODEL
        setSelectedCatalog(undefined)
      }
    } else {
      setSelectedCatalog(undefined)
    }
    setDraft(d)
  }, [open, initial, catalogModels, kind])

  const patch = (p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p }))

  const isCustomProvider = draft.provider === CUSTOM_PROVIDER
  const manual = draft.modelId === MANUAL_MODEL
  const catalogModel = manual ? undefined : selectedCatalog

  /* 「其他」分区：默认折叠；自定义/手动口径（目录外编辑）自动展开 */
  const [othersExpanded, setOthersExpanded] = useState(false)
  const othersOpen = manual || othersExpanded

  /* 选中目录模型 → 回填上下文/最大输出/价格/能力/默认参数；目录快照信息卡同步展示 */
  const onModelChange = (modelId: string, model: CatalogModel | undefined) => {
    setSelectedCatalog(model)
    if (modelId === MANUAL_MODEL) {
      // 自定义手动录入 / 目录外编辑态：保留已输入的模型名
      patch({ modelId })
      return
    }
    if (!model) {
      // 厂商切换后的待选态：待该厂商目录加载后由 CatalogPicker 自动选中首个
      patch({ modelId, manualModelName: '' })
      return
    }
    const inputPer1m = model.cost?.input_per_1m != null ? String(model.cost.input_per_1m) : ''
    const outputPer1m = model.cost?.output_per_1m != null ? String(model.cost.output_per_1m) : ''
    if (kind === 'llm') {
      patch({
        modelId,
        manualModelName: '',
        contextMax: model.context_window != null ? String(model.context_window) : '',
        maxOutput: model.max_output_tokens != null ? String(model.max_output_tokens) : '',
        inputPrice: inputPer1m,
        outputPrice: outputPer1m,
        vision: !!model.supports_vision,
        reasoning: !!model.supports_reasoning || !!model.reasoning,
        json: false,
        func: false,
        params: { temperature: 0.7, top_p: 1, reasoning_effort: 'medium' },
      })
    } else if (kind === 'embedding') {
      const dims = sortDimsDesc(
        model.dimensions?.length ? model.dimensions : model.dimension != null ? [model.dimension] : [],
      )
      // 默认维度优先取目录默认值（含于所选时），否则为最大维度
      const defaultDim = model.dimension != null && dims.includes(model.dimension) ? model.dimension : dims[0] ?? 1024
      patch({
        modelId,
        manualModelName: '',
        dimensions: dims,
        contextMax: model.context_window != null ? String(model.context_window) : '',
        inputPrice: inputPer1m,
        params: { batch_size: 64, dimensions: defaultDim, encoding_format: 'float' },
      })
    } else {
      patch({
        modelId,
        manualModelName: '',
        inputPrice: inputPer1m,
        params: { top_n: 50, return_documents: false },
      })
    }
  }

  /* 快照信息卡：目录优先，手动/自定义用抽屉值拼装 */
  const snapshot: SnapshotCard = useMemo(() => {
    if (catalogModel) return buildCatalogSnapshotCard(catalogModel, kind)
    const perTok = (raw: string) => formatPricePerMillion(perMillionInputToPerToken(raw))
    if (kind === 'llm') {
      return {
        modelKey: `${isCustomProvider ? 'custom' : draft.provider}/${draft.manualModelName || 'model'}`,
        title: draft.manualModelName || '手动输入模型',
        from: '手动录入（source=manual 口径，随本地配置存储）',
        kvs: [
          { k: '最大输入', v: formatTokenCount(numOrNull(draft.contextMax)) },
          { k: '最大输出', v: formatTokenCount(numOrNull(draft.maxOutput)) },
          { k: '输入价', v: perTok(draft.inputPrice) },
          { k: '输出价', v: perTok(draft.outputPrice) },
        ],
        costNote: '价格按 /1M 输入（目录带出时随目录货币 $/¥；手动录入默认 $）',
        capabilityFlags: { vision: draft.vision, reasoning: draft.reasoning, json: draft.json, func: draft.func },
        params: draft.supportedParams,
      }
    }
    if (kind === 'embedding') {
      return {
        modelKey: `${isCustomProvider ? 'custom' : draft.provider}/${draft.manualModelName || 'model'}`,
        title: draft.manualModelName || '手动输入模型',
        from: '手动录入（source=manual 口径，随本地配置存储）',
        kvs: [
          { k: '维度', v: draft.dimensions.length ? draft.dimensions.join(' / ') : '—' },
          { k: '最大输入', v: formatTokenCount(numOrNull(draft.contextMax)) },
          { k: '输入价', v: perTok(draft.inputPrice) },
        ],
        costNote: '价格按 /1M 输入（目录带出时随目录货币 $/¥；手动录入默认 $）',
        params: ['dimensions', 'encoding_format'],
      }
    }
    return {
      modelKey: `${isCustomProvider ? 'custom' : draft.provider}/${draft.manualModelName || 'model'}`,
      title: draft.manualModelName || '手动输入模型',
      from: '手动录入（source=manual 口径，随本地配置存储）',
      kvs: [
        { k: '默认 top_n', v: draft.params.top_n != null ? String(draft.params.top_n) : '—' },
        { k: '输入价（次序）', v: perTok(draft.inputPrice) },
        { k: '最大输入', v: formatTokenCount(numOrNull(draft.contextMax)) },
      ],
      costNote: '价格按 /1M 输入（目录带出时随目录货币 $/¥；手动录入默认 $）',
      params: ['top_n', 'return_documents'],
    }
  }, [catalogModel, kind, draft, isCustomProvider])

  const modelName = manual ? draft.manualModelName.trim() : draft.modelId
  const providerId = isCustomProvider ? 'custom' : draft.provider

  const saving =
    createLlm.isPending ||
    updateLlm.isPending ||
    createEmbedding.isPending ||
    updateEmbedding.isPending ||
    createRerank.isPending ||
    updateRerank.isPending

  const save = async () => {
    if (!draft.name.trim()) {
      toast.error('请填写配置名称')
      return
    }
    if (!modelName) {
      toast.error(kind === 'llm' ? '请选择或输入模型' : '请选择或输入模型名')
      return
    }
    const displayName = draft.providerDisplayName || providerId
    let savedId: number | null = null
    try {
      if (kind === 'llm') {
        const payload: LLMConfigCreateReq = {
          provider: providerId,
          provider_display_name: displayName,
          model_name: modelName,
          model_display_name: draft.name.trim(),
          model_type: 'chat',
          description: draft.description || null,
          base_url: draft.baseUrl || null,
          credential_id: draft.credentialId,
          supports_reasoning: draft.reasoning,
          supports_streaming: true,
          supports_vision: draft.vision,
          supports_function: draft.func,
          context_window: numOrNull(draft.contextMax),
          max_input_tokens: numOrNull(draft.contextMax),
          max_output_tokens: numOrNull(draft.maxOutput),
          default_parameters: draft.params,
          provider_extra: draft.json ? { supports_json_output: true } : undefined,
          is_enabled: true,
        }
        if (editing && initial) {
          const resp = await updateLlm.mutateAsync({ id: initial.id, data: payload })
          savedId = resp.data.id ?? initial.id
        } else {
          const resp = await createLlm.mutateAsync({ data: payload })
          savedId = resp.data.id ?? null
        }
      } else if (kind === 'embedding') {
        const dims = sortDimsDesc(Array.from(new Set(draft.dimensions.filter((v) => Number.isFinite(v) && v > 0))))
        const payload: EmbeddingConfigCreateReq = {
          provider: providerId,
          provider_display_name: displayName,
          model_name: modelName,
          model_display_name: draft.name.trim(),
          description: draft.description || null,
          dimensions: dims.length ? dims : undefined,
          max_input_length: numOrNull(draft.contextMax),
          base_url: draft.baseUrl || null,
          credential_id: draft.credentialId,
          model_config_extra: { normalize: draft.normalize, ...draft.params },
          is_enabled: true,
        }
        if (editing && initial) {
          const resp = await updateEmbedding.mutateAsync({ id: initial.id, data: payload })
          savedId = resp.data.id ?? initial.id
        } else {
          const resp = await createEmbedding.mutateAsync({ data: payload })
          savedId = resp.data.id ?? null
        }
      } else {
        const payload: RerankConfigCreateReq = {
          provider: providerId,
          provider_display_name: displayName,
          model_name: modelName,
          model_display_name: draft.name.trim(),
          description: draft.description || null,
          base_url: draft.baseUrl || null,
          credential_id: draft.credentialId,
          parameters: { ...draft.params },
          is_enabled: true,
        }
        if (editing && initial) {
          const resp = await updateRerank.mutateAsync({ id: initial.id, data: payload })
          savedId = resp.data.id ?? initial.id
        } else {
          const resp = await createRerank.mutateAsync({ data: payload })
          savedId = resp.data.id ?? null
        }
      }
      await queryClient.invalidateQueries({ queryKey: [LIST_KEYS[kind]] })
      toast.success(`${editing ? '已保存' : '已创建'}：${draft.name.trim()}`)
      onClose()
    } catch {
      /* 全局 onError 已 toast；此处仅保持抽屉打开供修正 */
    }
  }

  const paramsFields = kind === 'llm' ? LLM_PARAM_FIELDS : kind === 'embedding' ? EMBEDDING_PARAM_FIELDS : RERANK_PARAM_FIELDS

  return (
    <>
      <ModelMgmtDrawer
        open={open}
        onClose={onClose}
        wide
        title={`${editing ? '编辑' : '新建'}${KIND_TITLES[kind]}`}
        footer={
          <>
            <button type="button" className="btn" onClick={onClose}>
              取消
            </button>
            <button type="button" className="btn primary" disabled={saving} onClick={() => void save()}>
              {saving ? <PlugZap className="ic ic-sm ic-spin" /> : <PlugZap className="ic ic-sm" />}
              测试并保存
            </button>
          </>
        }
      >
        {/* 1 基础信息：名称 / 厂商 / 模型 / BaseURL / 特性 */}
        <FormSection index={1} title="基础信息" hint="名称 · 厂商 · 模型 · BaseURL · 特性">
          <div className="field">
            <span className="label">
              配置名称 <span className="req">*</span>
            </span>
            <input
              className="input"
              placeholder={kind === 'llm' ? '如：OpenAI 生产主力' : kind === 'embedding' ? '如：硅基 bge-m3' : '如：硅基重排主力'}
              value={draft.name}
              onChange={(e) => patch({ name: e.target.value })}
            />
          </div>

          <CatalogPicker
            mode={kind as CatalogPickerMode}
            provider={draft.provider}
            onProviderChange={(provider, displayName) => patch({ provider, providerDisplayName: displayName })}
            onApiBaseChange={(apiBase) => patch({ baseUrl: apiBase })}
            modelId={draft.modelId}
            onModelChange={onModelChange}
            manualModelName={draft.manualModelName}
            onOpenFullSnapshot={() => setSnapshotOpen(true)}
          />

          {/* 手动口径模型名：仅自定义厂商 / 目录外编辑态展示 */}
          {manual ? (
            <div className="field">
              <span className="label">
                model_name <span className="req">*</span>
              </span>
              <input
                className="input mono"
                placeholder={kind === 'llm' ? 'my-model-v1' : kind === 'embedding' ? 'bge-m3' : 'bge-reranker-v2-m3'}
                value={draft.manualModelName}
                onChange={(e) => patch({ manualModelName: e.target.value })}
              />
              <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                model_key 将归一化为 <code>{`${providerId}/${draft.manualModelName || 'my-model-v1'}`}</code>
              </div>
            </div>
          ) : null}

          <div className="field">
            <span className="label">Base URL</span>
            <input
              className="input mono"
              placeholder={kind === 'embedding' ? 'https://api.siliconflow.cn/v1' : 'https://api.openai.com/v1'}
              value={draft.baseUrl}
              onChange={(e) => patch({ baseUrl: e.target.value })}
            />
            <span className="help">选择厂商后自动带出，可改 · 兼容网关（Azure / 火山方舟 / one-api）直接填即可</span>
          </div>

          <ModelMgmtCredentialSelect
            kind={kind}
            provider={providerId}
            value={draft.credentialId}
            onChange={(credentialId) => patch({ credentialId })}
          />

          {kind === 'llm' ? (
            <div className="field">
              <span className="label">特性</span>
              <div className="row wrap" style={{ gap: 14 }}>
                <label className="chk">
                  <input type="checkbox" className="checkbox" checked={draft.reasoning} onChange={(e) => patch({ reasoning: e.target.checked })} />
                  深度思考
                </label>
                <label className="chk">
                  <input type="checkbox" className="checkbox" checked={draft.vision} onChange={(e) => patch({ vision: e.target.checked })} />
                  视觉
                </label>
                <label className="chk">
                  <input type="checkbox" className="checkbox" checked={draft.json} onChange={(e) => patch({ json: e.target.checked })} />
                  JSON 输出
                </label>
                <label className="chk">
                  <input type="checkbox" className="checkbox" checked={draft.func} onChange={(e) => patch({ func: e.target.checked })} />
                  工具调用
                </label>
              </div>
              <span className="help">选中目录模型后按目录快照自动勾选，可改</span>
            </div>
          ) : null}
        </FormSection>

        {/* 2 模型参数：厂商/模型回填的元信息（同组一行）+ 默认参数 */}
        <FormSection index={2} title="模型参数" hint="选中厂商、模型后自动回填，可改">
          <div
            className="form-grid"
            style={{ gridTemplateColumns: `repeat(${kind === 'llm' ? 4 : kind === 'embedding' ? 2 : 2}, minmax(0, 1fr))`, marginBottom: 8 }}
          >
            {kind === 'llm' ? (
              <>
                <div>
                  <span className="label">最大输入（tokens）</span>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    value={draft.contextMax}
                    onChange={(e) => patch({ contextMax: e.target.value })}
                  />
                </div>
                <div>
                  <span className="label">最大输出（tokens）</span>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    value={draft.maxOutput}
                    onChange={(e) => patch({ maxOutput: e.target.value })}
                  />
                </div>
              </>
            ) : null}
            {kind === 'embedding' ? (
              <div>
                <span className="label">最大输入（tokens）</span>
                <input
                  className="input"
                  type="number"
                  min={1}
                  value={draft.contextMax}
                  onChange={(e) => patch({ contextMax: e.target.value })}
                />
              </div>
            ) : null}
            <div>
              <span className="label">输入价（$/1M）</span>
              <input
                className="input"
                type="number"
                step="0.01"
                min={0}
                value={draft.inputPrice}
                onChange={(e) => patch({ inputPrice: e.target.value })}
              />
            </div>
            {kind === 'llm' ? (
              <div>
                <span className="label">输出价（$/1M）</span>
                <input
                  className="input"
                  type="number"
                  step="0.01"
                  min={0}
                  value={draft.outputPrice}
                  onChange={(e) => patch({ outputPrice: e.target.value })}
                />
              </div>
            ) : null}
          </div>
          {kind === 'embedding' ? (
            <div className="field" style={{ marginBottom: 12 }}>
              <span className="label">维度</span>
              <DimensionsPicker
                value={draft.dimensions}
                suggestions={catalogModel?.dimensions ?? []}
                defaultDimension={
                  Number.isFinite(Number(draft.params.dimensions)) ? Number(draft.params.dimensions) : undefined
                }
                onChange={(dims) => {
                  const sorted = sortDimsDesc(dims)
                  // 默认参数 dimensions 跟随「· 默认」标注：仍选中则保持，否则取最大维度
                  const prev = Number(draft.params.dimensions)
                  const nextDefault = Number.isFinite(prev) && sorted.includes(prev) ? prev : sorted[0] ?? draft.params.dimensions
                  patch({ dimensions: sorted, params: { ...draft.params, dimensions: nextDefault } })
                }}
              />
              <span className="help">
                多选：点选目录支持的维度，可「+ 添加维度」自定义；维度按从大到小排序，「· 默认」为运行时建库使用的默认维度
              </span>
            </div>
          ) : null}
          <div className="muted" style={{ fontSize: 12, marginBottom: 12 }}>
            价格以 $ / 1M tokens 计；后端按 per-token 存储，提交时自动换算（$2.50/1M = $0.0000025/token）
          </div>

          {kind === 'embedding' ? (
            <div className="field" style={{ marginBottom: 12 }}>
              <span className="label">归一化</span>
              <div className="row">
                <input
                  type="checkbox"
                  className="switch"
                  checked={draft.normalize}
                  aria-label="向量 L2 归一化"
                  onChange={(e) => patch({ normalize: e.target.checked })}
                />
                <span className="muted" style={{ fontSize: '12.5px' }}>
                  对输出向量做 L2 归一化（内积检索 = 余弦相似度）
                </span>
              </div>
            </div>
          ) : null}

          <div className="field">
            <span className="label">默认参数</span>
            <ModelMgmtDynamicParamsForm
              fields={paramsFields}
              values={draft.params}
              columns={kind === 'rerank' ? 2 : 3}
              onChange={(params) => patch({ params })}
            />
          </div>
        </FormSection>

        {/* 3 其他（凭据无需选择：运行时按厂商自动匹配，管理入口在「凭据库」页）；
            默认折叠，仅自定义/手动口径（或手动展开）时展示 */}
        <FormSection index={3} title="其他" hint="自定义模型的进阶字段 · 默认可跳过">
          {othersOpen ? (
            <>
              {kind === 'llm' && manual ? (
                <div className="field" style={{ marginBottom: 12 }}>
                  <span className="label">支持参数</span>
                  <div className="row wrap" style={{ gap: 6 }}>
                    {draft.supportedParams.map((p) => (
                      <span
                        key={p}
                        className="chip on"
                        role="button"
                        tabIndex={0}
                        onClick={() => patch({ supportedParams: draft.supportedParams.filter((x) => x !== p) })}
                        onKeyDown={(e) => e.key === 'Enter' && patch({ supportedParams: draft.supportedParams.filter((x) => x !== p) })}
                      >
                        {p} ×
                      </span>
                    ))}
                    <span
                      className="chip"
                      role="button"
                      tabIndex={0}
                      onClick={() => {
                        const n = window.prompt('参数名（对齐 supported_openai_params）：')
                        const t = n?.trim()
                        if (t && !draft.supportedParams.includes(t)) {
                          patch({ supportedParams: [...draft.supportedParams, t] })
                        }
                      }}
                      onKeyDown={(e) => {
                        if (e.key !== 'Enter') return
                        const n = window.prompt('参数名（对齐 supported_openai_params）：')
                        const t = n?.trim()
                        if (t && !draft.supportedParams.includes(t)) {
                          patch({ supportedParams: [...draft.supportedParams, t] })
                        }
                      }}
                    >
                      + 添加参数
                    </span>
                  </div>
                  <span className="help">输入参数名回车添加，对齐 supported_openai_params</span>
                </div>
              ) : null}
              {kind === 'llm' && manual ? (
                <div className="callout info" style={{ marginBottom: 12 }}>
                  <Info className="ic" style={{ color: 'var(--info)' }} />
                  <span>
                    目录手工条目写入端点待后端契约提供；当前手动模型字段随本地配置保存，价格仅作展示参考（sync_model_catalog · source=manual）
                  </span>
                </div>
              ) : null}
              <div className="callout info">
                <Info className="ic" style={{ color: 'var(--info)' }} />
                <span>目录数据仅为默认值来源快照，运行时以本地配置为准；上下文与价格留空不影响运行。</span>
              </div>
            </>
          ) : (
            <button type="button" className="btn ghost sm" onClick={() => setOthersExpanded(true)}>
              <ChevronDown className="ic ic-sm" />
              展开其他设置
            </button>
          )}
        </FormSection>
      </ModelMgmtDrawer>

      <ModelMgmtSnapshotDrawer
        open={snapshotOpen}
        onClose={() => setSnapshotOpen(false)}
        mode={kind}
        modelKey={catalogModel?.model_key}
        fallback={snapshot}
        onRefill={() => {
          if (catalogModel) onModelChange(catalogModel.id, catalogModel)
          toast.success(`已按 ${snapshot.title} 快照回填默认参数`)
        }}
      />
    </>
  )
}

/** LLM 行 → 编辑预填 */
export function llmRowToInitial(row: LLMConfigView): ModelConfigInitial {
  return {
    id: row.id,
    name: row.model_display_name,
    provider: row.provider,
    providerDisplayName: row.provider_display_name,
    modelName: row.model_name,
    baseUrl: row.base_url ?? '',
    credentialId: row.credential_id ?? null,
    contextMax: row.max_input_tokens != null ? String(row.max_input_tokens) : row.context_window != null ? String(row.context_window) : '',
    maxOutput: row.max_output_tokens != null ? String(row.max_output_tokens) : '',
    inputPrice: '',
    outputPrice: '',
    dimensions: [],
    vision: !!row.supports_vision,
    reasoning: !!row.supports_reasoning,
    json: !!(row.provider_extra as Record<string, unknown> | undefined)?.supports_json_output,
    func: !!row.supports_function,
    supportedParams: Object.keys(row.default_parameters ?? {}),
    normalize: true,
    params: { ...(row.default_parameters ?? {}) },
  }
}

/** Embedding 行 → 编辑预填（dimensions 全量回显，统一从大到小排序） */
export function embeddingRowToInitial(row: EmbeddingConfigView): ModelConfigInitial {
  const extra = (row.model_config_extra ?? {}) as Record<string, unknown>
  const dims = sortDimsDesc((row.dimensions ?? []).filter((v) => Number.isFinite(v) && v > 0))
  return {
    id: row.id,
    name: row.model_display_name,
    provider: row.provider,
    providerDisplayName: row.provider_display_name,
    modelName: row.model_name,
    baseUrl: row.base_url ?? '',
    credentialId: row.credential_id ?? null,
    contextMax: row.max_input_length != null ? String(row.max_input_length) : '',
    maxOutput: '',
    inputPrice: '',
    outputPrice: '',
    dimensions: dims,
    vision: false,
    reasoning: false,
    json: false,
    func: false,
    supportedParams: [],
    normalize: extra.normalize !== false,
    params: {
      batch_size: extra.batch_size ?? 64,
      dimensions: extra.dimensions ?? dims[0] ?? 1024,
      encoding_format: extra.encoding_format ?? 'float',
    },
  }
}

/** Rerank 行 → 编辑预填 */
export function rerankRowToInitial(row: RerankConfigView): ModelConfigInitial {
  return {
    id: row.id,
    name: row.model_display_name,
    provider: row.provider,
    providerDisplayName: row.provider_display_name,
    modelName: row.model_name,
    baseUrl: row.base_url ?? '',
    credentialId: row.credential_id ?? null,
    contextMax: '',
    maxOutput: '',
    inputPrice: '',
    outputPrice: '',
    dimensions: [],
    vision: false,
    reasoning: false,
    json: false,
    func: false,
    supportedParams: [],
    normalize: true,
    params: {
      top_n: row.parameters?.top_n ?? 50,
      return_documents: row.parameters?.return_documents ?? false,
    },
  }
}
