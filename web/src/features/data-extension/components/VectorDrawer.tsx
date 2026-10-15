/**
 * 新建/编辑 · 向量库配置抽屉（数据与扩展 · 数据存储 → 向量数据库；三步向导）：
 * 1 基础信息（配置名称/类型）→ 2 连接参数（类型目录 useListVectorStoreTypes schema 驱动
 * + 绑定凭据）→ 3 高级设置（集合前缀/索引类型/dim 对齐 + 连接测试 useTestVectorStoreConnection）。
 * 敏感字段（账号/密码、API Key，目录 sensitive=true）不在表单中出现：
 * 先到「凭据库」建档，回此绑定（服务端解密后探测/连接，请求体无明文密钥）。
 * 状态启停在列表行内（useSetVectorStoreStatus）。
 */
import { ChevronLeft, ChevronRight, Info, PlugZap } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateVectorStore,
  useTestVectorStoreConnection,
  useUpdateVectorStore,
  listVectorStoreTypes,
  getListVectorStoreTypesQueryKey,
} from '@/api/generated/model-management/model-management'
import { useStableQuery } from '@/hooks/useStableQuery'
import type { VectorStoreView } from '@/api/generated/model'
import { ModelMgmtCredentialSelect } from '@/features/model-management/components/ModelMgmtCredentialSelect'
import { ModelMgmtDrawer } from '@/features/model-management/components/ModelMgmtOverlay'
import { ModelMgmtConnBadge } from '@/features/model-management/components/ModelMgmtPills'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'

/* ---- parameters 列表（[{name,value}] / 单键 dict 双口径）↔ Record ---- */

export function vectorParamsToRecord(params: Array<Record<string, unknown>> | undefined): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const item of params ?? []) {
    if (!item || typeof item !== 'object') continue
    const name = (item.name ?? item.key ?? item.field) as string | undefined
    if (typeof name === 'string' && 'value' in item) {
      out[name] = item.value
      continue
    }
    for (const [k, v] of Object.entries(item)) {
      if (k !== 'name' && k !== 'key' && k !== 'label' && k !== 'field') out[k] = v
    }
  }
  return out
}

export function recordToVectorParams(rec: Record<string, unknown>): Array<Record<string, unknown>> {
  return Object.entries(rec).map(([name, value]) => ({ name, value }))
}

/** parameters 中拼一个 URI 展示（uri/dsn/url/endpoint 优先，其次 host:port）。 */
export function vectorUri(params: Array<Record<string, unknown>> | undefined): string {
  const rec = vectorParamsToRecord(params)
  for (const k of ['uri', 'dsn', 'url', 'endpoint', 'connection']) {
    const v = rec[k]
    if (typeof v === 'string' && v) return v
  }
  const host = rec.host ?? rec.hostname
  const port = rec.port
  if (typeof host === 'string' && host) return `${rec.scheme ? `${rec.scheme}://` : ''}${host}${port ? `:${port}` : ''}`
  return Object.entries(rec)
    .filter(([k]) => !['collection_prefix', 'index_type', 'dim_align'].includes(k))
    .map(([, v]) => String(v))
    .join(' · ')
}

interface ConnField {
  name: string
  label: string
  type: string
  required: boolean
  def: string
  sensitive: boolean
  help?: string
}

function parseConnField(item: Record<string, unknown>): ConnField {
  const name = String(item.name ?? item.key ?? item.field ?? '')
  return {
    name,
    label: String(item.label ?? item.title ?? name),
    type: String(item.type ?? item.input_type ?? 'text'),
    required: item.required === true,
    def: item.default != null ? String(item.default) : '',
    sensitive: item.sensitive === true,
    help: item.help != null ? String(item.help) : item.description != null ? String(item.description) : undefined,
  }
}

const STEPS = ['基础信息', '连接参数', '高级设置'] as const

