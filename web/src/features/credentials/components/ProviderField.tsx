/**
 * ProviderField — 凭据表单的厂商选择字段（凭据库域共享组件）。
 *
 * 自 CredentialsPage 抽取（R5 凭据库独立页面改造）：厂商管理表统一数据源
 * （useListProviderOptions，模型厂商 + infra 厂商全量）。
 * 交互与模型配置抽屉的厂商下拉（CatalogPicker）同款：ProviderIconSelect 扁平列表 +
 * 弹层内搜索（选项 >10 自动出现）+ 尾部特殊项「手动输入标识」（自定义自部署服务）。
 * 选中「使用场景」后按厂商的 categories 场景标签收窄候选（标签仅作筛选归类，
 * 兼容性仍由用户判断；未标注场景的厂商任何场景下都可见，避免静默消失）。
 */
import { useMemo, useState } from 'react'
import { useListProviderOptions } from '@/api/generated/model-management/model-management'
import type { ProviderOption } from '@/api/generated/model'
import { CAPABILITY_ORDER, capabilityLabel } from '@/features/model-management/lib/catalog'
import { ModelMgmtProviderCapabilityPills } from '@/features/model-management/components/ModelMgmtPills'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'

/** 凭据密钥五元组（api_key / ak_sk / basic 统一形态）。 */
export type Keys = { apiKey: string; accessKey: string; secretKey: string; username: string; password: string }
export const EMPTY_KEYS: Keys = { apiKey: '', accessKey: '', secretKey: '', username: '', password: '' }

// 场景候选/展示名统一定义在 lib/catalog，此处保持既有导出兼容
export { CAPABILITY_ORDER, capabilityLabel }

export function ProviderField({
  value,
  onChange,
  disabled = false,
  capability,
}: {
  value: string
  onChange: (provider: string) => void
  /** 创建流程未选场景时由调用方禁用下拉。 */
  disabled?: boolean
  /** 已选场景：按厂商 categories 场景标签收窄候选（未标注场景的厂商保持可见）。 */
  capability?: string
}) {
  const providersQuery = useListProviderOptions()
  // Array.isArray 防御：意外响应形态按空列表处理
  const providerList = useMemo(() => {
    const data: unknown = providersQuery.data?.data
    return (Array.isArray(data) ? data : []) as ProviderOption[]
  }, [providersQuery.data])
  const MANUAL_PROVIDER = '__manual_provider__'
  const compatibleProviders = useMemo(
    () =>
      capability
        ? providerList.filter((o) => !(o.categories ?? []).length || (o.categories ?? []).includes(capability))
        : providerList,
    [capability, providerList],
  )
  const options = useMemo(
    () => [
      ...compatibleProviders.map((o) => ({ value: o.value, label: o.label || o.value, iconUrl: o.icon_url || null })),
      // 尾部特殊项（CatalogPicker「自定义」同款形态）：未入厂商管理的自部署服务
      { value: MANUAL_PROVIDER, label: '不在列表？手动输入标识', iconProvider: null, noValueHint: true },
    ],
    [compatibleProviders],
  )
  const selected = useMemo(
    () => providerList.find((o) => o.value === value) ?? null,
    [providerList, value],
  )
  const [manual, setManual] = useState(false)

  if (manual) {
    return (
      <div className="field">
        <span className="label">
          厂商标识 <span className="req">*</span>
        </span>
        <input
          className="input mono"
          placeholder="如 milvus-内网、neo4j-集群（自定义服务标识）"
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
        <span className="help">
          手动输入标识（未入注册表的自部署服务；绑定兼容性按厂商名匹配）
          {' · '}
          <button type="button" className="op-link" onClick={() => { setManual(false); onChange('') }}>
            改从列表选择
          </button>
        </span>
      </div>
    )
  }

  return (
    <div className="field">
      <span className="label">
        厂商 <span className="req">*</span>
      </span>
      <ProviderIconSelect
        ariaLabel="厂商"
        disabled={disabled}
        value={value}
        onValueChange={(v) => {
          // 尾部特殊项：切换为手动输入（CatalogPicker 自定义项同款处理）
          if (v === MANUAL_PROVIDER) {
            setManual(true)
            onChange('')
            return
          }
          onChange(v)
        }}
        placeholder={disabled ? '请先选择场景…' : '选择厂商…'}
        searchPlaceholder="搜索厂商（如 elasticsearch / 腾讯 / Milvus）"
        emptyHint="没有匹配的厂商，可清空搜索或选手动输入标识"
        options={
          options.some((o) => o.value === value) || !value
            ? options
            : [{ value, label: value }, ...options]
        }
      />
      <span className="help">
        {selected ? (
          <span className="row wrap" style={{ gap: 6, marginTop: 6 }}>
            {(selected.categories ?? []).length ? (
              <ModelMgmtProviderCapabilityPills capabilities={selected.categories ?? []} />
            ) : null}
            <span className="cell-sub">厂商档案来自「厂商管理」</span>
          </span>
        ) : capability ? (
          `按「${capabilityLabel(capability)}」场景收窄：仅展示标注该场景（或未标注）的厂商；未入厂商管理服务选手动输入标识`
        ) : (
          '列表来自厂商管理表（含模型厂商与向量库/搜索等基础设施）；未建档服务选手动输入标识'
        )}
      </span>
    </div>
  )
}
