/**
 * 新建/编辑 · 模型配置抽屉（大模型 / 嵌入模型 / 重排序模型共用，按 kind 差异化字段）。
 * - CatalogPicker：厂商 → 目录模型联动，选中自动带出价格/上下文/能力/支持参数；「手动输入…」兜底；
 * - 凭据下拉取自凭据库，保存后通过 PUT /credentials/{id}/bindings 完成绑定；
 * - 保存 = create 或 update（编辑态），成功后失效列表并 toast。
 */
import { Link } from 'react-router'
import { Info, KeyRound, PlugZap } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  getGetCredentialBindingsQueryOptions,
  useCreateEmbeddingConfig,
  useCreateLlmConfig,
  useCreateRerankConfig,
  useListCredentials,
  useUpdateCredentialBindings,
  useUpdateEmbeddingConfig,
  useUpdateLlmConfig,
  useUpdateRerankConfig,
} from '@/api/generated/model-management/model-management'
import type {
  CatalogModel,
  Credential,
  CredentialBinding,
  CredentialBindingsUpdateItemsItem,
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
} from '../lib/catalog'
import { CUSTOM_PROVIDER, MANUAL_MODEL, buildCatalogSnapshotCard, CatalogPicker, type CatalogPickerMode, type SnapshotCard } from './ModelMgmtCatalogPicker'
import { ModelMgmtDynamicParamsForm } from './ModelMgmtDynamicParamsForm'
import { ModelMgmtDrawer } from './ModelMgmtOverlay'
import { ModelMgmtSnapshotDrawer } from './ModelMgmtSnapshotDrawer'

export type ModelConfigKind = 'llm' | 'embedding' | 'rerank'

const KIND_TITLES: Record<ModelConfigKind, string> = {
  llm: '大模型配置',
  embedding: '嵌入模型配置',
  rerank: '重排序模型配置',
}

