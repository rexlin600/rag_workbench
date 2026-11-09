/**
 * ModelMgmtCredentialSelect — 配置抽屉里的「绑定凭据」选择器（R3 显式绑定）。
 *
 * 候选来自 useListBindableCredentials(kind, provider)：active + 同厂商（别名组），
 * 与服务端保存校验同一规则（厂商能力声明已随目录同步下线，兼容性由用户判断，
 * 绑定一律可选）。
 * - 未选中厂商时拉全量候选，选中厂商后按厂商过滤；
 * - 候选为空时提示先到凭据库建档（无内联创建，保持单一入口）。
 * 交互与全站实体下拉（CatalogPicker 厂商）同源：ProviderIconSelect 统一形态。
 */
import { useMemo } from 'react'
import { KeyRound } from 'lucide-react'
import { useListBindableCredentials } from '@/api/generated/model-management/model-management'
import { ProviderIconSelect } from './ModelMgmtProviderIcon'

export type CredentialKind =
  | 'llm'
  | 'embedding'
  | 'rerank'
  | 'vision'
  | 'asr'
  | 'websearch'
  | 'vector'
  | 'graph'
  | 'storage'
  | 'parsing'

export function ModelMgmtCredentialSelect({
  kind,
  provider,
  value,
  onChange,
}: {
  kind: CredentialKind
  /** 配置行当前厂商（给定时按同厂商别名组过滤候选；空 = 全量按能力过滤） */
  provider: string
  /** 绑定的凭据 ID；null/undefined = 未绑定 */
  value: number | null | undefined
  onChange: (credentialId: number | null) => void
}) {
  const providerParam = provider?.trim() ? provider.trim() : undefined
  const bindableQuery = useListBindableCredentials(providerParam ? { kind, provider: providerParam } : { kind })

  // Array.isArray 防御：意外响应形态（如网关错误页/兜底 mock）按空候选处理
  const options = useMemo(() => {
    const data: unknown = bindableQuery.data?.data
    return Array.isArray(data) ? data : []
  }, [bindableQuery.data])

  const current = options.find((o) => o.id === value) ?? null

  return (
    <div className="field">
      <span className="label">
        绑定凭据 <span className="cell-sub">（可选）</span>
      </span>
      <ProviderIconSelect
        ariaLabel="绑定凭据"
        value={value == null ? '' : String(value)}
        onValueChange={(v) => onChange(v === '' ? null : Number(v))}
        placeholder="不绑定 / 选择凭据…"
        options={[
          {
            value: '',
            label: '不绑定 / 选择凭据…',
            iconProvider: null,
            noValueHint: true,
          },
          ...options.map((o) => ({
            value: String(o.id),
            label: o.api_key_masked ? `${o.name} · ${o.api_key_masked}` : o.name,
            iconProvider: o.provider ?? null,
            noValueHint: true,
          })),
          // 编辑态当前绑定不在候选（如凭据停用）时保留显示，避免静默丢绑定
          ...(value != null && !current
            ? [{ value: String(value), label: `当前绑定 #${value}（不在候选内）`, iconProvider: null, noValueHint: true }]
            : []),
        ]}
      />
      {options.length === 0 ? (
        <span className="help">
          <span className="row" style={{ gap: 4 }}>
            <KeyRound className="ic ic-sm" />
            该厂商暂无可绑定凭据，请先到「凭据库」建档
          </span>
        </span>
      ) : null}
    </div>
  )
}
