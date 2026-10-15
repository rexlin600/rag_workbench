/**
 * 新建/编辑 · 向量库配置抽屉（数据与扩展 · 数据存储 → 向量数据库；单页全参数）：
 * 基础信息（配置名称/类型）+ 连接参数 + 高级设置（索引参数，对齐 WeKnora：默认折叠，
 * 收起 = 不提交索引参数、走引擎默认；编辑行已有索引参数时自动展开保留）一页填完，
 * 两组参数均按类型目录 useListVectorStoreTypes 的 connection_fields / index_fields
 * schema 驱动渲染——enum→下拉、boolean→开关、number→数字框（min/max）、
 * immutable→编辑态锁定；底部绑定凭据 + 连接测试 useTestVectorStoreConnection。
 * 敏感字段（账号/密码、API Key，目录 sensitive=true）不在表单中出现：
 * 先到「凭据库」建档，回此绑定（服务端解密后探测/连接，请求体无明文密钥）。
 * 状态启停在列表行内（useSetVectorStoreStatus）。
 */
import { AlertTriangle, ChevronDown, ChevronRight, Info, PlugZap } from 'lucide-react'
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

/** parameters 中拼一个 URI 展示（uri/dsn/url/endpoint/addr 优先，其次 host:port）。 */
export function vectorUri(params: Array<Record<string, unknown>> | undefined): string {
  const rec = vectorParamsToRecord(params)
  for (const k of ['uri', 'dsn', 'url', 'endpoint', 'addr', 'connection']) {
    const v = rec[k]
    if (typeof v === 'string' && v) return v
  }
  const host = rec.host ?? rec.hostname
  const port = rec.port
  if (typeof host === 'string' && host) return `${rec.scheme ? `${rec.scheme}://` : ''}${host}${port ? `:${port}` : ''}`
  return Object.entries(rec)
    .filter(([k]) => k !== 'collection_prefix' && k !== 'collection_name' && k !== 'index_name')
    .map(([, v]) => String(v))
    .join(' · ')
}

/** 列表「索引」列的徽标值：按各类型目录 index_fields 实际声明的键取第一个命中的。 */
export function vectorIndexLabel(rec: Record<string, unknown>): string | null {
  for (const k of ['index_type', 'metric_type', 'metric', 'distance', 'similarity', 'space_type']) {
    const v = rec[k]
    if (typeof v === 'string' && v) return v
    if (typeof v === 'number' && v) return String(v)
  }
  return null
}

/* ---- 类型目录字段 schema（loose dict）→ 强类型字段 ---- */

interface ConnField {
  name: string
  label: string
  type: string
  required: boolean
  def: string
  sensitive: boolean
  help?: string
  options?: string[]
  min?: number
  max?: number
  immutable?: boolean
}

function parseConnField(item: Record<string, unknown>): ConnField {
  const name = String(item.name ?? item.key ?? item.field ?? '')
  const options = Array.isArray(item.enum) ? item.enum.map((v) => String(v)) : []
  return {
    name,
    label: String(item.label ?? item.title ?? name),
    type: String(item.type ?? item.input_type ?? 'text'),
    required: item.required === true,
    def: item.default != null ? String(item.default) : '',
    sensitive: item.sensitive === true,
    help: item.help != null ? String(item.help) : item.description != null ? String(item.description) : undefined,
    options: options.length ? options : undefined,
    min: item.min != null ? Number(item.min) : undefined,
    max: item.max != null ? Number(item.max) : undefined,
    immutable: item.immutable === true,
  }
}

interface TypeEntry {
  type: string
  display_name: string
  description?: string
  use_default_connection?: boolean
  runtime_ready?: boolean
  connection_fields?: Array<Record<string, unknown>>
  index_fields?: Array<Record<string, unknown>>
}

/** 指定厂商（类型）某组字段（connection_fields / index_fields）的 schema 解析结果。 */
function fieldsOf(types: TypeEntry[], provider: string, group: 'connection_fields' | 'index_fields'): ConnField[] {
  const entry = types.find((t) => t.type === provider)
  return (entry?.[group] ?? []).map(parseConnField).filter((f) => f.name)
}

/** 指定厂商（类型）的敏感字段名集合（连接 + 索引两组，与后端 sensitive_field_names 同口径）：
 *  编辑回显与保存剔除共用。 */
