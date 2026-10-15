/**
 * 新建/编辑 · 图数据库连接抽屉（数据与扩展 · 数据存储 → 图数据库）。
 * 引擎类型目录 useListGraphStoreTypes 驱动（neo4j / memgraph 已适配构图引擎，
 * falkordb / nebula 支持注册与连通测试）：切换类型带出默认连接参数。
 * 密码 AES-GCM 密文入库（password 留空表示编辑时不改密码），响应只回掩码。
 */
import { PlugZap } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateGraphStore,
  useListGraphStoreTypes,
  useTestGraphStoreConnection,
  useUpdateGraphStore,
} from '@/api/generated/model-management/model-management'
import type { GraphStoreView } from '@/api/generated/model'
import { ModelMgmtDrawer } from '@/features/model-management/components/ModelMgmtOverlay'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'

interface EngineField {
  name: string
  def: string
  required: boolean
  sensitive: boolean
  description?: string
}

type EngineTypeEntry = { type: string; display_name?: string; connection_fields?: Array<Record<string, unknown>>; runtime_ready?: boolean }

function fieldOf(type: EngineTypeEntry | undefined, name: string): EngineField | null {
  const hit = (type?.connection_fields ?? []).find((f) => f && f.name === name)
  if (!hit) return null
  return {
    name,
    def: hit.default != null ? String(hit.default) : '',
    required: hit.required === true,
    sensitive: hit.sensitive === true,
    description: hit.description != null ? String(hit.description) : undefined,
  }
}

const DEFAULTS: Record<string, { uri: string; user: string; database: string }> = {
  neo4j: { uri: 'bolt://localhost:7687', user: 'neo4j', database: 'neo4j' },
  memgraph: { uri: 'bolt://localhost:7687', user: '', database: '' },
  falkordb: { uri: 'localhost:6379', user: '', database: '' },
  nebula: { uri: 'localhost:9669', user: 'root', database: '' },
}

