/**
 * 新建/编辑 · 向量库配置抽屉：类型目录（useListVectorStoreTypes）schema 驱动连接参数表单，
 * 连接测试（useTestVectorStoreConnection）+ 状态启停在列表行内（useSetVectorStoreStatus）。
 */
import { Info, PlugZap } from 'lucide-react'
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
import { ModelMgmtDrawer } from './ModelMgmtOverlay'
import { ModelMgmtConnBadge } from './ModelMgmtPills'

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
    help: item.help != null ? String(item.help) : item.description != null ? String(item.description) : undefined,
  }
}

export function ModelMgmtVectorDrawer({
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
  const types = typesQuery.data?.data ?? []
  const create = useCreateVectorStore()
  const update = useUpdateVectorStore()
  const test = useTestVectorStoreConnection()

  const [displayName, setDisplayName] = useState('')
  const [type, setType] = useState('')
  const [conn, setConn] = useState<Record<string, string>>({})
  const [prefix, setPrefix] = useState('grwb_')
  const [indexType, setIndexType] = useState('HNSW')
  const [dimAlign, setDimAlign] = useState('follow')
  const [testState, setTestState] = useState<'ok' | 'err' | 'untested' | 'testing'>('untested')

  const activeType = types.find((t) => t.type === type)
  const connFields = useMemo(
    () => (activeType?.connection_fields ?? []).map(parseConnField).filter((f) => f.name),
    [activeType],
  )

  useEffect(() => {
    if (!open) return
    if (editing) {
      const rec = vectorParamsToRecord(editing.parameters)
      setDisplayName(editing.vector_db_display_name || editing.vector_db_name)
      setType(editing.provider)
      setPrefix(String(rec.collection_prefix ?? 'grwb_'))
      setIndexType(String(rec.index_type ?? 'HNSW'))
      setDimAlign(String(rec.dim_align ?? 'follow'))
      setConn(Object.fromEntries(Object.entries(rec).map(([k, v]) => [k, v == null ? '' : String(v)])))
    } else {
      setDisplayName('')
      setType('')
      setConn({})
      setPrefix('grwb_')
      setIndexType('HNSW')
      setDimAlign('follow')
    }
    setTestState('untested')
  }, [open, editing])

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
        data: { type: type || 'milvus', parameters: { ...conn } },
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

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      wide
      title={`${editing ? '编辑' : '新建'}向量库配置`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn primary" disabled={saving} onClick={() => void save()}>
            <PlugZap className="ic ic-sm" />
            测试并保存
          </button>
        </>
      }
    >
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
        <select
          className="select"
          aria-label="向量库类型"
          value={type}
          disabled={!!editing}
          onChange={(e) => setType(e.target.value)}
        >
          <option value="">选择类型…</option>
          {types.map((t) => (
            <option key={t.type} value={t.type}>
              {t.display_name || t.type}
            </option>
          ))}
        </select>
        <span className="help">切换类型自动展示该库所需的连接参数{editing ? '（编辑态不可切换类型）' : ''}</span>
      </div>

      {/* 类型专属连接参数（类型目录 connection_fields schema 驱动） */}
      <div className="cond-block">
        <div className="spread" style={{ marginBottom: 10 }}>
          <span className="cond-t">连接参数</span>
          <span className="muted" style={{ fontSize: 12 }}>
            {activeType ? `${activeType.display_name} · schema 驱动` : '选择类型后展示'}
          </span>
        </div>
        {connFields.length ? (
          <div className="form-grid" style={{ gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' }}>
            {connFields.map((f) => (
              <div className="field" key={f.name}>
                <span className="label">
                  {f.label} {f.required ? <span className="req">*</span> : null}
                </span>
                <input
                  className={`input${f.type === 'password' ? ' mono' : f.type === 'number' ? ' num' : ' mono'}`}
                  type={f.type === 'password' ? 'password' : f.type === 'number' ? 'number' : 'text'}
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
            该类型暂未声明连接参数 schema，可在下方「高级参数」中直接填写键值。
          </div>
        )}
      </div>

      {/* 公共字段 */}
      <hr className="divider" />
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
          <select className="select" aria-label="索引类型" value={indexType} onChange={(e) => setIndexType(e.target.value)}>
            <option>HNSW</option>
            <option>IVF_FLAT</option>
            <option>FLAT</option>
          </select>
          <span className="help">部分云向量库由服务商托管索引，选型不生效</span>
        </div>
        <div>
          <span className="label">dim 对齐</span>
          <select className="select" aria-label="向量维度对齐方式" value={dimAlign} onChange={(e) => setDimAlign(e.target.value)}>
            <option value="follow">跟随嵌入模型</option>
            <option value="manual">手动指定</option>
          </select>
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
        <span>连接参数以 parameters 键值对落库；凭据类参数建议托管到凭据库（AES-GCM 加密 · 掩码回显）。</span>
      </div>
    </ModelMgmtDrawer>
  )
}