function sensitiveNamesOf(types: TypeEntry[], provider: string): Set<string> {
  return new Set(
    [
      ...fieldsOf(types, provider, 'connection_fields'),
      ...fieldsOf(types, provider, 'index_fields'),
    ]
      .filter((f) => f.sensitive)
      .map((f) => f.name),
  )
}

/** 表单字符串值 → 请求参数值（number/boolean 归一；空串剔除）；非法数值返回 null 由调用方拦截。 */
function coerceOut(
  fields: ConnField[],
  state: Record<string, string>,
): Record<string, unknown> | null {
  const out: Record<string, unknown> = {}
  for (const f of fields) {
    const raw = state[f.name]
    if (raw == null || raw === '') continue
    if (f.type === 'number') {
      const n = Number(raw)
      if (!Number.isFinite(n)) {
        toast.error(`「${f.label}」应为数值`)
        return null
      }
      out[f.name] = n
    } else if (f.type === 'boolean') {
      out[f.name] = raw === 'true'
    } else {
      out[f.name] = raw
    }
  }
  return out
}

/** 单个 schema 字段的紧凑表单行：enum→下拉、boolean→开关（与标签同行）、
 *  number→数字框、其余→文本；说明文案不占行，悬停字段行（title）查看。 */
function SchemaField({
  f,
  value,
  onChange,
  locked,
}: {
  f: ConnField
  value: string
  onChange: (v: string) => void
  /** immutable 字段编辑态锁定（建库后不可改） */
  locked: boolean
}) {
  const disabled = locked && f.immutable
  const help = f.help ? `${f.help}${f.immutable ? '（建库后不可修改）' : ''}` : f.immutable ? '建库后不可修改' : undefined
  const req = f.required ? <span className="req">*</span> : null
  // URL 类字段（默认值以 http(s):// 开头，如接入点/服务地址）整行铺宽，避免长地址被三列挤压
  const wide = /^https?:\/\//.test(f.def)
  return (
    <div className="field" key={f.name} title={help} style={wide ? { gridColumn: '1 / -1' } : undefined}>
      {f.type === 'boolean' ? (
        <div className="spread" style={{ padding: '5px 0' }}>
          <span className="label" style={{ margin: 0 }}>
            {f.label} {req}
          </span>
          <input
            type="checkbox"
            className="switch"
            role="switch"
            aria-label={f.label}
            disabled={disabled}
            checked={value === 'true'}
            onChange={(e) => onChange(String(e.target.checked))}
          />
        </div>
      ) : (
        <>
          <span className="label">
            {f.label} {req}
          </span>
          {f.options ? (
            <ProviderIconSelect
              ariaLabel={f.label}
              disabled={disabled}
              value={value}
              onValueChange={onChange}
              options={f.options.map((v) => ({ value: v, label: v, iconProvider: null, noValueHint: true }))}
            />
          ) : (
            <input
              className={`input${f.type === 'number' ? ' num' : ' mono'}`}
              type={f.type === 'number' ? 'number' : 'text'}
              min={f.min}
              max={f.max}
              disabled={disabled}
              placeholder={f.def || f.name}
              value={value}
              onChange={(e) => onChange(e.target.value)}
            />
          )}
        </>
      )}
    </div>
  )
}