const BIND_CONFIG_TYPE: Record<ModelConfigKind, 'llm' | 'embedding' | 'rerank'> = {
  llm: 'llm',
  embedding: 'embedding',
  rerank: 'rerank',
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
  credentialId: number | null
  contextMax: string
  maxOutput: string
  inputPrice: string
  outputPrice: string
  dimension: string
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
  credentialId: string
  description: string
  contextMax: string
  maxOutput: string
  inputPrice: string
  outputPrice: string
  dimension: string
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
    modelId: MANUAL_MODEL,
    manualModelName: '',
    baseUrl: '',
    credentialId: '',
    description: '',
    contextMax: '',
    maxOutput: '',
    inputPrice: '',
    outputPrice: '',
    dimension: '',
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
    credentialId: init.credentialId != null ? String(init.credentialId) : '',
    contextMax: init.contextMax,
    maxOutput: init.maxOutput,
    inputPrice: init.inputPrice,
    outputPrice: init.outputPrice,
    dimension: init.dimension,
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
  const [snapshotOpen, setSnapshotOpen] = useState(false)
  const [selectedCatalog, setSelectedCatalog] = useState<CatalogModel | undefined>(undefined)
  const queryClient = useQueryClient()

  const credentialsQuery = useListCredentials({ page: 1, size: 100 })
  const credentials: Credential[] = credentialsQuery.data?.data?.items ?? []
  const bindMutation = useUpdateCredentialBindings()

  const createLlm = useCreateLlmConfig()
  const updateLlm = useUpdateLlmConfig()
  const createEmbedding = useCreateEmbeddingConfig()
  const updateEmbedding = useUpdateEmbeddingConfig()
  const createRerank = useCreateRerankConfig()
  const updateRerank = useUpdateRerankConfig()

  useEffect(() => {
    if (open) {
      setDraft(initial ? initialToDraft(initial) : emptyDraft())
      setSelectedCatalog(undefined)
    }
  }, [open, initial])

  const patch = (p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p }))

  const isCustomProvider = draft.provider === CUSTOM_PROVIDER
  const manual = draft.modelId === MANUAL_MODEL
  const catalogModel = manual ? undefined : selectedCatalog

  /* 选中目录模型 → 带出上下文/能力/默认参数 */
  const onModelChange = (modelId: string, model: CatalogModel | undefined) => {
    setSelectedCatalog(model)
    if (modelId === MANUAL_MODEL || !model) {
      patch({ modelId, manualModelName: '' })
      return
    }
    if (kind === 'llm') {
      patch({
        modelId,
        manualModelName: '',
        contextMax: model.context_window != null ? String(model.context_window) : '',
        maxOutput: model.max_output_tokens != null ? String(model.max_output_tokens) : '',
        vision: !!model.supports_vision,
        reasoning: !!model.supports_reasoning || !!model.reasoning,
        json: false,
        func: false,
        params: { temperature: 0.7, top_p: 1, reasoning_effort: 'medium' },
      })
    } else if (kind === 'embedding') {
      patch({
        modelId,
        manualModelName: '',
        dimension: model.dimension != null ? String(model.dimension) : '',
        contextMax: model.context_window != null ? String(model.context_window) : '',
        params: { batch_size: 64, dimensions: model.dimension ?? 1024, encoding_format: 'float' },
      })
    } else {
      patch({
        modelId,
        manualModelName: '',
        contextMax: model.context_window != null ? String(model.context_window) : '',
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
        costNote: '价格以 $/1M 输入；后端按 per-token 存储，提交时自动换算',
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
          { k: '维度', v: draft.dimension || '—' },
          { k: '最大输入', v: formatTokenCount(numOrNull(draft.contextMax)) },
          { k: '输入价', v: perTok(draft.inputPrice) },
        ],
        costNote: '价格以 $/1M 输入；后端按 per-token 存储，提交时自动换算',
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
      costNote: '价格以 $/1M 输入；后端按 per-token 存储，提交时自动换算',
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
    updateRerank.isPending ||
    bindMutation.isPending

  /** 保存后绑定凭据：读该凭据当前绑定清单 → 替换/追加本配置行 → PUT 整体回写。 */
  const bindCredential = async (configId: number) => {
    const credId = Number(draft.credentialId)
    if (!Number.isFinite(credId) || credId <= 0) return
    const current = await queryClient.fetchQuery(getGetCredentialBindingsQueryOptions(credId))
    const items: CredentialBindingsUpdateItemsItem[] = (current.data.items ?? []).map((it: CredentialBinding) =>
      it.config_type === BIND_CONFIG_TYPE[kind] && it.config_id === configId
        ? { config_type: it.config_type, config_id: it.config_id, credential_id: credId }
        : { config_type: it.config_type, config_id: it.config_id, credential_id: it.credential_id },
    )
    if (!items.some((it) => it.config_type === BIND_CONFIG_TYPE[kind] && it.config_id === configId)) {
      items.push({ config_type: BIND_CONFIG_TYPE[kind], config_id: configId, credential_id: credId })
    }
    await bindMutation.mutateAsync({ id: credId, data: { items } })
  }

  const save = async () => {
    if (!draft.name.trim()) {
      toast.error('请填写配置名称')
      return
    }
    if (!modelName) {
      toast.error(kind === 'llm' ? '请选择或输入模型' : '请选择或输入模型名')
      return
    }
    if (!draft.credentialId) {
      toast.error('请选择凭据（取自凭据库）')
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
          api_key_env: null,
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
        const dims = numOrNull(draft.dimension)
        const payload: EmbeddingConfigCreateReq = {
          provider: providerId,
          provider_display_name: displayName,
          model_name: modelName,
          model_display_name: draft.name.trim(),
          description: draft.description || null,
          dimensions: dims != null ? [dims] : undefined,
          max_input_length: numOrNull(draft.contextMax),
          base_url: draft.baseUrl || null,
          api_key_env: null,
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
          api_key_env: null,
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
      if (savedId != null) await bindCredential(savedId)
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
          snapshot={snapshot}
          onOpenFullSnapshot={() => setSnapshotOpen(true)}
        />

        {/* 自定义模型字段（厂商=自定义 或 模型=手动输入 时展开） */}
        {(isCustomProvider || manual) && (
          <div className="cond-block">
            <div className="spread" style={{ marginBottom: 10 }}>
              <span className="cond-t">自定义模型字段</span>
              <span className="muted" style={{ fontSize: 12 }}>
                厂商 = 自定义，或模型 = 手动输入 时展开
              </span>
            </div>
            {kind === 'llm' ? (
              <>
                <div className="form-grid" style={{ gridTemplateColumns: '2fr 1fr 1fr', marginBottom: 10 }}>
                  <div>
                    <span className="label">
                      model_name <span className="req">*</span>
                    </span>
                    <input
                      className="input mono"
                      placeholder="my-model-v1"
                      value={draft.manualModelName}
                      onChange={(e) => patch({ manualModelName: e.target.value })}
                    />
                    <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                      model_key 将归一化为 <code>{`${providerId}/${draft.manualModelName || 'my-model-v1'}`}</code>
                    </div>
                  </div>
                  <div>
                    <span className="label">context_max</span>
                    <input
                      className="input"
                      type="number"
                      min={1}
                      value={draft.contextMax}
                      onChange={(e) => patch({ contextMax: e.target.value })}
                    />
                  </div>
                  <div>
                    <span className="label">max_output</span>
                    <input
                      className="input"
                      type="number"
                      min={1}
                      value={draft.maxOutput}
                      onChange={(e) => patch({ maxOutput: e.target.value })}
                    />
                  </div>
                </div>
                <div className="form-grid" style={{ gridTemplateColumns: '1fr 1fr', marginBottom: 10 }}>
                  <div>
                    <span className="label">input_price（$ / 1M）</span>
                    <input
                      className="input"
                      type="number"
                      step="0.01"
                      min={0}
                      value={draft.inputPrice}
                      onChange={(e) => patch({ inputPrice: e.target.value })}
                    />
                  </div>
                  <div>
                    <span className="label">output_price（$ / 1M）</span>
                    <input
                      className="input"
                      type="number"
                      step="0.01"
                      min={0}
                      value={draft.outputPrice}
                      onChange={(e) => patch({ outputPrice: e.target.value })}
                    />
                  </div>
                </div>
                <div className="muted" style={{ fontSize: 12, margin: '-2px 0 10px' }}>
                  价格以 $ / 1M 输入；后端按 per-token 存储，提交时自动换算（$2.50/1M = $0.0000025/token）
                </div>
                <div className="field" style={{ marginBottom: 10 }}>
                  <span className="label">特性</span>
                  <div className="row wrap" style={{ gap: 14 }}>
                    <label className="chk">
                      <input type="checkbox" className="checkbox" checked={draft.vision} onChange={(e) => patch({ vision: e.target.checked })} />
                      视觉
                    </label>
                    <label className="chk">
                      <input type="checkbox" className="checkbox" checked={draft.reasoning} onChange={(e) => patch({ reasoning: e.target.checked })} />
                      深度思考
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
                </div>
                <div className="field" style={{ marginBottom: 0 }}>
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
                <div className="callout info" style={{ marginTop: 10 }}>
                  <Info className="ic" style={{ color: 'var(--info)' }} />
                  <span>
                    目录手工条目写入端点待后端契约提供；当前自定义模型字段随本地配置保存，价格仅作展示参考（sync_model_catalog · source=manual）
                  </span>
                </div>
              </>
            ) : (
              <div className="form-grid" style={{ gridTemplateColumns: '2fr 1fr 1fr', marginBottom: 0 }}>
                <div>
                  <span className="label">
                    model_name <span className="req">*</span>
                  </span>
                  <input
                    className="input mono"
                    placeholder={kind === 'embedding' ? 'bge-m3' : 'bge-reranker-v2-m3'}
                    value={draft.manualModelName}
                    onChange={(e) => patch({ manualModelName: e.target.value })}
                  />
                </div>
                {kind === 'embedding' ? (
                  <div>
                    <span className="label">dimension</span>
                    <input
                      className="input"
                      type="number"
                      min={1}
                      value={draft.dimension}
                      onChange={(e) => patch({ dimension: e.target.value })}
                    />
                  </div>
                ) : null}
                <div>
                  <span className="label">max_input</span>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    value={draft.contextMax}
                    onChange={(e) => patch({ contextMax: e.target.value })}
                  />
                </div>
              </div>
            )}
          </div>
        )}

        <div className="field">
          <span className="label">Base URL</span>
          <input
            className="input mono"
            placeholder={kind === 'embedding' ? 'https://api.siliconflow.cn/v1' : 'https://api.openai.com/v1'}
            value={draft.baseUrl}
            onChange={(e) => patch({ baseUrl: e.target.value })}
          />
          <span className="help">随厂商 / 模型自动带出，可改 · 兼容网关（Azure / 火山方舟 / one-api）直接填即可</span>
        </div>

        <div className="field">
          <span className="label">
            凭据 <span className="req">*</span>
          </span>
          <select
            className="select"
            aria-label="凭据"
            value={draft.credentialId}
            onChange={(e) => patch({ credentialId: e.target.value })}
          >
            <option value="">选择凭据…</option>
            {credentials.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <span className="help row" style={{ gap: 4 }}>
            <KeyRound className="ic ic-sm" />
            取自凭据库（AES-GCM 加密 · 掩码回显）·
            <Link to="/models/credentials">管理凭据 →</Link>
          </span>
        </div>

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

        <div className="callout info">
          <Info className="ic" style={{ color: 'var(--info)' }} />
          <span>目录数据仅为默认值来源快照，运行时以本地配置为准；上下文与价格留空不影响运行。</span>
        </div>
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
    dimension: '',
    vision: !!row.supports_vision,
    reasoning: !!row.supports_reasoning,
    json: !!(row.provider_extra as Record<string, unknown> | undefined)?.supports_json_output,
    func: !!row.supports_function,
    supportedParams: Object.keys(row.default_parameters ?? {}),
    normalize: true,
    params: { ...(row.default_parameters ?? {}) },
  }
}

/** Embedding 行 → 编辑预填 */
export function embeddingRowToInitial(row: EmbeddingConfigView): ModelConfigInitial {
  const extra = (row.model_config_extra ?? {}) as Record<string, unknown>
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
    dimension: row.dimensions?.[0] != null ? String(row.dimensions[0]) : '',
    vision: false,
    reasoning: false,
    json: false,
    func: false,
    supportedParams: [],
    normalize: extra.normalize !== false,
    params: {
      batch_size: extra.batch_size ?? 64,
      dimensions: extra.dimensions ?? row.dimensions?.[0] ?? 1024,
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
    dimension: '',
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
