/**
 * CatalogPicker · 新建/编辑抽屉内的「厂商 → 模型」联动选择。厂商唯一数据源为
 * sync_provider_profile（useListModelProviders 按 mode 过滤：该类型下无目录模型的
 * 厂商不出现），模型经 sync_model_catalog 级联；选中厂商自动带出 api_base，
 * 选中模型自动带出价格/上下文/能力徽章/支持参数；「手动输入…」兜底（原型反馈②），
 * 自定义厂商直通手动字段。
 */
import { Layers } from 'lucide-react'
import { useEffect, useMemo } from 'react'
import { useListModels, useListModelProviders, listModelProviders, getListModelProvidersQueryKey } from '@/api/generated/model-management/model-management'
import { useStableQuery } from '@/hooks/useStableQuery'
import type { CatalogModel } from '@/api/generated/model'
import { ModelMgmtCapabilityPills, ModelMgmtPill } from './ModelMgmtPills'
import { formatPricePerMillion } from '@/lib/format'

export const MANUAL_MODEL = '__manual__'
export const CUSTOM_PROVIDER = '__custom__'

export type CatalogPickerMode = 'llm' | 'embedding' | 'rerank'

const MODE_LABEL: Record<CatalogPickerMode, string> = {
  llm: '大模型',
  embedding: '嵌入模型',
  rerank: '重排模型',
}

const MODE_ENDPOINT_PILL: Record<CatalogPickerMode, { cls: 'blue' | 'cyan' | 'rose'; text: string }> = {
  llm: { cls: 'blue', text: '对话' },
  embedding: { cls: 'cyan', text: '向量化' },
  rerank: { cls: 'rose', text: '重排' },
}

/** 快照信息卡展示数据（目录条目或手动输入值归一后的形态）。 */
export interface SnapshotCard {
  modelKey: string
  title: string
  from: string
  kvs: Array<{ k: string; v: string }>
  costNote?: string
  capabilities?: CatalogModel
  capabilityFlags?: { vision: boolean; reasoning: boolean; json: boolean; func: boolean }
  params: string[]
}

export function buildCatalogSnapshotCard(model: CatalogModel, mode: CatalogPickerMode): SnapshotCard {
  const cost = model.cost ?? null
  const inputPer1m = cost ? cost.input_per_1m : null
  const outputPer1m = cost ? cost.output_per_1m : null
  const base: SnapshotCard = {
    kvs: [],
    modelKey: model.model_key,
    title: model.id || model.name,
    from: `来自目录快照 · ${model.source || 'litellm'}`,
    capabilities: model,
    params: [],
  }
  if (mode === 'llm') {
    const inOut = (v: number | null) => (v === null ? '—' : v >= 1024 && v % 1024 === 0 ? `${v / 1024}K` : String(v))
    return {
      ...base,
      kvs: [
        { k: '最大输入', v: inOut(model.context_window ?? null) },
        { k: '最大输出', v: inOut(model.max_output_tokens ?? null) },
        { k: '输入价', v: formatPricePerMillion(inputPer1m) },
        { k: '输出价', v: formatPricePerMillion(outputPer1m) },
      ],
      costNote: '价格 $/1M tokens（契约单源直出）',
      params: ['temperature', 'top_p', 'reasoning_effort'],
    }
  }
  if (mode === 'embedding') {
    return {
      ...base,
      kvs: [
        { k: '维度', v: model.dimension != null ? String(model.dimension) : '—' },
        { k: '最大输入', v: model.context_window != null ? `${Math.round(model.context_window / 1024)}K` : '—' },
        { k: '输入价', v: formatPricePerMillion(inputPer1m) },
      ],
      costNote: '价格 $/1M tokens（契约单源直出）',
      params: ['dimensions', 'encoding_format'],
    }
  }
  return {
    ...base,
    kvs: [
      { k: '默认 top_n', v: '—' },
      { k: '输入价（次序）', v: formatPricePerMillion(inputPer1m) },
      { k: '最大输入', v: model.context_window != null ? `${Math.round(model.context_window / 1024)}K` : '—' },
    ],
    costNote: '价格 $/1M tokens（契约单源直出）',
    params: ['top_n', 'return_documents'],
    // 重排模型不走能力胶囊，endpoint 胶囊由抽屉渲染
    capabilities: undefined,
  }
}

const MODE_QUERY: Record<CatalogPickerMode, string> = {
  llm: 'chat',
  embedding: 'embedding',
  rerank: 'rerank',
}

