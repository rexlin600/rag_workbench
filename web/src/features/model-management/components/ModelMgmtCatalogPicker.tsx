/**
 * CatalogPicker（厂商数据重构后为纯厂商选择器）· 新建/编辑抽屉内的厂商下拉。
 * 厂商唯一数据源为厂商管理表 ai_providers（useListProviderOptions，系统配置 ·
 * 厂商管理页维护）；选中厂商只自动带出展示名与 BaseURL——模型名称、上下文、
 * 计费、能力等全部由用户手动填写（内置模型目录同步已下线）。尾部「自定义
 * （OpenAI兼容）」项保留自定义厂商直通入口（标识落库为 custom）。
 */
import { useMemo } from 'react'
import { useListProviderOptions } from '@/api/generated/model-management/model-management'
import { ProviderIconSelect } from './ModelMgmtProviderIcon'

export const CUSTOM_PROVIDER = '__custom__'

export type CatalogPickerMode = 'llm' | 'embedding' | 'rerank'

export function CatalogPicker({
  provider,
  onProviderChange,
  onApiBaseChange,
}: {
  /** 保留 mode 形参以兼容既有调用形态（厂商选择与模型类型无关） */
  mode?: CatalogPickerMode
  provider: string
  onProviderChange: (provider: string, displayName: string) => void
  /** 选中厂商后自动带出的默认 API 地址（可被手动覆盖） */
  onApiBaseChange?: (apiBase: string) => void
}) {
  const optionsQuery = useListProviderOptions()
  // Array.isArray 防御：意外响应形态（如网关错误页/兜底 mock）按空列表处理
  const vendors = useMemo(() => {
    const data: unknown = optionsQuery.data?.data
    return Array.isArray(data) ? data : []
  }, [optionsQuery.data])

  const providerOptions = useMemo(
    () => [
      ...vendors.map((p) => ({ value: p.value, label: p.label || p.value, iconUrl: p.icon_url })),
      { value: CUSTOM_PROVIDER, label: '自定义（OpenAI兼容）', iconProvider: 'generic', iconUrl: undefined },
    ],
    [vendors],
  )

  return (
    <div className="field">
      <span className="label">
        厂商 <span className="req">*</span>
      </span>
      <ProviderIconSelect
        ariaLabel="模型厂商"
        value={provider}
        onValueChange={(value) => {
          const opt = providerOptions.find((o) => o.value === value)
          const vendor = vendors.find((p) => p.value === value)
          onProviderChange(value, opt?.label ?? value)
          // 选厂商只自动带出 BaseURL（厂商管理表），可被手动覆盖
          onApiBaseChange?.(vendor?.base_url || '')
        }}
        placeholder="选择厂商…"
        searchPlaceholder="搜索厂商（如 openai / 阿里 / 硅基）"
        options={providerOptions}
      />
      <span className="help">
        选择厂商后自动带出展示名与 BaseURL；模型名、参数、特性等在下方手动填写
        {provider === CUSTOM_PROVIDER ? '（当前自定义 · 直接手动输入）' : ''}。
        厂商档案在「系统配置 → 厂商管理」维护。
      </span>
    </div>
  )
}
