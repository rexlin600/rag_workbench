/**
 * 新建/编辑 · 解析引擎抽屉（数据与扩展 · 扩展引擎 → 解析引擎）。
 * - 远程引擎（MinerU / PaddleOCR-VL / OpenDataLoader / 云厂商解析服务）：
 *   类型目录 useListParsingEngineTypes 驱动连接参数，鉴权经凭据绑定；
 * - 内置引擎行（is_builtin）：本地代码解析能力，只读详情（解析方式 + 支持格式），
 *   启停在列表行内。
 */
import { Cpu, FileCheck, Info, Link2, PlugZap } from 'lucide-react'
import { FormCard, Kv, Pill } from '@/components/form-kit'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateParsingEngine,
  useListBindableCredentials,
  useListParsingEngineTypes,
  useTestParsingEngineConnection,
  useUpdateParsingEngine,
} from '@/api/generated/model-management/model-management'
import type { ParsingEngineView } from '@/api/generated/model'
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

type EngineTypeEntry = {
  type: string
  display_name?: string
  description?: string
  runtime_ready?: boolean
  connection_fields?: Array<Record<string, unknown>>
  supported_formats?: Array<Record<string, unknown>>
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

/** 凭据绑定下拉：候选 = 凭据库 active 凭据（云厂商 ak_sk/api_key）。 */
function CredentialField({
  value,
  onChange,
}: {
  value: number | null
  onChange: (v: number | null) => void
}) {
  // R5：后端 BINDING_KINDS 已含 parsing（能力过滤走注册表 parsing 声明）
  const bindable = useListBindableCredentials({ kind: 'parsing' })
  const data: unknown = bindable.data?.data
  const options = Array.isArray(data) ? data : []
  const current = options.find((o) => o.id === value) ?? null
  return (
    <div className="field">
      <span className="label">绑定凭据</span>
      <ProviderIconSelect
        ariaLabel="绑定凭据"
        value={value == null ? '' : String(value)}
        onValueChange={(v) => onChange(v === '' ? null : Number(v))}
        placeholder="不绑定（自部署免鉴权可留空）"
        options={[
          { value: '', label: '不绑定（自部署免鉴权可留空）', iconProvider: null, noValueHint: true },
          ...options.map((o) => ({
            value: String(o.id),
            label: `${o.name} · ${o.provider}`,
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

export function ParsingEngineDrawer({
  open,
  onClose,
  editing,
  defaultType,
}: {
  open: boolean
  onClose: () => void
  /** 编辑行（null = 新建） */
  editing: ParsingEngineView | null
  /** 新建时预选的引擎类型（类型详情页「注册实例」入口带入） */
  defaultType?: string
}) {
  const queryClient = useQueryClient()
  const typesQuery = useListParsingEngineTypes()
  const engineTypes: EngineTypeEntry[] = useMemo(
    () => (Array.isArray(typesQuery.data?.data) ? typesQuery.data.data : []) as EngineTypeEntry[],
    [typesQuery.data],
  )
  const create = useCreateParsingEngine()
  const update = useUpdateParsingEngine()
  const test = useTestParsingEngineConnection()

  const isBuiltin = editing?.is_builtin === true
  const [name, setName] = useState('')
  const [type, setType] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [credentialId, setCredentialId] = useState<number | null>(null)
  const [conn, setConn] = useState<Record<string, string>>({})
  const [testState, setTestState] = useState<'ok' | 'err' | 'untested' | 'testing'>('untested')

  const remoteTypes = useMemo(() => engineTypes.filter((t) => t.type !== 'builtin'), [engineTypes])
  const activeType = remoteTypes.find((t) => t.type === type)
  const connFields = useMemo(
    () =>
      (activeType?.connection_fields ?? [])
        .map(parseConnField)
        .filter((f) => f.name && !f.sensitive),
    [activeType],
  )

  useEffect(() => {
    if (!open) return
    if (editing && !editing.is_builtin) {
      setName(editing.engine_name)
      setType(editing.engine_type)
      setBaseUrl(editing.base_url ?? '')
      setCredentialId(editing.credential_id ?? null)
      setConn(
        Object.fromEntries(
          Object.entries((editing.parameters ?? {}) as Record<string, unknown>).map(
            ([k, v]) => [k, v == null ? '' : String(v)],
          ),
        ),
      )
    } else {
      setName('')
      setType(defaultType ?? '')
      setBaseUrl('')
      setCredentialId(null)
      setConn({})
    }
    setTestState('untested')
  }, [open, editing, defaultType])

  /* 类型切换 → 非敏感参数取该类型 schema 默认值（编辑态锁定类型） */
  useEffect(() => {
    if (!open || editing || !type) return
    const entry = remoteTypes.find((t) => t.type === type)
    const rec: Record<string, string> = {}
    for (const f of (entry?.connection_fields ?? []).map(parseConnField).filter((f) => f.name && !f.sensitive)) {
      rec[f.name] = f.def
    }
    setConn(rec)
    setBaseUrl(String((entry?.connection_fields ?? []).find((f) => f?.name === 'base_url')?.default ?? ''))
  }, [type, remoteTypes, open, editing])

  const runTest = async () => {
    setTestState('testing')
    try {
      const resp = await test.mutateAsync({
        data: { type: type || 'mineru', parameters: { ...conn, base_url: baseUrl }, credential_id: credentialId },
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
      toast.error('请选择引擎类型')
      return
    }
    if (!baseUrl.trim()) {
      toast.error('请填写服务地址（base_url）')
      return
    }
    const payload = {
      engine_type: type,
      engine_name: name.trim(),
      display_name: name.trim(),
      description: null,
      base_url: baseUrl.trim(),
      parameters: { ...conn, base_url: baseUrl.trim() },
      credential_id: credentialId,
      enabled: editing?.enabled ?? true,
    }
    try {
      if (editing) {
        await update.mutateAsync({ id: editing.id, data: payload })
      } else {
        await create.mutateAsync({ data: payload })
      }
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/parsing-engines'] })
      // 知识库设置的解析引擎下拉读 config-options 聚合键，一并失效
      refreshKbOptions(queryClient)
      onClose()
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  /* 内置引擎行：只读详情（类型/名称/格式由启动 bootstrap 按 loader 注册表管理） */
  if (editing && isBuiltin) {
    const formats = (editing.supported_formats ?? [])
      .map((f) => String((f as Record<string, unknown>).extension ?? ''))
      .filter(Boolean)
    return (
      <ModelMgmtDrawer open={open} onClose={onClose} wide cards title={`内置解析方式 · ${editing.display_name ?? editing.engine_name}`}>
        <FormCard icon={Cpu} title="内置解析方式" collapsible={false} meta={<Pill tone={editing.enabled === false ? 'muted' : 'good'}>{editing.enabled === false ? '已停用' : '启用中'}</Pill>}>
          <Kv
            rows={[
              ['解析方式标识', <span key="id" className="mono">{editing.engine_name}</span>],
              ['状态', editing.enabled === false ? '已停用（停用后不可被新解析任务选择）' : '启用中'],
              ['来源', 'loader 注册表同步（本地代码解析能力，随服务注册）'],
            ]}
          />
          <div style={{ marginTop: 8 }}>
            <span className="label">支持格式 <span className="fpill">{formats.length} 种</span></span>
            <div className="row wrap" style={{ gap: 6, marginTop: 4 }}>
              {formats.length ? (
                formats.map((ext) => (
                  <span key={ext} className="pill mono">.{ext}</span>
                ))
              ) : (
                <span className="muted">—</span>
              )}
            </div>
          </div>
          {editing.description ? (
            <div className="callout info" style={{ marginTop: 8 }}>{editing.description}</div>
          ) : null}
          <div className="note tip" style={{ marginTop: 8 }}>
            <Info aria-hidden />
            内置引擎不可删除与改名；如需更换解析方式可在知识库加工配置中选择其他启用的引擎。
          </div>
        </FormCard>
      </ModelMgmtDrawer>
    )
  }

  /* v2：实时校验 → 页脚待完善 chips */
  const errors: string[] = []
  if (!name.trim()) errors.push('请填写实例名称')
  if (!type) errors.push('请选择引擎类型')
  if (!baseUrl.trim()) errors.push('请填写服务地址（base_url）')

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      width="w-[min(660px,94vw)] sm:max-w-[min(660px,94vw)]"
      cards
      alerts={errors}
      title={editing ? `编辑解析引擎 · ${editing.engine_name}` : '注册解析引擎（远程服务）'}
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
      <FormCard icon={Cpu} title="基础信息">
        <div className="form-grid c2">
          <div className="field">
            <span className="label">
              实例名称 <span className="req">*</span>
            </span>
            <input
              className="input"
              title="同一引擎类型下实例名唯一（可注册多套部署）"
              placeholder="如：MinerU 自建部署"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="field" title={activeType?.description}>
            <span className="label">引擎类型</span>
            <ProviderIconSelect
              ariaLabel="解析引擎类型"
              disabled={!!editing}
              value={type}
              onValueChange={setType}
              placeholder="选择类型…"
              options={remoteTypes.map((t) => ({ value: t.type, label: t.display_name || t.type }))}
            />
          </div>
        </div>
        {activeType && activeType.runtime_ready === false ? (
          <div className="callout info" style={{ marginTop: 8 }}>
            该引擎的解析执行接线尚未接入：可先注册并测试可达性，接入后即可在加工管线中选择。
          </div>
        ) : null}
      </FormCard>

      <FormCard icon={Link2} title="服务接入" meta={activeType?.supported_formats?.length ? <Pill>{activeType.supported_formats.length} 种格式</Pill> : undefined}>
        <div className="field">
          <span className="label">
            服务地址 <span className="req">*</span>
          </span>
          <input
            className="input mono"
            placeholder="http://127.0.0.1:18888"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
          />
        </div>
        {connFields.length ? (
          <div className="form-grid c2" style={{ marginTop: 8 }}>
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
        ) : null}
        <CredentialField value={credentialId} onChange={setCredentialId} />
        {activeType?.supported_formats?.length ? (
          <div className="field">
            <span className="label">
              <FileCheck className="fld-ic" aria-hidden />声明支持格式
            </span>
            <div className="row wrap" style={{ gap: 6 }}>
              {activeType.supported_formats.map((f, i) => (
                <span key={i} className="pill mono">
                  .{String(f.extension ?? '')}
                </span>
              ))}
            </div>
          </div>
        ) : null}
      </FormCard>

      <FormCard icon={PlugZap} title="连接测试" collapsible={false}>
        <div className="row">
          <button
            type="button"
            className={`btn sm${test.isPending ? ' loading' : ''}`}
            disabled={test.isPending || !type}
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