export function CatalogPicker({
  mode,
  provider,
  onProviderChange,
  onApiBaseChange,
  modelId,
  onModelChange,
  manualModelName,
  snapshot,
  onOpenFullSnapshot,
}: {
  mode: CatalogPickerMode
  provider: string
  onProviderChange: (provider: string, displayName: string) => void
  /** 选中厂商后自动带出的默认 API 地址（可被手动覆盖） */
  onApiBaseChange?: (apiBase: string) => void
  modelId: string
  /** 选中目录模型时回传条目（手动输入 / 无命中为 undefined） */
  onModelChange: (modelId: string, model: CatalogModel | undefined) => void
  /** 手动输入的模型名（modelId === MANUAL_MODEL 时展示） */
  manualModelName: string
  /** 当前信息卡数据（目录选中 → 目录快照；手动/自定义 → 抽屉拼装） */
  snapshot: SnapshotCard
  onOpenFullSnapshot: () => void
}) {
  const providersQuery = useStableQuery(
    getListModelProvidersQueryKey({ mode: MODE_QUERY[mode] }),
    ({ signal }) => listModelProviders({ mode: MODE_QUERY[mode] }, { signal }),
  )
  const providers = useMemo(() => providersQuery.data?.data ?? [], [providersQuery.data])
  const isCustom = provider === CUSTOM_PROVIDER
  const modelsQuery = useListModels(
    isCustom ? undefined : { provider, mode, page: 1, size: 100 },
    { query: { enabled: !isCustom && !!provider } },
  )
  const models = useMemo(() => modelsQuery.data?.data?.items ?? [], [modelsQuery.data])

  // 选中模型后回写一次（供父组件带出参数/价格）；厂商或模型列表变化时保持合法选择
  useEffect(() => {
    if (isCustom) return
    if (modelId && modelId !== MANUAL_MODEL && !models.some((m) => m.id === modelId)) {
      onModelChange(models[0]?.id ?? MANUAL_MODEL, models[0])
    }
  }, [isCustom, models, modelId, onModelChange])

  const providerOptions = useMemo(
    () => [
      ...providers.map((p) => ({ value: p.value, label: p.label, iconUrl: p.icon_url })),
      { value: CUSTOM_PROVIDER, label: '自定义（OpenAI 兼容）', iconUrl: undefined as string | undefined },
    ],
    [providers],
  )

  return (
    <>
      <div className="field">
        <span className="label">厂商</span>
        <select
          className="select"
          aria-label="模型厂商"
          value={provider}
          onChange={(e) => {
            const opt = providerOptions.find((o) => o.value === e.target.value)
            const catalogProvider = providers.find((p) => p.value === e.target.value)
            onProviderChange(e.target.value, opt?.label ?? e.target.value)
            // 选厂商自动带出 api_base（sync_provider_profile），可被手动覆盖
            onApiBaseChange?.(catalogProvider?.api_base ?? '')
            onModelChange(
              e.target.value === CUSTOM_PROVIDER ? MANUAL_MODEL : (models[0]?.id ?? MANUAL_MODEL),
              e.target.value === CUSTOM_PROVIDER ? undefined : models[0],
            )
          }}
        >
          {providerOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <span className="help">
          选择厂商后，下方「模型」仅列出该厂商已同步到目录的{MODE_LABEL[mode]}
          {isCustom ? '（当前自定义 · 直接手动输入模型名）' : ''}
        </span>
      </div>
      <div className="field">
        <span className="label">
          模型 <span className="req">*</span>
        </span>
        <select
          className="select mono"
          aria-label={`从目录选择${MODE_LABEL[mode]}（仅展示模型名）`}
          value={isCustom ? MANUAL_MODEL : modelId}
          disabled={isCustom}
          onChange={(e) => onModelChange(e.target.value, models.find((m) => m.id === e.target.value))}
        >
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.id || m.name}
            </option>
          ))}
          <option value={MANUAL_MODEL}>手动输入…</option>
        </select>
        <span className="help">
          下拉只展示模型名；选中后参数、上下文、计费等信息由下方信息卡自动带出
        </span>
      </div>

      {/* 模型信息卡：目录快照自动带出（sync_model_catalog） */}
      <div className="card" style={{ margin: '-4px 0 14px' }}>
        <div className="card-b" style={{ padding: '12px 14px' }}>
          <div className="spread" style={{ marginBottom: 10 }}>
            <div className="row" style={{ gap: 8 }}>
              <span className="mono" style={{ fontWeight: 600 }}>
                {modelId === MANUAL_MODEL ? manualModelName || '手动输入模型' : snapshot.title}
              </span>
              <span className="muted" style={{ fontSize: 12 }}>
                {snapshot.from}
              </span>
            </div>
            <button type="button" className="btn ghost sm" onClick={onOpenFullSnapshot}>
              <Layers className="ic ic-sm" />
              完整快照
            </button>
          </div>
          <div className="snap-grid" style={{ gridTemplateColumns: `repeat(${Math.min(snapshot.kvs.length, 4)}, minmax(0, 1fr))` }}>
            {snapshot.kvs.map((kv) => (
              <div key={kv.k} className="snap-kv">
                <div className="k">{kv.k}</div>
                <div className="v">{kv.v}</div>
              </div>
            ))}
          </div>
          {snapshot.costNote ? (
            <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
              {snapshot.costNote}
            </div>
          ) : null}
          {mode === 'llm' && snapshot.capabilities ? (
            <div style={{ marginTop: 10 }}>
              <ModelMgmtCapabilityPills model={snapshot.capabilities} />
            </div>
          ) : null}
          {mode === 'llm' && snapshot.capabilityFlags && !snapshot.capabilities ? (
            <div style={{ marginTop: 10 }}>
              <ModelMgmtCapabilityPills {...snapshot.capabilityFlags} />
            </div>
          ) : null}
          {mode !== 'llm' ? (
            <div className="row" style={{ marginTop: 10 }}>
              <ModelMgmtPill cls={MODE_ENDPOINT_PILL[mode].cls} mono>
                {MODE_ENDPOINT_PILL[mode].text}
              </ModelMgmtPill>
            </div>
          ) : null}
          {snapshot.params.length ? (
            <div className="row wrap" style={{ gap: 5, marginTop: 8, fontSize: 12 }}>
              <span className="muted">{mode === 'llm' ? 'supported_openai_params：' : '支持参数：'}</span>
              {snapshot.params.map((p) => (
                <code key={p}>{p}</code>
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </>
  )
}