/** 指定厂商（类型）的敏感字段名集合：编辑回显与保存剔除共用。 */
function sensitiveNamesOf(
  types: Array<{ type: string; connection_fields?: Array<Record<string, unknown>> }>,
  provider: string,
): Set<string> {
  const entry = types.find((t) => t.type === provider)
  return new Set(
    (entry?.connection_fields ?? [])
      .filter((f) => f && f.sensitive === true)
      .map((f) => String(f.name ?? f.key ?? f.field ?? '')),
  )
}

export function VectorDrawer({
  open,
  onClose,
  editing,
}: {
  open: boolean
  onClose: () => void
  /** 编辑行（null = 新建） */
  editing: VectorStoreView | null
}) {
  const queryClient = useQueryClient()
  const typesQuery = useStableQuery(
    getListVectorStoreTypesQueryKey(),
    ({ signal }) => listVectorStoreTypes({ signal }),
  )
  const types = Array.isArray(typesQuery.data?.data) ? typesQuery.data.data : []
  const create = useCreateVectorStore()
  const update = useUpdateVectorStore()
  const test = useTestVectorStoreConnection()

  const [step, setStep] = useState(1)
  const [displayName, setDisplayName] = useState('')
  const [type, setType] = useState('')
  const [credentialId, setCredentialId] = useState<number | null>(null)
  const [conn, setConn] = useState<Record<string, string>>({})
  const [prefix, setPrefix] = useState('grwb_')
  const [indexType, setIndexType] = useState('HNSW')
  const [dimAlign, setDimAlign] = useState('follow')
  const [testState, setTestState] = useState<'ok' | 'err' | 'untested' | 'testing'>('untested')

  const activeType = types.find((t) => t.type === type)
  const allConnFields = useMemo(
    () => (activeType?.connection_fields ?? []).map(parseConnField).filter((f) => f.name),
    [activeType],
  )
  /** 敏感字段（账号/密码、API Key）不在表单出现，统一走凭据绑定 */
  const connFields = useMemo(() => allConnFields.filter((f) => !f.sensitive), [allConnFields])
  const sensitiveNames = useMemo(
    () => new Set(allConnFields.filter((f) => f.sensitive).map((f) => f.name)),
    [allConnFields],
  )

  useEffect(() => {
    if (!open) return
    setStep(1)
    if (editing) {
      const rec = vectorParamsToRecord(editing.parameters)
      setDisplayName(editing.vector_db_display_name || editing.vector_db_name)
      setType(editing.provider)
      setCredentialId(editing.credential_id ?? null)
      setPrefix(String(rec.collection_prefix ?? 'grwb_'))
      setIndexType(String(rec.index_type ?? 'HNSW'))
      setDimAlign(String(rec.dim_align ?? 'follow'))
      // 存量行的敏感明文（迁移前数据）不回显也不回传，保存时自然剔除
      setConn(
        Object.fromEntries(
          Object.entries(rec)
            .filter(([k]) => !sensitiveNamesOf(types, editing.provider).has(k))
            .map(([k, v]) => [k, v == null ? '' : String(v)]),
        ),
      )
    } else {
      setDisplayName('')
      setType('')
      setCredentialId(null)
      setConn({})
      setPrefix('grwb_')
      setIndexType('HNSW')
      setDimAlign('follow')
    }
    setTestState('untested')
  }, [open, editing, types])

  /* 类型切换 → 连接参数取该类型 schema 默认值 */
  useEffect(() => {
    if (!open || editing) return
    const rec: Record<string, string> = {}
    for (const f of connFields) rec[f.name] = f.def
    setConn(rec)
  }, [type, connFields, open, editing])

  const runTest = async () => {
    setTestState('testing')
    try {
      const resp = await test.mutateAsync({
        data: {
          type: type || 'milvus',
          parameters: { ...conn },
          credential_id: credentialId,
        },
      })
      const result = resp.data
      if (result.ok) {
        setTestState('ok')
        toast.success(`连接测试通过${result.latency_ms != null ? ` · 延迟 ${result.latency_ms}ms` : ''}`)
      } else {
        setTestState('err')
        toast.error(`连接测试失败：${result.message}`)
      }
    } catch {
      setTestState('err')
    }
  }

  const save = async () => {
    const name = displayName.trim()
    if (!name) {
      toast.error('请填写配置名称')
      return
    }
    const db = editing?.vector_db_name || name.toLowerCase().replace(/[^a-z0-9_-]+/g, '_').slice(0, 64) || 'vector_db'
    const payload = {
      provider: type || 'milvus',
      provider_display_name: activeType?.display_name ?? type,
      vector_db_name: db,
      vector_db_display_name: name,
      description: null,
      is_local: false,
      credential_id: credentialId,
      parameters: recordToVectorParams({
        ...conn,
        collection_prefix: prefix,
        index_type: indexType,
        dim_align: dimAlign,
      }),
      enable: editing?.enable ?? true,
      hybrid_support: 'none',
    }
    try {
      if (editing) {
        await update.mutateAsync({ provider: editing.provider, db: editing.vector_db_name, data: payload })
      } else {
        await create.mutateAsync({ data: payload })
      }
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/vector/stores'] })
      toast.success(`${editing ? '已保存' : '已创建'}：${name}`)
      onClose()
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  const saving = create.isPending || update.isPending

  /* 步骤推进：第 1 步要求名称与类型就绪 */
  const next = () => {
    if (step === 1) {
      if (!displayName.trim()) {
        toast.error('请填写配置名称')
        return
      }
      if (!type) {
        toast.error('请选择向量库类型')
        return
      }
    }
    setStep((s) => Math.min(3, s + 1))
  }

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      wide
      title={`${editing ? '编辑' : '新建'}向量库配置`}
      subtitle={`第 ${step} / ${STEPS.length} 步 · ${STEPS[step - 1]}`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          {step > 1 ? (
            <button type="button" className="btn" onClick={() => setStep((s) => s - 1)}>
              <ChevronLeft className="ic ic-sm" />
              上一步
            </button>
          ) : null}
          {step < STEPS.length ? (
            <button type="button" className="btn primary" onClick={next}>
              下一步
              <ChevronRight className="ic ic-sm" />
            </button>
          ) : (
            <button type="button" className="btn primary" disabled={saving} onClick={() => void save()}>
              <PlugZap className="ic ic-sm" />
              测试并保存
            </button>
          )}
        </>
      }
    >
      {/* 步骤条 */}
      <div className="row" style={{ gap: 8, marginBottom: 14 }}>
        {STEPS.map((label, i) => {
          const no = i + 1
          const active = no === step
          const done = no < step
          return (
            <span
              key={label}
              className="pill"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                ...(active
                  ? { background: 'color-mix(in oklab, var(--primary) 12%, var(--card))', color: 'var(--primary)' }
                  : done
                    ? { background: 'color-mix(in oklab, var(--ok) 12%, var(--card))', color: 'var(--ok)' }
                    : {}),
              }}
            >
              <b>{done ? '✓' : no}</b> {label}
            </span>
          )
        })}
      </div>

      {/* 第 1 步 · 基础信息 */}
      {step === 1 ? (
        <>
          <div className="field">
            <span className="label">
              配置名称 <span className="req">*</span>
            </span>
            <input
              className="input"
              placeholder="如：Milvus 主库"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
            <span className="help">
              实例标识 <code className="mono">{editing?.vector_db_name || displayName.toLowerCase().replace(/[^a-z0-9_-]+/g, '_').slice(0, 64) || 'vector_db'}</code>
            </span>
          </div>
          <div className="field">
            <span className="label">向量库类型</span>
            <ProviderIconSelect
              ariaLabel="向量库类型"
              disabled={!!editing}
              value={type}
              onValueChange={setType}
              placeholder="选择类型…"
              options={[
                ...types.map((t) => ({ value: t.type, label: t.display_name || t.type })),
                ...(type && !types.some((t) => t.type === type)
                  ? [{ value: type, label: type }]
                  : []),
              ]}
            />
            <span className="help">下一步展示该库所需的连接参数{editing ? '（编辑态不可切换类型）' : ''}</span>
          </div>
        </>
      ) : null}

      {/* 第 2 步 · 连接参数（类型专属 schema 驱动；敏感字段经凭据绑定） */}
      {step === 2 ? (
        <div className="cond-block">
          <div className="spread" style={{ marginBottom: 10 }}>
            <span className="cond-t">连接参数</span>
            <span className="muted" style={{ fontSize: 12 }}>
              {activeType ? `${activeType.display_name} · schema 驱动` : '选择类型后展示'}
            </span>
          </div>
          {sensitiveNames.size > 0 ? (
            <div className="callout info" style={{ marginBottom: 12 }}>
              <Info className="ic" style={{ color: 'var(--info)' }} />
              <span>
                该类型的{' '}
                {[...sensitiveNames].map((n) => `「${n}」`).join('、')}
                为敏感参数，不在此填写：请先到「凭据库」为该厂商建档（账号/密码成对录入），再到下方绑定。
              </span>
            </div>
          ) : null}
          {connFields.length ? (
            <div className="form-grid" style={{ gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' }}>
              {connFields.map((f) => (
                <div className="field" key={f.name}>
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
                  {f.help ? <span className="help">{f.help}</span> : null}
                </div>
              ))}
            </div>
          ) : (
            <div className="muted" style={{ fontSize: 12.5 }}>
              该类型暂未声明连接参数 schema，可在下一步的「高级参数」中直接填写键值。
            </div>
          )}
          <ModelMgmtCredentialSelect
            kind="vector"
            provider={type}
            value={credentialId}
            onChange={setCredentialId}
          />
        </div>
      ) : null}

      {/* 第 3 步 · 高级设置（集合前缀/索引/dim 对齐 + 连接测试） */}
      {step === 3 ? (
        <>
          <div className="field">
            <span className="label">集合前缀</span>
            <input className="input mono" value={prefix} onChange={(e) => setPrefix(e.target.value)} />
            <span className="help">
              知识库集合按 <span className="mono">前缀 + kb_id</span> 命名，便于按库隔离与清理
            </span>
          </div>
          <div className="form-grid" style={{ marginBottom: 14 }}>
            <div>
              <span className="label">索引类型</span>
              <ProviderIconSelect
                ariaLabel="索引类型"
                value={indexType}
                onValueChange={setIndexType}
                options={['HNSW', 'IVF_FLAT', 'FLAT'].map((t) => ({ value: t, label: t, iconProvider: null, noValueHint: true }))}
              />
              <span className="help">部分云向量库由服务商托管索引，选型不生效</span>
            </div>
            <div>
              <span className="label">dim 对齐</span>
              <ProviderIconSelect
                ariaLabel="向量维度对齐方式"
                value={dimAlign}
                onValueChange={setDimAlign}
                options={[
                  { value: 'follow', label: '跟随嵌入模型', iconProvider: null, noValueHint: true },
                  { value: 'manual', label: '手动指定', iconProvider: null, noValueHint: true },
                ]}
              />
            </div>
          </div>
          <div className="field">
            <span className="label">连接测试</span>
            <div className="row">
              <button
                type="button"
                className={`btn sm${test.isPending ? ' loading' : ''}`}
                disabled={test.isPending}
                onClick={() => void runTest()}
              >
                <PlugZap className="ic ic-sm" />
                测试连接
              </button>
              <ModelMgmtConnBadge status={testState} />
              <span className="muted" style={{ fontSize: 12 }}>
                预计 1–2s
              </span>
            </div>
          </div>
          <div className="callout info">
            <Info className="ic" style={{ color: 'var(--info)' }} />
            <span>
              连接参数以 parameters 键值落库（仅非敏感字段）；账号/密码、API Key
              由绑定的凭据提供（AES-GCM 加密 · 掩码回显），运行时服务端解密。
            </span>
          </div>
        </>
      ) : null}
    </ModelMgmtDrawer>
  )
}
