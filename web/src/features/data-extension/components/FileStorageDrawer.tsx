/**
 * 新建/编辑 · 文件存储实例抽屉（数据与扩展 · 数据存储 → 文件存储）。
 * 存储类型目录 useListFileStorageTypes schema 驱动：同一类型可注册多个实例
 * （如多个 MinIO 桶 / 本地盘 + 对象存储并存）。敏感字段（AccessKey/SecretKey/
 * API Key，目录 sensitive=true）不在表单出现：先到「凭据库」建档，回此绑定，
 * 服务端解密后探测（请求体无明文密钥）。内置本地磁盘实例仅可启停/改根路径。
 */
import { Database, Info, Link2, PlugZap } from 'lucide-react'
import { FormCard, Pill } from '@/components/form-kit'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateFileStorage,
  useListBindableCredentials,
  useListFileStorageTypes,
  useTestFileStorageConnection,
  useUpdateFileStorage,
} from '@/api/generated/model-management/model-management'
import type { FileStorageView } from '@/api/generated/model'
import { ModelMgmtConnBadge } from '@/features/model-management/components/ModelMgmtPills'
import { ModelMgmtDrawer } from '@/features/model-management/components/ModelMgmtOverlay'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { refreshKbOptions } from '@/lib/kbCache'

interface ConnField {
  name: string
  label: string
  type: string
  required: boolean
  def: string
  sensitive: boolean
  help?: string
}

type StorageTypeEntry = {
  type: string
  display_name?: string
  description?: string
  requires_credential?: boolean
  connection_fields?: Array<Record<string, unknown>>
}

function parseConnField(item: Record<string, unknown>): ConnField {
  const name = String(item.name ?? '')
  return {
    name,
    label: String(item.label ?? item.title ?? name),
    type: String(item.type ?? 'text'),
    required: item.required === true,
    def: item.default != null ? String(item.default) : '',
    sensitive: item.sensitive === true,
    help: item.description != null ? String(item.description) : undefined,
  }
}

/** 凭据绑定下拉：候选 = 凭据库 active 凭据（按 vector 能力注册的云厂商 ak_sk/api_key）。
 *  文件存储不在 BINDING_KINDS 中，这里取全量候选由用户自选（服务端保存不强校验）。 */
function CredentialField({
  value,
  onChange,
  provider,
  required,
}: {
  value: number | null
  onChange: (v: number | null) => void
  provider: string
  required: boolean
}) {
  const bindable = useListBindableCredentials({ kind: 'storage', provider })
  const data: unknown = bindable.data?.data
  const options = Array.isArray(data) ? data : []
  const current = options.find((o) => o.id === value) ?? null
  return (
    <div className="field">
      <span className="label">绑定凭据 {required ? <span className="req">*</span> : null}</span>
      <ProviderIconSelect
        ariaLabel="绑定凭据"
        value={value == null ? '' : String(value)}
        onValueChange={(v) => onChange(v === '' ? null : Number(v))}
        placeholder={required ? '选择凭据…' : '不绑定（匿名/自部署可留空）'}
        options={[
          ...(required ? [] : [{ value: '', label: '不绑定（匿名/自部署可留空）', iconProvider: null, noValueHint: true }]),
          ...options.map((o) => ({
            value: String(o.id),
            label: o.api_key_masked ? `${o.name} · ${o.provider}` : `${o.name} · ${o.provider}`,
            iconProvider: o.provider ?? null,
            noValueHint: true,
          })),
          ...(value != null && !current
            ? [{ value: String(value), label: `当前绑定 #${value}（不在候选内）`, iconProvider: null, noValueHint: true }]
            : []),
        ]}
      />
    </div>
  )
}

