/**
 * ModelMgmtCredentialSelect — 配置抽屉里的「绑定凭据」选择器（R3 显式绑定）。
 *
 * 候选来自 useListBindableCredentials(kind, provider)：active + 同厂商（别名组）
 * + 注册表能力含 kind，与服务端保存校验同一规则。
 * - 未选中厂商时拉全量候选（按能力过滤），选中厂商后按厂商过滤；
 * - 「不绑定」选项：requires_auth=false 的厂商（本地/免鉴权）合法可空，
 *   需鉴权厂商未选择时给出行内提示（迁移期后端仍按厂商兜底）；
 * - 候选为空时提示先到凭据库建档（无内联创建，保持单一入口）。
 * 交互与全站实体下拉（CatalogPicker 厂商/模型）同源：ProviderIconSelect 统一形态。
 */
import { useMemo } from 'react'
import { KeyRound } from 'lucide-react'
import { useListBindableCredentials, useListProviderOptions } from '@/api/generated/model-management/model-management'
import { ProviderIconSelect } from './ModelMgmtProviderIcon'

export type CredentialKind = 'llm' | 'embedding' | 'rerank' | 'websearch' | 'vector'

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
  const optionsQuery = useListProviderOptions()

  // Array.isArray 防御：意外响应形态（如网关错误页/兜底 mock）按空候选处理
  const options = useMemo(() => {
    const data: unknown = bindableQuery.data?.data
    return Array.isArray(data) ? data : []
  }, [bindableQuery.data])
  /** 注册表 requires_auth：未命中注册表时按「需凭据」保守处理。 */
  const requiresAuth = useMemo(() => {
    if (!providerParam) return true
    const list = optionsQuery.data?.data
    const hit = (Array.isArray(list) ? list : []).find((o) => o.value === providerParam)
    return hit ? hit.requires_auth : true
  }, [optionsQuery.data, providerParam])

  const current = options.find((o) => o.id === value) ?? null

  return (
    <div className="field">
      <span className="label">
        绑定凭据 {!requiresAuth ? <span className="cell-sub">（本厂商免鉴权，可不绑）</span> : <span className="req">*</span>}
      </span>
      <ProviderIconSelect
        ariaLabel="绑定凭据"
        value={value == null ? '' : String(value)}
        onValueChange={(v) => onChange(v === '' ? null : Number(v))}
        placeholder={requiresAuth ? '选择凭据…' : '不绑定（免鉴权）'}
        options={[
          {
            value: '',
            label: requiresAuth ? '选择凭据…' : '不绑定（免鉴权）',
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
      <span className="help">
        {options.length === 0 ? (
          <span className="row" style={{ gap: 4 }}>
            <KeyRound className="ic ic-sm" />
            该厂商暂无可绑定凭据，请先到「凭据库」建档（同厂商可建多条，按账号/用途命名）
          </span>
        ) : value == null && requiresAuth ? (
          '未绑定：运行时将按厂商在凭据库兜底匹配（迁移期口径）'
        ) : (
          '候选规则：同厂商（含别名）且厂商能力匹配；一个凭据可被多个配置复用'
        )}
      </span>
    </div>
  )
}
