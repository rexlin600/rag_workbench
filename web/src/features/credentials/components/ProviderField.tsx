/**
 * ProviderField — 凭据表单的厂商选择字段（凭据库域共享组件）。
 *
 * 自 CredentialsPage 抽取（R5 凭据库独立页面改造）：注册表统一数据源
 * （useListProviderOptions，含模型厂商 + infra 厂商 + 能力声明）。
 * 交互与模型配置抽屉的厂商下拉（CatalogPicker）同款：ProviderIconSelect 扁平列表 +
 * 弹层内搜索（选项 >10 自动出现）+ 尾部特殊项「手动输入标识」（对应 CatalogPicker 的
 * 自定义厂商项）。选中后展示能力徽章与免鉴权提示，并自动带出默认凭据形态。
 */
import { useMemo, useState } from 'react'
import { useListProviderOptions } from '@/api/generated/model-management/model-management'
import type { ProviderOption } from '@/api/generated/model'
import {
  PROVIDER_CAPABILITIES,
  PROVIDER_CAPABILITY_BY_KEY,
} from '@/features/model-management/lib/catalog'
import { ModelMgmtProviderCapabilityPills } from '@/features/model-management/components/ModelMgmtPills'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'

/** 凭据密钥五元组（api_key / ak_sk / basic 统一形态）。 */
export type Keys = { apiKey: string; accessKey: string; secretKey: string; username: string; password: string }
export const EMPTY_KEYS: Keys = { apiKey: '', accessKey: '', secretKey: '', username: '', password: '' }

/** 场景（能力）筛选由厂商能力注册表统一管理。 */
export const CAPABILITY_ORDER = PROVIDER_CAPABILITIES.map((capability) => capability.key)
export const capabilityLabel = (capability: string) =>
  PROVIDER_CAPABILITY_BY_KEY.get(capability)?.label ?? capability

export function ProviderField({
  value,
  onChange,
  onOptionChange,
  capability,
  requireCapability = false,
}: {
  value: string
  onChange: (provider: string) => void
  /** 选中注册表项时回调（供调用方联动凭据形态等；手动输入时不触发）。 */
  onOptionChange?: (option: { default_credential_type?: string; requires_auth: boolean; capabilities: string[] }) => void
  /** 新建凭据的场景约束；不传时用于编辑，保留全量厂商。 */
  capability?: string
  /** 创建流程必须先选场景；编辑流程不受此限制。 */
  requireCapability?: boolean
}) {
  const providersQuery = useListProviderOptions()
  // Array.isArray 防御：意外响应形态按空列表处理
  const providerList = useMemo(() => {
    const data: unknown = providersQuery.data?.data
    return (Array.isArray(data) ? data : []) as ProviderOption[]
  }, [providersQuery.data])
  const MANUAL_PROVIDER = '__manual_provider__'
  const compatibleProviders = useMemo(
    () => capability
      ? providerList.filter((o) => (o.capabilities as string[]).includes(capability))
      : providerList,
    [capability, providerList],
  )
  const options = useMemo(
    () => [
      ...compatibleProviders.map((o) => ({ value: o.value, label: o.label || o.value, iconUrl: o.icon_url || null })),
      // 尾部特殊项（CatalogPicker「自定义」同款形态）：未入注册表的自部署服务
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
        disabled={!manual && requireCapability && !capability}
        value={value}
        onValueChange={(v) => {
          // 尾部特殊项：切换为手动输入（CatalogPicker 自定义项同款处理）
          if (v === MANUAL_PROVIDER) {
            setManual(true)
            onChange('')
            return
          }
          onChange(v)
          const o = providerList.find((x) => x.value === v)
          if (o) onOptionChange?.({ default_credential_type: o.default_credential_type, requires_auth: o.requires_auth, capabilities: [...o.capabilities] })
        }}
        placeholder={capability ? '选择厂商…' : requireCapability ? '请先选择场景…' : '选择厂商…'}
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
          <span className="row wrap" style={{ gap: 4, marginTop: 6 }}>
            <ModelMgmtProviderCapabilityPills capabilities={selected.capabilities} />
            {selected.requires_auth ? null : <span className="cell-sub">免鉴权可用（凭据可选）</span>}
          </span>
        ) : (
          capability
            ? `仅展示支持「${capabilityLabel(capability)}」的厂商；未入册服务可手动输入标识`
            : '列表来自厂商注册表（含向量库/搜索等）；支持搜索定位，未入册服务选手动输入'
        )}
      </span>
    </div>
  )
}
