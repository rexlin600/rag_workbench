/**
 * CatalogPicker · 新建/编辑抽屉内的「厂商 → 模型」联动选择。厂商唯一数据源为
 * sync_provider_profile（useListModelProviders 按 mode 过滤：该类型下无目录模型的
 * 厂商不出现），模型经 sync_model_catalog 级联；选中厂商自动带出 api_base，
 * 选中模型自动带出价格/上下文/能力徽章/支持参数；「手动输入…」仅自定义厂商可见
 * （原型反馈②），普通厂商目录加载后自动选中首个条目；编辑目录外模型以「（目录外）」
 * 兜底展示原值。完整快照信息不在卡内平铺：模型下拉右侧唯一「完整快照」按钮，点击弹窗。
 */
import { Layers } from 'lucide-react'
import { useEffect, useMemo } from 'react'
import { useListModels, listModelProviders, getListModelProvidersQueryKey } from '@/api/generated/model-management/model-management'
import { useStableQuery } from '@/hooks/useStableQuery'
import type { CatalogModel } from '@/api/generated/model'
import { formatPricePerMillion } from '@/lib/format'
import { ProviderIconSelect } from './ModelMgmtProviderIcon'

export const MANUAL_MODEL = '__manual__'
export const CUSTOM_PROVIDER = '__custom__'

export type CatalogPickerMode = 'llm' | 'embedding' | 'rerank'

const MODE_LABEL: Record<CatalogPickerMode, string> = {
  llm: '大模型',
  embedding: '嵌入模型',
  rerank: '重排模型',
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
  const currency = cost?.currency ?? 'USD'
  const base: SnapshotCard = {
    kvs: [],
    modelKey: model.model_key,
    title: model.id || model.name,
    from: `来自目录快照 · ${model.source || '内置目录'}`,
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
        { k: '输入价', v: formatPricePerMillion(inputPer1m, currency) },
        { k: '输出价', v: formatPricePerMillion(outputPer1m, currency) },
      ],
      costNote: '价格 /1M tokens（原币计价，$/¥ 随 currency）',
      params: ['temperature', 'top_p', 'reasoning_effort'],
    }
  }
  if (mode === 'embedding') {
    // 维度统一从大到小展示
    const dims = (model.dimensions?.length ? model.dimensions : model.dimension != null ? [model.dimension] : [])
      .slice()
      .sort((a, b) => b - a)
    return {
      ...base,
      kvs: [
        { k: '维度', v: dims.length ? dims.join(' / ') : '—' },
        { k: '最大输入', v: model.context_window != null ? `${Math.round(model.context_window / 1024)}K` : '—' },
        { k: '输入价', v: formatPricePerMillion(inputPer1m, currency) },
      ],
      costNote: '价格 /1M tokens（原币计价，$/¥ 随 currency）',
      params: ['dimensions', 'encoding_format'],
    }
  }
  return {
    ...base,
    kvs: [
      { k: '默认 top_n', v: '—' },
      { k: '输入价（次序）', v: formatPricePerMillion(inputPer1m, currency) },
      { k: '最大输入', v: model.context_window != null ? `${Math.round(model.context_window / 1024)}K` : '—' },
    ],
    costNote: '价格 /1M tokens（原币计价，$/¥ 随 currency）',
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
  /** 打开「完整快照」弹窗（目录快照 / 手动值兜底） */
  onOpenFullSnapshot: () => void
}) {
  const providersQuery = useStableQuery(
    getListModelProvidersQueryKey({ mode: MODE_QUERY[mode] }),
    ({ signal }) => listModelProviders({ mode: MODE_QUERY[mode] }, { signal }),
  )
  const providers = useMemo(() => providersQuery.data?.data ?? [], [providersQuery.data])
  const isCustom = provider === CUSTOM_PROVIDER
  const modelsQuery = useListModels(
    isCustom ? undefined : { provider, mode: MODE_QUERY[mode], page: 1, size: 100 },
    { query: { enabled: !isCustom && !!provider } },
  )
  const models = useMemo(() => modelsQuery.data?.data?.items ?? [], [modelsQuery.data])

  // 目录加载后保证合法选择：非自定义且当前未选/失效时自动选中首个目录模型并回填；
  // MANUAL_MODEL（自定义手动录入、编辑目录外模型）与已选中的合法条目不动
  useEffect(() => {
    if (isCustom || modelId === MANUAL_MODEL) return
    if (models.length && (!modelId || !models.some((m) => m.id === modelId))) {
      onModelChange(models[0].id, models[0])
    }
  }, [isCustom, models, modelId, onModelChange])

  const providerOptions = useMemo(
    () => [
      ...providers.map((p) => ({ value: p.value, label: p.label, iconUrl: p.icon_url })),
      { value: CUSTOM_PROVIDER, label: '自定义（OpenAI兼容）', iconProvider: 'generic', iconUrl: undefined },
    ],
    [providers],
  )

  return (
    <>
      <div className="field">
        <span className="label">厂商</span>
        <ProviderIconSelect
          ariaLabel="模型厂商"
          options={providerOptions}
          value={provider}
          onValueChange={(value) => {
            const opt = providerOptions.find((o) => o.value === value)
            const catalogProvider = providers.find((p) => p.value === value)
            onProviderChange(value, opt?.label ?? value)
            // 选厂商自动带出 api_base（sync_provider_profile），可被手动覆盖
            onApiBaseChange?.(catalogProvider?.api_base ?? '')
            // 自定义直通手动字段；普通厂商清空待选，待该厂商目录加载后自动选中首个并回填
            onModelChange(
              value === CUSTOM_PROVIDER ? MANUAL_MODEL : '',
              undefined,
            )
          }}
        />
        <span className="help">
          选择厂商后自动带出 BaseURL，下方「模型」仅列出该厂商已同步到目录的{MODE_LABEL[mode]}
          {isCustom ? '（当前自定义 · 直接手动输入模型名）' : ''}
        </span>
      </div>
      <div className="field">
        <span className="label">
          模型 <span className="req">*</span>
        </span>
        <div className="row" style={{ gap: 8 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <ProviderIconSelect
              ariaLabel={`从目录选择${MODE_LABEL[mode]}（仅展示模型名）`}
              disabled={isCustom}
              value={isCustom ? MANUAL_MODEL : modelId}
              onValueChange={(v) => onModelChange(v, models.find((m) => m.id === v))}
              placeholder={modelsQuery.isLoading ? '目录加载中…' : '该厂商暂无目录模型'}
              // 手动输入仅自定义厂商可见（原型反馈②）；目录外编辑态保留原值兜底展示
              options={[
                ...models.map((m) => ({ value: m.id, label: m.id || m.name, iconProvider: provider || null })),
                ...(isCustom ? [{ value: MANUAL_MODEL, label: '手动输入…', iconProvider: null }] : []),
                ...(!isCustom && modelId === MANUAL_MODEL
                  ? [{ value: MANUAL_MODEL, label: `${manualModelName || '手动输入'}（目录外）`, iconProvider: null }]
                  : []),
              ]}
            />
          </div>
          {/* 完整快照唯一入口：弹窗展示目录快照/手动值详情 */}
          <button type="button" className="btn ghost sm flex-none" onClick={onOpenFullSnapshot}>
            <Layers className="ic ic-sm" />
            完整快照
          </button>
        </div>
        <span className="help">
          {isCustom
            ? '自定义厂商：直接在下方输入模型名，参数、上下文、计费手动填写'
            : '仅展示该厂商目录模型；选中后参数、上下文、计费自动回填至下方「模型参数」，可改'}
        </span>
      </div>
    </>
  )
}
