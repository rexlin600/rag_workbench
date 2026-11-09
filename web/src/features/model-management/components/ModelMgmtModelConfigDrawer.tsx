/**
 * 新建/编辑 · 模型配置抽屉（大模型 / 嵌入模型 / 重排序模型共用，按 kind 差异化字段）。
 * 表单按 1 基础配置（名称/厂商/模型名/BaseURL/凭据/特性）→ 2 模型参数（手动填写的
 * 上下文/维度 + 默认参数）→ 3 其他 分区；
 * - CatalogPicker：厂商下拉（厂商管理表）只自动带出展示名与 BaseURL；
 * - 模型名称、上下文、维度、能力位、默认参数全部用户手动填写（厂商数据重构：
 *   内置模型目录同步已下线，不再自动回填模型参数）；
 * - 绑定凭据（R3 显式绑定）：候选 = 同厂商（别名组）active 凭据，绑定可选；
 * - 保存 = create 或 update（编辑态），成功后失效列表并 toast。
 */
import type { ReactNode } from 'react'
import { Database, Info, PlugZap, Settings2, SlidersHorizontal, type LucideIcon } from 'lucide-react'
import { FormCard, Pill } from '@/components/form-kit'
import { useEffect, useState } from 'react'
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
  EmbeddingConfigCreateReq,
  EmbeddingConfigView,
  LLMConfigCreateReq,
  LLMConfigView,
  RerankConfigCreateReq,
  RerankConfigView,
} from '@/api/generated/model'
import {
  EMBEDDING_PARAM_FIELDS,
  LLM_PARAM_FIELDS,
  RERANK_PARAM_FIELDS,
} from '../lib/catalog'
import { refreshKbOptions } from '@/lib/kbCache'
import { CUSTOM_PROVIDER, CatalogPicker, type CatalogPickerMode } from './ModelMgmtCatalogPicker'
import { ModelMgmtCredentialSelect } from './ModelMgmtCredentialSelect'
import { ModelMgmtDynamicParamsForm } from './ModelMgmtDynamicParamsForm'
import { ModelMgmtDialog, ModelMgmtDrawer } from './ModelMgmtOverlay'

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
  /** 模型名称（全部手动填写） */
  modelName: string
  baseUrl: string
  /** R3 绑定的凭据 ID（null = 未绑定） */
  credentialId: number | null
  description: string
  contextMax: string
  maxOutput: string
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
    modelName: '',
    baseUrl: '',
    credentialId: null,
    description: '',
    contextMax: '',
    maxOutput: '',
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
    modelName: init.modelName,
    baseUrl: init.baseUrl,
    credentialId: init.credentialId,
    contextMax: init.contextMax,
    maxOutput: init.maxOutput,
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

/** 抽屉分节卡（基础信息 → 模型参数 → 其他），统一走共享 FormCard。 */
function FormSection({ icon, title, hint, defaultOpen, children }: { icon: LucideIcon; title: string; hint?: string; defaultOpen?: boolean; children: ReactNode }) {
  return (
    <FormCard icon={icon} title={title} defaultOpen={defaultOpen} meta={hint ? <Pill>{hint}</Pill> : undefined}>
      {children}
    </FormCard>
  )
}

/** 维度统一降序（从大到小）展示与存储。 */
function sortDimsDesc(dims: number[]): number[] {
  return [...dims].sort((a, b) => b - a)
}

