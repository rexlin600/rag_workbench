/**
 * 新建/编辑 · 图数据库连接抽屉（数据与扩展 · 数据存储 → 图数据库）。
 * 引擎类型目录 useListGraphStoreTypes 驱动（当前仅 neo4j；memgraph /
 * falkordb / nebula 已从支持范围剔除）：切换类型带出默认连接参数。
 * R5 凭据绑定收口：账号密码不落本表——用户名/密码经「绑定凭据」选择器
 * 托管凭据库（basic 类型凭据），保存只带 credential_id；服务端校验
 * 需鉴权引擎必绑，连通测试由服务端按凭据解密探测。
 */
import { Database, Link2, PlugZap } from 'lucide-react'
import { FormCard, Pill } from '@/components/form-kit'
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
import { ModelMgmtCredentialSelect } from '@/features/model-management/components/ModelMgmtCredentialSelect'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { refreshKbOptions } from '@/lib/kbCache'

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

const DEFAULTS: Record<string, { uri: string; database: string }> = {
  neo4j: { uri: 'bolt://localhost:7687', database: 'neo4j' },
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
  const [credentialId, setCredentialId] = useState<number | null>(null)
  const [database, setDatabase] = useState('neo4j')
  const [isDefault, setIsDefault] = useState(true)

  const activeType = engineTypes.find((t) => t.type === engineType)
  const runtimeReady = activeType ? activeType.runtime_ready !== false : true
  const boltLike = engineType === 'neo4j'

  /* 目录里 password 标 required 的口径 → 该引擎需要鉴权（须绑定凭据） */
  const authRequired = fieldOf(activeType, 'password')?.required ?? true

  useEffect(() => {
    if (!open) return
    if (editing) {
      setName(editing.name)
      setEngineType(editing.engine_type ?? 'neo4j')
      setUri(editing.uri)
      setCredentialId(editing.credential_id ?? null)
      setDatabase(editing.database ?? '')
      setIsDefault(editing.is_default ?? true)
    } else {
      const d = DEFAULTS.neo4j
      setName('')
      setEngineType('neo4j')
      setUri(d.uri)
      setCredentialId(null)
      setDatabase(d.database)
      setIsDefault(true)
    }
  }, [open, editing])

  /* 类型切换 → 带出该引擎的默认连接参数（编辑态锁定类型） */
  const switchEngine = (next: string) => {
    setEngineType(next)
    const d = DEFAULTS[next] ?? DEFAULTS.neo4j
    setUri(d.uri)
    setDatabase(d.database)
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
    if (authRequired && credentialId == null) {
      toast.error('请绑定凭据（该引擎需要账号密码鉴权，先到「凭据库」建档）')
      return
    }
    const payload = {
      name: name.trim(),
      engine_type: engineType,
      uri: uri.trim(),
      credential_id: credentialId,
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
        if (!result.data.ok) {
          toast.warning(`已保存，但连接测试失败：${result.data.message}`)
        }
      }
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/graph-stores'] })
      // 知识库设置的图数据库下拉读 config-options 聚合键，一并失效
      refreshKbOptions(queryClient)
      onClose()
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  /* v2：实时校验 → 页脚待完善 chips */
  const errors: string[] = []
  if (!name.trim()) errors.push('请填写连接名')
  if (boltLike && !uri.trim().startsWith('bolt://') && !uri.trim().startsWith('neo4j://')) errors.push('连接地址需以 bolt:// 或 neo4j:// 开头')
  if (authRequired && credentialId == null) errors.push('请绑定凭据（该引擎需要账号密码鉴权）')

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      width="w-[min(660px,94vw)] sm:max-w-[min(660px,94vw)]"
      cards
      alerts={errors}
      title={`${editing ? '编辑' : '新建'}图数据库连接`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn" disabled={Boolean(errors.length) || create.isPending || update.isPending} onClick={() => void save(false)}>
            保存
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={Boolean(errors.length) || create.isPending || update.isPending}
            onClick={() => void save(true)}
          >
            <PlugZap className="ic ic-sm" />
            测试并保存
          </button>
        </>
      }
    >
      <FormCard icon={Database} title="基础信息">
        <div className="form-grid c2">
          <div className="field">
            <span className="label">
              连接名 <span className="req">*</span>
            </span>
            <input className="input" placeholder="如：生产 Neo4j" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="field" title="Neo4j 已适配构图引擎（Bolt 协议）">
            <span className="label">引擎类型</span>
            <ProviderIconSelect
              ariaLabel="图数据库引擎类型"
              disabled={!!editing}
              value={engineType}
              onValueChange={switchEngine}
              options={engineTypes.map((t) => ({ value: t.type, label: t.display_name || t.type }))}
            />
          </div>
        </div>
        {!runtimeReady ? (
          <div className="callout info" style={{ marginTop: 8 }}>
            该引擎的构图/查询适配器尚未接入：可先注册连接并测试可达性，适配接入后即可用于图谱构建。
          </div>
        ) : null}
      </FormCard>

      <FormCard icon={Link2} title="连接与凭据" meta={<Pill tone="muted">凭据托管 · 不落明文</Pill>}>
        <div className="field">
          <span className="label">
            连接地址 <span className="req">*</span>
          </span>
          <input
            className="input mono"
            title={boltLike ? '支持 bolt:// 或 neo4j:// 协议；集群可使用 neo4j+s://' : 'host:port 或引擎原生连接串'}
            placeholder="bolt://localhost:7687"
            value={uri}
            onChange={(e) => setUri(e.target.value)}
          />
        </div>
        <div className="form-grid c3" style={{ marginTop: 8 }}>
          <div>
            <ModelMgmtCredentialSelect
              kind="graph"
              provider={engineType}
              value={credentialId}
              onChange={setCredentialId}
            />
          </div>
          <div className="field">
            <span className="label">数据库名</span>
            <input className="input mono" value={database} onChange={(e) => setDatabase(e.target.value)} />
          </div>
          <div className="field">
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
      </FormCard>
    </ModelMgmtDrawer>
  )
}