export function FileStorageDrawer({
  open,
  onClose,
  editing,
}: {
  open: boolean
  onClose: () => void
  /** 编辑行（null = 新建） */
  editing: FileStorageView | null
}) {
  const queryClient = useQueryClient()
  const typesQuery = useListFileStorageTypes()
  const storageTypes: StorageTypeEntry[] = useMemo(
    () => (Array.isArray(typesQuery.data?.data) ? typesQuery.data.data : []) as StorageTypeEntry[],
    [typesQuery.data],
  )
  const create = useCreateFileStorage()
  const update = useUpdateFileStorage()
  const test = useTestFileStorageConnection()

  const [name, setName] = useState('')
  const [type, setType] = useState('')
  const [credentialId, setCredentialId] = useState<number | null>(null)
  const [conn, setConn] = useState<Record<string, string>>({})
  const [testState, setTestState] = useState<'ok' | 'err' | 'untested' | 'testing'>('untested')

  const activeType = storageTypes.find((t) => t.type === type)
  const isBuiltin = editing?.is_builtin === true
  const allConnFields = useMemo(
    () => (activeType?.connection_fields ?? []).map(parseConnField).filter((f) => f.name),
    [activeType],
  )
  /** 敏感字段（AccessKey/SecretKey/API Key）不在表单出现，统一走凭据绑定 */
  const connFields = useMemo(() => allConnFields.filter((f) => !f.sensitive), [allConnFields])
  const sensitiveNames = useMemo(
    () => new Set(allConnFields.filter((f) => f.sensitive).map((f) => f.name)),
    [allConnFields],
  )
  const credentialRequired = activeType?.requires_credential === true

  useEffect(() => {
    if (!open) return
    if (editing) {
      setName(editing.storage_name)
      setType(editing.storage_type)
      setCredentialId(editing.credential_id ?? null)
      setConn(
        Object.fromEntries(
          Object.entries((editing.connection_config ?? {}) as Record<string, unknown>).map(
            ([k, v]) => [k, v == null ? '' : String(v)],
          ),
        ),
      )
    } else {
      setName('')
      setType('')
      setCredentialId(null)
      setConn({})
    }
    setTestState('untested')
  }, [open, editing])

  /* 类型切换 → 连接参数取该类型 schema 默认值（编辑态锁定类型） */
  useEffect(() => {
    if (!open || editing || !type) return
    const entry = storageTypes.find((t) => t.type === type)
    const rec: Record<string, string> = {}
    for (const f of (entry?.connection_fields ?? []).map(parseConnField).filter((f) => f.name && !f.sensitive)) {
      rec[f.name] = f.def
    }
    setConn(rec)
  }, [type, storageTypes, open, editing])

  const runTest = async () => {
    if (credentialRequired && credentialId == null) {
      setTestState('err')
      toast.error('请先绑定该云存储的凭据，再测试连接')
      return
    }
    setTestState('testing')
    try {
      const resp = await test.mutateAsync({
        data: { type: type || 'local', parameters: { ...conn }, credential_id: credentialId },
      })
      const result = resp.data
      if (result.ok) {
        setTestState('ok')
      } else {
        setTestState('err')
        toast.error(`连接测试失败：${result.message}`)
      }
    } catch {
      setTestState('err')
    }
  }

  const save = async () => {
    if (!name.trim()) {
      toast.error('请填写实例名称')
      return
    }
    if (!type) {
      toast.error('请选择存储类型')
      return
    }
    if (credentialRequired && credentialId == null) {
      toast.error('请先绑定该云存储的凭据')
      return
    }
    const payload = {
      storage_type: type,
      storage_name: name.trim(),
      display_name: name.trim(),
      description: null,
      connection_config: { ...conn },
      credential_id: credentialId,
      enabled: editing?.enabled ?? true,
    }
    try {
      if (editing) {
        await update.mutateAsync({ id: editing.id, data: payload })
      } else {
        await create.mutateAsync({ data: payload })
      }
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/file-storages'] })
      // 知识库设置的文件存储下拉读 config-options 聚合键，一并失效
      refreshKbOptions(queryClient)
      onClose()
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  /* v2：实时校验 → 页脚待完善 chips */
  const errors: string[] = []
  if (!name.trim()) errors.push('请填写实例名称')
  if (!type) errors.push('请选择存储类型')
  if (credentialRequired && credentialId == null) errors.push('请先绑定该云存储的凭据')

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      width="w-[min(660px,94vw)] sm:max-w-[min(660px,94vw)]"
      cards
      alerts={errors}
      title={`${editing ? '编辑' : '新建'}文件存储实例`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={Boolean(errors.length) || create.isPending || update.isPending}
            onClick={() => void save()}
          >
            保存
          </button>
        </>
      }
    >
      <FormCard icon={Database} title="基础信息">
        <div className="form-grid c2">
          <div className="field">
            <span className="label">
              实例名称 <span className="req">*</span>
            </span>
            <input
              className="input"
              placeholder="如：生产文档桶 / 备份桶"
              title={isBuiltin ? '内置实例不可改名；同一存储类型下实例名唯一' : '同一存储类型下实例名唯一（同类型可配置多个实例）'}
              value={name}
              disabled={isBuiltin}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="field" title={activeType?.description as unknown as string | undefined}>
            <span className="label">存储类型</span>
            <ProviderIconSelect
              ariaLabel="存储类型"
              disabled={!!editing}
              value={type}
              onValueChange={setType}
              placeholder="选择类型…"
              options={storageTypes.map((t) => ({ value: t.type, label: t.display_name || t.type }))}
            />
          </div>
        </div>
      </FormCard>

      <FormCard icon={Link2} title="连接参数" meta={credentialRequired ? <Pill tone="bad">需绑定凭据</Pill> : undefined}>
        {sensitiveNames.size > 0 ? (
          <div className="callout info">
            <Info className="ic" style={{ color: 'var(--info)' }} />
            <span>
              该类型的{' '}
              {[...sensitiveNames].map((n) => `「${n}」`).join('、')}
              为敏感参数，不在此填写：请先到「凭据库」为对应云厂商建档，再到下方绑定。
            </span>
          </div>
        ) : null}
        {connFields.length ? (
          <div className="form-grid c2" style={{ marginTop: sensitiveNames.size ? 8 : 0 }}>
            {connFields.map((f) => (
              <div className="field" key={f.name} title={f.help}>
                <span className="label">
                  {f.label} {f.required ? <span className="req">*</span> : null}
                </span>
                <input
                  className={`input${f.type === 'number' ? ' num' : ' mono'}`}
                  type={f.type === 'number' ? 'number' : 'text'}
                  placeholder={f.def || f.name}
                  value={conn[f.name] ?? ''}
                  onChange={(e) => setConn((c) => ({ ...c, [f.name]: e.target.value }))}
                />
              </div>
            ))}
          </div>
        ) : type ? (
          <div className="cell-sub">该类型无需连接参数（使用服务运行数据目录）。</div>
        ) : null}
        {type !== 'local' ? (
          <CredentialField
            value={credentialId}
            onChange={setCredentialId}
            provider={type}
            required={credentialRequired}
          />
        ) : null}
      </FormCard>

      <FormCard icon={PlugZap} title="连接测试" collapsible={false}>
        <div className="row">
          <button
            type="button"
            className={`btn sm${test.isPending ? ' loading' : ''}`}
            disabled={test.isPending || !type || (credentialRequired && credentialId == null)}
            onClick={() => void runTest()}
          >
            <PlugZap className="ic ic-sm" />
            测试连接
          </button>
          <ModelMgmtConnBadge status={testState} />
        </div>
      </FormCard>
    </ModelMgmtDrawer>
  )
}
