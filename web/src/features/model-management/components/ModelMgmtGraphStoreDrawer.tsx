/**
 * 新建/编辑 · 图数据库连接抽屉（Neo4j）。cfg_graph_store：密码 AES-GCM 密文
 * 入库（password 留空表示编辑时不改密码），响应只回掩码。
 */
import { PlugZap } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateGraphStore,
  useTestGraphStoreConnection,
  useUpdateGraphStore,
} from '@/api/generated/model-management/model-management'
import type { GraphStoreView } from '@/api/generated/model'
import { ModelMgmtDrawer } from './ModelMgmtOverlay'

export function ModelMgmtGraphStoreDrawer({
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

  const [name, setName] = useState('')
  const [uri, setUri] = useState('bolt://localhost:7687')
  const [user, setUser] = useState('neo4j')
  const [password, setPassword] = useState('')
  const [database, setDatabase] = useState('neo4j')
  const [isDefault, setIsDefault] = useState(true)

  useEffect(() => {
    if (!open) return
    if (editing) {
      setName(editing.name)
      setUri(editing.uri)
      setUser(editing.user ?? 'neo4j')
      setPassword('')
      setDatabase(editing.database ?? 'neo4j')
      setIsDefault(editing.is_default ?? true)
    } else {
      setName('')
      setUri('bolt://localhost:7687')
      setUser('neo4j')
      setPassword('')
      setDatabase('neo4j')
      setIsDefault(true)
    }
  }, [open, editing])

  const save = async (withTest: boolean) => {
    if (!name.trim()) {
      toast.error('请填写连接名')
      return
    }
    if (!uri.trim().startsWith('bolt://') && !uri.trim().startsWith('neo4j://')) {
      toast.error('连接地址需以 bolt:// 或 neo4j:// 开头')
      return
    }
    if (!editing && !password) {
      toast.error('请填写密码')
      return
    }
    const payload = {
      name: name.trim(),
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
        <span className="label">
          连接地址 <span className="req">*</span>
        </span>
        <input className="input mono" placeholder="bolt://localhost:7687" value={uri} onChange={(e) => setUri(e.target.value)} />
        <span className="help">支持 bolt:// 或 neo4j:// 协议；集群可使用 neo4j+s://</span>
      </div>
      <div className="form-grid" style={{ marginBottom: 14 }}>
        <div>
          <span className="label">用户名</span>
          <input className="input mono" value={user} onChange={(e) => setUser(e.target.value)} />
        </div>
        <div>
          <span className="label">
            密码 {editing ? '' : <span className="req">*</span>}
          </span>
          <input
            className="input mono"
            type="password"
            placeholder={editing ? '留空表示不修改密码' : 'neo4j 登录密码'}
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
          <select className="select" aria-label="连接角色" value={isDefault ? 'primary' : 'backup'} onChange={(e) => setIsDefault(e.target.value === 'primary')}>
            <option value="primary">主</option>
            <option value="backup">备</option>
          </select>
        </div>
      </div>
      <span className="help">密码按 AES-256-GCM 密文入库，页面与接口均不回显明文</span>
    </ModelMgmtDrawer>
  )
}