/**
 * 嵌入模型维度多选（chip 点选）：已选维度平铺点选，「+ 添加维度」手动补录；
 * 列表恒按从大到小排序，「· 默认」标注运行时默认维度（缺省为最大维度）。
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
}: {
  open: boolean
  onClose: () => void
  kind: ModelConfigKind
  /** 编辑态预填（null = 新建） */
  initial: ModelConfigInitial | null
}) {
  const editing = !!initial
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  /* 支持参数 · 原地添加：点击「+ 添加参数」在原位展开输入框（替代原生 prompt） */
  const [paramAdding, setParamAdding] = useState(false)
  const [paramInput, setParamInput] = useState('')
  const queryClient = useQueryClient()

  const createLlm = useCreateLlmConfig()
  const updateLlm = useUpdateLlmConfig()
  const createEmbedding = useCreateEmbeddingConfig()
  const updateEmbedding = useUpdateEmbeddingConfig()
  const createRerank = useCreateRerankConfig()
  const updateRerank = useUpdateRerankConfig()

  useEffect(() => {
    if (!open) return
    setDraft(initial ? initialToDraft(initial) : emptyDraft())
    setParamAdding(false)
    setParamInput('')
  }, [open, initial])

  const patch = (p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p }))

  /** 原地添加支持参数：回车确认（去重），Esc 或失焦取消 */
  const closeParamInput = () => {
    setParamAdding(false)
    setParamInput('')
  }
  const submitParamInput = () => {
    const t = paramInput.trim()
    if (!t) return
    if (draft.supportedParams.includes(t)) {
      toast.error(`参数 ${t} 已存在`)
      return
    }
    patch({ supportedParams: [...draft.supportedParams, t] })
    closeParamInput()
  }

  const isCustomProvider = draft.provider === CUSTOM_PROVIDER

  const modelName = draft.modelName.trim()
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
          await updateLlm.mutateAsync({ id: initial.id, data: payload })
        } else {
          await createLlm.mutateAsync({ data: payload })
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
          await updateEmbedding.mutateAsync({ id: initial.id, data: payload })
        } else {
          await createEmbedding.mutateAsync({ data: payload })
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
          await updateRerank.mutateAsync({ id: initial.id, data: payload })
        } else {
          await createRerank.mutateAsync({ data: payload })
        }
      }
      await queryClient.invalidateQueries({ queryKey: [LIST_KEYS[kind]] })
      // 知识库设置下拉（嵌入/LLM/重排模型）读 config-options 聚合键，一并失效
      refreshKbOptions(queryClient)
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
        cards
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
        <FormSection icon={Database} title="基础信息" hint="名称 · 厂商 · 模型 · BaseURL · 特性">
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
          />

          <div className="field">
            <span className="label">
              模型名称 <span className="req">*</span>
            </span>
            <input
              className="input mono"
              placeholder={kind === 'llm' ? '如 gpt-4o / qwen-plus / my-model-v1' : kind === 'embedding' ? '如 text-embedding-v4 / bge-m3' : '如 gte-rerank-v2'}
              value={draft.modelName}
              onChange={(e) => patch({ modelName: e.target.value })}
            />
            <span className="help">按厂商官方文档手动填写模型标识；model_key 归一化为 <code>{`${providerId}/${draft.modelName || 'model'}`}</code></span>
          </div>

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
              <span className="help">按模型实际能力手动勾选</span>
            </div>
          ) : null}
        </FormSection>

        {/* 2 模型参数：全部手动填写（按厂商官方文档），留空不影响运行 */}
        <FormSection icon={SlidersHorizontal} title="模型参数" hint="手动填写，留空不影响运行">
          <div className={kind === 'llm' ? 'form-grid c2' : 'form-grid c1'}>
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
          </div>
          {kind === 'embedding' ? (
            <div className="field">
              <span className="label">维度</span>
              <DimensionsPicker
                value={draft.dimensions}
                suggestions={[]}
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
                手动添加模型支持的维度；维度按从大到小排序，「· 默认」为运行时建库使用的默认维度
              </span>
            </div>
          ) : null}
          {kind === 'embedding' ? (
            <div className="field">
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

        {/* 3 其他（凭据无需选择：运行时按厂商自动匹配，管理入口在「凭据库」页）；默认折叠 */}
        <FormSection icon={Settings2} title="其他" hint="进阶字段 · 默认可跳过" defaultOpen={false}>
          {kind === 'llm' ? (
            <div className="field">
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
                {paramAdding ? (
                  <input
                    className="input mono"
                    style={{ width: 180, height: 24, fontSize: 12, borderRadius: 999 }}
                    autoFocus
                    aria-label="新增支持参数名"
                    placeholder="参数名，如 response_format"
                    /* 在场标记：抽屉层（Radix 捕获段守卫）据此截停 Esc，只取消本输入框而不关抽屉 */
                    data-inline-escape=""
                    value={paramInput}
                    onChange={(e) => setParamInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') submitParamInput()
                      else if (e.key === 'Escape') closeParamInput()
                    }}
                    onBlur={closeParamInput}
                  />
                ) : (
                  <span
                    className="chip"
                    role="button"
                    tabIndex={0}
                    onClick={() => setParamAdding(true)}
                    onKeyDown={(e) => e.key === 'Enter' && setParamAdding(true)}
                  >
                    + 添加参数
                  </span>
                )}
              </div>
              <span className="help">输入参数名回车添加，对齐 supported_openai_params</span>
            </div>
          ) : null}
          <div className="note tip">
            <Info aria-hidden />
            上下文、维度、能力位等参数按厂商官方文档手动填写，运行时以本配置为准；留空不影响运行。
          </div>
        </FormSection>
      </ModelMgmtDrawer>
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