export function GraphStoreDrawer({
  open,
  onClose,
  editing,
}: {
  open: boolean
  onClose: () => void
  editing: GraphStoreView | null
}) {
  const queryClient = useQueryClient()
  const create = useCreateGraphStore()
  const update = useUpdateGraphStore()
  const test = useTestGraphStoreConnection()
  const typesQuery = useListGraphStoreTypes()
  const engineTypes: EngineTypeEntry[] = useMemo(
    () => (Array.isArray(typesQuery.data?.data) ? typesQuery.data.data : []) as EngineTypeEntry[],
    [typesQuery.data],
  )

  const [name, setName] = useState('')
  const [engineType, setEngineType] = useState('neo4j')
  const [uri, setUri] = useState('bolt://localhost:7687')
  const [user, setUser] = useState('neo4j')
  const [password, setPassword] = useState('')
  const [database, setDatabase] = useState('neo4j')
  const [isDefault, setIsDefault] = useState(true)

  const activeType = engineTypes.find((t) => t.type === engineType)
  const runtimeReady = activeType ? activeType.runtime_ready !== false : true
  const boltLike = engineType === 'neo4j' || engineType === 'memgraph'

  /* 目录里 password 标 required 的口径：memgraph 免鉴权可不填 */
  const passwordRequired = (fieldOf(activeType, 'password')?.required ?? true) && !editing

  useEffect(() => {
    if (!open) return
    if (editing) {
      setName(editing.name)
      setEngineType(editing.engine_type ?? 'neo4j')
      setUri(editing.uri)
      setUser(editing.user ?? '')
      setPassword('')
      setDatabase(editing.database ?? '')
      setIsDefault(editing.is_default ?? true)
    } else {
      const d = DEFAULTS.neo4j
      setName('')
      setEngineType('neo4j')
      setUri(d.uri)
      setUser(d.user)
      setPassword('')
      setDatabase(d.database)
      setIsDefault(true)
    }
  }, [open, editing])

  /* 类型切换 → 带出该引擎的默认连接参数（编辑态锁定类型） */
  const switchEngine = (next: string) => {
    setEngineType(next)
    const d = DEFAULTS[next] ?? DEFAULTS.neo4j
    setUri(d.uri)
    setUser(d.user)
    setDatabase(d.database)
    setPassword('')
  }

  const save = async (withTest: boolean) => {
    if (!name.trim()) {
      toast.error('请填写连接名')
      return
    }
    if (boltLike && !uri.trim().startsWith('bolt://') && !uri.trim().startsWith('neo4j://')) {
      toast.error('连接地址需以 bolt:// 或 neo4j:// 开头')
      return
    }
    if (!editing && passwordRequired && !password) {
      toast.error('请填写密码')
      return
    }
    const payload = {
      name: name.trim(),
      engine_type: engineType,
      uri: uri.trim(),
      user: user.trim() || undefined,
      password: password || undefined,
      database: database.trim() || undefined,
      is_default: isDefault,
    }
    try {
      let saved: GraphStoreView
      if (editing) {
        const resp = await update.mutateAsync({ id: editing.id, data: payload })
        saved = resp.data
      } else {
        const resp = await create.mutateAsync({ data: payload })
        saved = resp.data
      }
      if (withTest) {
        const result = await test.mutateAsync({ id: saved.id })
        if (result.data.ok) {
          toast.success(`连接测试通过${result.data.latency_ms != null ? ` · 延迟 ${result.data.latency_ms}ms` : ''}`)
        } else {
          toast.warning(`已保存，但连接测试失败：${result.data.message}`)
        }
      }
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/graph-stores'] })
      toast.success(`${editing ? '已保存' : '已创建'}：${name.trim()}`)
      onClose()
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      wide
      title={`${editing ? '编辑' : '新建'}图数据库连接`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn" disabled={create.isPending || update.isPending} onClick={() => void save(false)}>
            保存
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={create.isPending || update.isPending}
            onClick={() => void save(true)}
          >
            <PlugZap className="ic ic-sm" />
            测试并保存
          </button>
        </>
      }
    >
      <div className="field">
        <span className="label">
          连接名 <span className="req">*</span>
        </span>
        <input className="input" placeholder="如：生产 Neo4j" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <span className="label">引擎类型</span>
        <ProviderIconSelect
          ariaLabel="图数据库引擎类型"
          disabled={!!editing}
          value={engineType}
          onValueChange={switchEngine}
          options={engineTypes.map((t) => ({ value: t.type, label: t.display_name || t.type }))}
        />
        <span className="help">
          neo4j 与 memgraph 已适配构图引擎；falkordb / nebula 支持注册与连通测试
          {editing ? '（编辑态不可切换引擎）' : ''}
        </span>
      </div>
      {!runtimeReady ? (
        <div className="callout info" style={{ padding: '8px 12px', fontSize: '12.5px' }}>
          该引擎的构图/查询适配器尚未接入：可先注册连接并测试可达性，适配接入后即可用于图谱构建。
        </div>
      ) : null}
      <div className="field">
        <span className="label">
          连接地址 <span className="req">*</span>
        </span>
        <input className="input mono" placeholder="bolt://localhost:7687" value={uri} onChange={(e) => setUri(e.target.value)} />
        <span className="help">
          {boltLike ? '支持 bolt:// 或 neo4j:// 协议；集群可使用 neo4j+s://' : 'host:port 或引擎原生连接串'}
        </span>
      </div>
      <div className="form-grid" style={{ marginBottom: 14 }}>
        <div>
          <span className="label">用户名</span>
          <input className="input mono" value={user} onChange={(e) => setUser(e.target.value)} />
        </div>
        <div>
          <span className="label">
            密码 {passwordRequired ? <span className="req">*</span> : null}
          </span>
          <input
            className="input mono"
            type="password"
            placeholder={editing ? '留空表示不修改密码' : passwordRequired ? '登录密码' : '免鉴权可留空'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <div>
          <span className="label">数据库名</span>
          <input className="input mono" value={database} onChange={(e) => setDatabase(e.target.value)} />
        </div>
        <div>
          <span className="label">角色</span>
          <ProviderIconSelect
            ariaLabel="连接角色"
            value={isDefault ? 'primary' : 'backup'}
            onValueChange={(v) => setIsDefault(v === 'primary')}
            options={[
              { value: 'primary', label: '主', iconProvider: null, noValueHint: true },
              { value: 'backup', label: '备', iconProvider: null, noValueHint: true },
            ]}
          />
        </div>
      </div>
      <span className="help">密码按 AES-256-GCM 密文入库，页面与接口均不回显明文</span>
    </ModelMgmtDrawer>
  )
}