const GRID2 = { gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' } as const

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
  // 类型目录走 localStorage SWR（30min TTL）：label 中文化改版为查询键追加
  // 版本后缀，令存量缓存（无 label 字段）立即失效，避免页面继续直出英文字段名
  const typesQuery = useStableQuery(
    [...getListVectorStoreTypesQueryKey(), 'zh-labels-v1'],
    ({ signal }) => listVectorStoreTypes({ signal }),
  )
  const types = useMemo(
    () => (Array.isArray(typesQuery.data?.data) ? (typesQuery.data.data as TypeEntry[]) : []),
    [typesQuery.data],
  )
  const create = useCreateVectorStore()
  const update = useUpdateVectorStore()
  const test = useTestVectorStoreConnection()

  const [displayName, setDisplayName] = useState('')
  const [type, setType] = useState('')
  const [credentialId, setCredentialId] = useState<number | null>(null)
  const [conn, setConn] = useState<Record<string, string>>({})
  const [idx, setIdx] = useState<Record<string, string>>({})
  /** 高级设置（索引参数）折叠态：对齐 WeKnora——默认收起；收起 = 不提交索引参数（走引擎默认） */
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const [testState, setTestState] = useState<'ok' | 'err' | 'untested' | 'testing'>('untested')

  const activeType = types.find((t) => t.type === type)
  const allConnFields = useMemo(
    () => (activeType?.connection_fields ?? []).map(parseConnField).filter((f) => f.name),
    [activeType],
  )
  const allIdxFields = useMemo(
    () => (activeType?.index_fields ?? []).map(parseConnField).filter((f) => f.name),
    [activeType],
  )
  /** 敏感字段（账号/密码、API Key）不在表单出现，统一走凭据绑定 */
  const connFields = useMemo(() => allConnFields.filter((f) => !f.sensitive), [allConnFields])
  const idxFields = useMemo(() => allIdxFields.filter((f) => !f.sensitive), [allIdxFields])
  const sensitiveNames = useMemo(
    () =>
      new Set(
        [...allConnFields, ...allIdxFields].filter((f) => f.sensitive).map((f) => f.name),
      ),
    [allConnFields, allIdxFields],
  )

  useEffect(() => {
    if (!open) return
    if (editing) {
      const rec = vectorParamsToRecord(editing.parameters)
      // 存量行的敏感明文（迁移前数据）不回显也不回传，保存时自然剔除
      const keep = (k: string) => !sensitiveNamesOf(types, editing.provider).has(k)
      const toStr = (v: unknown) => (v == null ? '' : String(v))
      setDisplayName(editing.vector_db_display_name || editing.vector_db_name)
      setType(editing.provider)
      setCredentialId(editing.credential_id ?? null)
      setConn(Object.fromEntries(Object.entries(rec).filter(([k]) => keep(k)).map(([k, v]) => [k, toStr(v)])))
      // 索引参数缺失项按 schema 默认值补齐（建集合默认值，不改变既有连接语义）
      const idxRec: Record<string, string> = Object.fromEntries(
        Object.entries(rec).filter(([k]) => keep(k)).map(([k, v]) => [k, toStr(v)]),
      )
      for (const f of fieldsOf(types, editing.provider, 'index_fields')) {
        if (f.sensitive) continue
        if (!(f.name in idxRec)) idxRec[f.name] = f.def
      }
      setIdx(idxRec)
      // 已有索引参数的行自动展开高级区：折叠态保存会丢弃索引参数，不能静默发生
      setAdvancedOpen(
        fieldsOf(types, editing.provider, 'index_fields').some((f) => !f.sensitive && f.name in rec),
      )
    } else {
      setDisplayName('')
      setType('')
      setCredentialId(null)
      setConn({})
      setIdx({})
      setAdvancedOpen(false)
    }
    setTestState('untested')
  }, [open, editing, types])

  /* 类型切换 → 连接/索引参数取该类型 schema 默认值（高级区回归折叠） */
  useEffect(() => {
    if (!open || editing || !type) return
    const rec: Record<string, string> = {}
    for (const f of connFields) rec[f.name] = f.def
    setConn(rec)
    const idxRec: Record<string, string> = {}
    for (const f of idxFields) idxRec[f.name] = f.def
    setIdx(idxRec)
    setAdvancedOpen(false)
  }, [type, connFields, idxFields, open, editing])

  const runTest = async () => {
    const params = coerceOut(connFields, conn) ?? {}
    setTestState('testing')
    try {
      const resp = await test.mutateAsync({
        data: {
          type: type || 'milvus',
          parameters: params,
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
    if (!type) {
      toast.error('请选择向量库类型')
      return
    }
    const missing = connFields.find((f) => f.required && !(conn[f.name] ?? '').trim())
    if (missing) {
      toast.error(`请填写连接参数「${missing.label}」`)
      return
    }
    const connOut = coerceOut(connFields, conn)
    if (!connOut) return
    // 高级区收起 = 不提交索引参数（走引擎/建集合默认），对齐 WeKnora「收起即放弃高级配置」
    const idxOut = advancedOpen ? coerceOut(idxFields, idx) : {}
    if (idxOut === null) return
    const db = editing?.vector_db_name || name.toLowerCase().replace(/[^a-z0-9_-]+/g, '_').slice(0, 64) || 'vector_db'
    const payload = {
      provider: type,
      provider_display_name: activeType?.display_name ?? type,
      vector_db_name: db,
      vector_db_display_name: name,
      description: null,
      is_local: false,
      credential_id: credentialId,
      parameters: recordToVectorParams({ ...connOut, ...idxOut }),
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

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      wide
      title={`${editing ? '编辑' : '新建'}向量库配置`}
      subtitle={activeType ? activeType.description || activeType.display_name : '选择类型后展示连接与索引参数'}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn primary" disabled={saving} onClick={() => void save()}>
            {editing ? '保存' : '创建'}
          </button>
        </>
      }
    >
      {/* 基础信息（两列并排，紧凑；说明悬停查看） */}
      <div className="form-grid" style={GRID2}>
        <div className="field">
          <span className="label">
            配置名称 <span className="req">*</span>
          </span>
          <input
            className="input"
            placeholder="如：Milvus 主库"
            title={`实例标识 ${editing?.vector_db_name || displayName.toLowerCase().replace(/[^a-z0-9_-]+/g, '_').slice(0, 64) || 'vector_db'}`}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
          />
        </div>
        <div className="field" title={activeType?.description}>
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
        </div>
      </div>

      {activeType && activeType.runtime_ready === false ? (
        <div className="callout warn" style={{ marginBottom: 8, padding: '6px 10px', fontSize: 12.5 }}>
          <AlertTriangle className="ic" style={{ color: 'var(--warn)' }} />
          <span>
            检索引擎尚未适配：当前支持注册与连接测试，知识库绑定 / 入库检索待引擎适配后开放
          </span>
        </div>
      ) : null}
      {activeType && activeType.use_default_connection ? (
        <div className="callout info" style={{ marginBottom: 8, padding: '6px 10px', fontSize: 12.5 }}>
          <Info className="ic" style={{ color: 'var(--info)' }} />
          <span>
            内置默认库随服务自动注册；此处注册独立实例，host 留空则继承本服务 DATABASE_URL
          </span>
        </div>
      ) : null}

      {/* 连接参数（类型专属 schema 驱动；敏感字段经凭据绑定） */}
      {type ? (
        <div className="cond-block">
          <div className="spread" style={{ marginBottom: 6 }}>
            <span className="cond-t">连接参数</span>
            <span className="muted" style={{ fontSize: 12 }}>
              {activeType ? `${activeType.display_name} · schema 驱动` : '选择类型后展示'}
            </span>
          </div>
          {sensitiveNames.size > 0 ? (
            <div
              className="muted"
              style={{ fontSize: 12, marginBottom: 8 }}
              title={`${[...sensitiveNames].join('、')} 为敏感参数，不在此填写`}
            >
              {[...sensitiveNames].map((n) => `「${n}」`).join('、')}
              为敏感参数，经下方「绑定凭据」提供（先到「凭据库」建档）
            </div>
          ) : null}
          {connFields.length ? (
            <div className="form-grid">
              {connFields.map((f) => (
                <SchemaField
                  key={f.name}
                  f={f}
                  value={conn[f.name] ?? ''}
                  onChange={(v) => setConn((c) => ({ ...c, [f.name]: v }))}
                  locked={!!editing}
                />
              ))}
            </div>
          ) : (
            <div className="muted" style={{ fontSize: 12.5 }}>
              该类型暂未声明连接参数 schema，可注册后由引擎按缺省连接。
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

      {/* 高级设置（索引参数；对齐 WeKnora：默认折叠，收起 = 不提交、走引擎默认；dense 高密度排布） */}
      {type && idxFields.length ? (
        <div className="cond-block">
          <div className="spread">
            <button
              type="button"
              className="btn sm ghost"
              aria-expanded={advancedOpen}
              onClick={() => setAdvancedOpen((v) => !v)}
            >
              {advancedOpen ? <ChevronDown className="ic ic-sm" /> : <ChevronRight className="ic ic-sm" />}
              高级设置
            </button>
            <span className="muted" style={{ fontSize: 12 }}>
              {advancedOpen ? '索引参数 · 新建集合时的默认值' : '索引参数收起，使用引擎默认'}
            </span>
          </div>
          {advancedOpen ? (
            <div className="form-grid dense">
              {idxFields.map((f) => (
                <SchemaField
                  key={f.name}
                  f={f}
                  value={idx[f.name] ?? ''}
                  onChange={(v) => setIdx((s) => ({ ...s, [f.name]: v }))}
                  locked={!!editing}
                />
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      {/* 连接测试 */}
      <div className="field">
        <span className="label">连接测试</span>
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
          <span className="muted" style={{ fontSize: 12 }}>
            预计 1–2s
          </span>
        </div>
      </div>
    </ModelMgmtDrawer>
  )
}
