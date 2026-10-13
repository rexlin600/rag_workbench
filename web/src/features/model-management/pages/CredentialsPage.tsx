/**
 * CredentialsPage — /models/credentials（原型 credentials.html）。
 * 凭据库：MASTER_KEY 警示 + 统计卡 + 掩码列表（useListCredentials）+
 * 新建/编辑（ApiKeyField 写后即焚，留空=不变）/ 测试 / 轮换（useRotateCredential）/
 * 管理绑定（useGetCredentialBindings + useUpdateCredentialBindings）；删除被引用 409 → 自动打开绑定面板。
 */
import '@/features/model-management/model-mgmt.css'
import { CircleCheck, Clock, Copy, KeyRound, Link2, Pencil, Plus, PencilLine, Shield, ShieldAlert, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateCredential,
  useDeleteCredential,
  useGetCredentialBindings,
  useListCredentials,
  useRotateCredential,
  useTestCredentialConnection,
  useUpdateCredential,
  useUpdateCredentialBindings,
} from '@/api/generated/model-management/model-management'
import type { AxiosError } from 'axios'
import type { Credential as CredentialRow } from '@/api/generated/model'
import { formatDate } from '@/lib/format'
import { PROVIDER_BRANDS } from '../lib/catalog'
import { ModelMgmtApiKeyField, maskedCredentialText, type ApiKeyFieldType } from '../components/ModelMgmtApiKeyField'
import { ModelMgmtDialog } from '../components/ModelMgmtOverlay'
import { ModelMgmtProviderIcon } from '../components/ModelMgmtProviderIcon'
import { ModelMgmtPager } from '../components/ModelMgmtPager'

const PAGE_SIZE = 20

function ConfirmDialog({
  open,
  title,
  message,
  busy,
  onCancel,
  onConfirm,
}: {
  open: boolean
  title: string
  message: string
  busy?: boolean
  onCancel: () => void
  onConfirm: () => void
}) {
  return (
    <ModelMgmtDialog
      open={open}
      onClose={onCancel}
      title={title}
      icon={<Trash2 className="ic-lg" style={{ color: 'var(--destructive)' }} />}
      label={title}
      footer={
        <>
          <button type="button" className="btn" onClick={onCancel}>
            取消
          </button>
          <button type="button" className="btn danger" disabled={busy} onClick={onConfirm}>
            确认删除
          </button>
        </>
      }
    >
      {message}
    </ModelMgmtDialog>
  )
}

export function Component() {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [vendor, setVendor] = useState('all')
  const [typeFilter, setTypeFilter] = useState('all')

  const list = useListCredentials({ page, size: PAGE_SIZE })
  const rows = useMemo(() => (list.data?.data?.items ?? []) as CredentialRow[], [list.data])
  const total = list.data?.data?.total ?? rows.length

  const create = useCreateCredential()
  const update = useUpdateCredential()
  const del = useDeleteCredential()
  const rotate = useRotateCredential()
  const test = useTestCredentialConnection()
  const updateBindings = useUpdateCredentialBindings()

  /* 弹窗状态 */
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<CredentialRow | null>(null)
  const [rotating, setRotating] = useState<CredentialRow | null>(null)
  const [binding, setBinding] = useState<CredentialRow | null>(null)
  const [deleting, setDeleting] = useState<CredentialRow | null>(null)

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['/api/v1/credentials'] })

  const filtered = rows.filter((r) => {
    if (vendor !== 'all' && r.provider !== vendor) return false
    if (typeFilter !== 'all' && r.credential_type !== typeFilter) return false
    return true
  })

  const activeCount = useMemo(() => rows.filter((r) => r.status === 'active').length, [rows])
  const archivedCount = useMemo(() => rows.filter((r) => r.status !== 'active').length, [rows])

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>模型管理</span>
              <span>/</span>凭据库
            </div>
            <h1>凭据库</h1>
          </div>
          <div className="actions">
            <button type="button" className="btn primary" onClick={() => setCreateOpen(true)}>
              <Plus className="ic ic-sm" />
              新建凭据
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        {/* MASTER_KEY 警示 */}
        <div className="callout warn" style={{ marginBottom: 'var(--sp-4)' }}>
          <ShieldAlert className="ic" style={{ color: 'var(--warn)' }} />
          <span>
            <b>MASTER_KEY 是唯一解密密钥</b>
            ：丢失后所有凭据不可恢复，轮换时需重新加密全部凭据。请按运维手册备份并定期轮换。
          </span>
        </div>

        <div className="grid g4" style={{ marginBottom: 'var(--sp-4)' }}>
          <div className="stat">
            <div className="k">
              <KeyRound className="ic ic-sm" />
              凭据总数
            </div>
            <div className="v">
              {total}
              <span className="unit">条</span>
            </div>
          </div>
          <div className="stat">
            <div className="k">
              <CircleCheck className="ic ic-sm" />
              活跃
            </div>
            <div className="v">
              {activeCount}
              <span className="unit">条</span>
            </div>
          </div>
          <div className="stat">
            <div className="k">
              <Clock className="ic ic-sm" />
              已归档
            </div>
            <div className="v">
              {archivedCount}
              <span className="unit">条</span>
            </div>
          </div>
          <div className="stat">
            <div className="k">
              <Shield className="ic ic-sm" />
              加密存储 AES-GCM
            </div>
            <div className="v">
              256
              <span className="unit">bit</span>
            </div>
          </div>
        </div>

        <div className="toolbar">
          <select className="select" style={{ width: 150 }} aria-label="厂商筛选" value={vendor} onChange={(e) => setVendor(e.target.value)}>
            <option value="all">全部厂商</option>
            {PROVIDER_BRANDS.map((b) => (
              <option key={b.value} value={b.value}>
                {b.label}
              </option>
            ))}
          </select>
          <select className="select" style={{ width: 140 }} aria-label="类型筛选" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="all">全部类型</option>
            <option value="api_key">API Key</option>
            <option value="ak_sk">AK · SK</option>
          </select>
        </div>

        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>名称</th>
                <th>厂商</th>
                <th>密钥</th>
                <th>绑定资源</th>
                <th>状态</th>
                <th className="sortable">添加时间</th>
                <th style={{ width: 250 }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr key={r.id}>
                  <td className="cell-main">{r.name}</td>
                  <td>
                    <div className="row">
                      <ModelMgmtProviderIcon provider={r.provider} />
                      {r.provider}
                    </div>
                  </td>
                  <td>
                    <div className="key-cell">
                      <span className="mono">{maskedCredentialText(r)}</span>
                      {r.credential_type === 'ak_sk' ? <span className="badge neutral">AK·SK</span> : null}
                      <button
                        type="button"
                        className="btn ghost icon sm"
                        title="复制掩码（明文永不回显）"
                        aria-label="复制掩码"
                        onClick={() => {
                          void navigator.clipboard?.writeText(maskedCredentialText(r))
                          toast.success('掩码已复制（明文永不回显）')
                        }}
                      >
                        <Copy className="ic ic-sm" />
                      </button>
                    </div>
                  </td>
                  <td>
                    {r.bound_config_ids?.length ? (
                      <span className="badge neutral" title={`配置行 ID：${r.bound_config_ids.join(', ')}`}>
                        {r.bound_config_ids.length} 项绑定
                      </span>
                    ) : (
                      <span className="muted">未绑定 · 通过「绑定」关联</span>
                    )}
                  </td>
                  <td>
                    {r.status === 'active' ? (
                      <span className="badge ok">
                        <span className="dot" />
                        有效
                      </span>
                    ) : (
                      <span className="badge neutral">已停用</span>
                    )}
                  </td>
                  <td className="num">{formatDate(r.created_at)}</td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <button
                        type="button"
                        className="op-link"
                        title={r.status === 'active' ? '测试连接' : '凭据已停用 · 无法测试'}
                        disabled={r.status !== 'active' || test.isPending}
                        onClick={() =>
                          test.mutate(
                            { id: r.id },
                            {
                              onSuccess: (resp) => {
                                const result = resp.data
                                if (result.ok) toast.success(`密钥有效${result.latency_ms != null ? ` · 延迟 ${result.latency_ms}ms` : ''}`)
                                else toast.error(`测试失败：${result.message}`)
                              },
                            },
                          )
                        }
                      >
                        <Link2 className="ic ic-sm" />
                        <span>测试</span>
                      </button>
                      <button type="button" className="op-link" title="编辑" onClick={() => setEditing(r)}>
                        <Pencil className="ic ic-sm" />
                        <span>编辑</span>
                      </button>
                      <button type="button" className="op-link" title="管理绑定" onClick={() => setBinding(r)}>
                        <Link2 className="ic ic-sm" />
                        <span>绑定</span>
                      </button>
                      <button type="button" className="op-link" title="轮换密钥" onClick={() => setRotating(r)}>
                        <PencilLine className="ic ic-sm" />
                        <span>轮换</span>
                      </button>
                      <button type="button" className="op-link danger" title="删除" onClick={() => setDeleting(r)}>
                        <Trash2 className="ic ic-sm" />
                        <span>删除</span>
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {filtered.length === 0 ? (
            <div className="empty">
              <div className="e-ic">
                <KeyRound className="ic" />
              </div>
              <div className="e-t">暂无凭据</div>
              <p>点击右上角「新建凭据」创建第一条密钥（提交即 AES-GCM 加密入库、写后即焚）。</p>
            </div>
          ) : null}
        </div>
        <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
      </main>

      {/* ===== 新建凭据 ===== */}
      <CreateCredentialDialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        busy={create.isPending}
        onCreate={async (body) => {
          await create.mutateAsync({ data: body })
          toast.success(`凭据已创建：${body.name} · AES-GCM 加密入库（写后即焚）`)
          await invalidate()
          setCreateOpen(false)
        }}
      />

      {/* ===== 编辑凭据（密钥留空 = 不变） ===== */}
      <CredentialFormDialog
        open={!!editing}
        title="编辑凭据"
        editing={editing}
        busy={update.isPending}
        onClose={() => setEditing(null)}
        onSubmit={async (name, provider, type, keys) => {
          if (!editing) return
          await update.mutateAsync({
            id: editing.id,
            data: {
              name,
              provider,
              credential_type: type,
              api_key: keys.apiKey || undefined,
              access_key: keys.accessKey || undefined,
              secret_key: keys.secretKey || undefined,
            },
          })
          toast.success(`凭据已更新：${name}${keys.apiKey || keys.accessKey || keys.secretKey ? ' · 新密钥已加密入库' : ''}`)
          await invalidate()
          setEditing(null)
        }}
      />

      {/* ===== 轮换 ===== */}
      <CredentialFormDialog
        open={!!rotating}
        title="轮换密钥"
        subtitle={rotating ? `${rotating.name} · 旧密钥加密归档，rotated_at 刷新` : undefined}
        editing={rotating}
        rotateMode
        busy={rotate.isPending}
        onClose={() => setRotating(null)}
        onSubmit={async (_name, _provider, type, keys) => {
          if (!rotating) return
          if (type === 'ak_sk' && !keys.accessKey && !keys.secretKey) {
            toast.error('请填写至少一项新密钥')
            return
          }
          if (type === 'api_key' && !keys.apiKey) {
            toast.error('请填写新 API Key')
            return
          }
          await rotate.mutateAsync({
            id: rotating.id,
            data: { api_key: keys.apiKey || undefined, access_key: keys.accessKey || undefined, secret_key: keys.secretKey || undefined },
          })
          toast.success(`已轮换：${rotating.name} · 旧密钥归档`)
          await invalidate()
          setRotating(null)
        }}
      />

      {/* ===== 管理绑定 ===== */}
      {binding ? (
        <BindingsDialog
          credential={binding}
          busy={updateBindings.isPending}
          onClose={() => setBinding(null)}
          onSave={async (items) => {
            await updateBindings.mutateAsync({ id: binding.id, data: { items } })
            toast.success(`绑定关系已更新 · ${items.filter((it) => it.credential_id === binding.id).length} 项配置使用该凭据`)
            await invalidate()
            setBinding(null)
          }}
        />
      ) : null}

      <ConfirmDialog
        open={!!deleting}
        title="删除凭据"
        message={`确认删除凭据「${deleting?.name ?? ''}」？若仍被模型配置引用将返回 409，可先解绑。`}
        busy={del.isPending}
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          if (!deleting) return
          del.mutate(
            { id: deleting.id },
            {
              onSuccess: () => {
                toast.success(`已删除：${deleting.name}`)
                setDeleting(null)
                void invalidate()
              },
              onError: (error) => {
                const status = (error as AxiosError).response?.status
                if (status === 409) {
                  toast.info('凭据仍被引用（409），已为你打开绑定面板以解绑')
                  setBinding(deleting)
                  setDeleting(null)
                }
              },
            },
          )
        }}
      />
    </div>
  )
}

/* ================= 新建/编辑/轮换共享表单弹窗 ================= */

type Keys = { apiKey: string; accessKey: string; secretKey: string }

function CredentialFormDialog({
  open,
  title,
  subtitle,
  editing,
  rotateMode,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean
  title: string
  subtitle?: string
  editing: CredentialRow | null
  rotateMode?: boolean
  busy?: boolean
  onClose: () => void
  onSubmit: (name: string, provider: string, type: ApiKeyFieldType, keys: Keys) => Promise<void>
}) {
  const [name, setName] = useState('')
  const [provider, setProvider] = useState('openai')
  const [type, setType] = useState<ApiKeyFieldType>('api_key')
  const [keys, setKeys] = useState<Keys>({ apiKey: '', accessKey: '', secretKey: '' })
  const [initializedFor, setInitializedFor] = useState<number | null>(null)

  // 打开时按编辑行回填（密钥不回显：写后即焚，仅掩码回显）
  if (open && editing && initializedFor !== editing.id) {
    setInitializedFor(editing.id)
    setName(editing.name)
    setProvider(editing.provider)
    setType(editing.credential_type as ApiKeyFieldType)
    setKeys({ apiKey: '', accessKey: '', secretKey: '' })
  }
  if (!open && initializedFor !== null) setInitializedFor(null)

  return (
    <ModelMgmtDialog
      open={open}
      onClose={onClose}
      icon={rotateMode ? <PencilLine className="ic-lg" style={{ color: 'var(--primary)' }} /> : <Pencil className="ic-lg" style={{ color: 'var(--primary)' }} />}
      title={subtitle ? <span>{title}<span className="cell-sub" style={{ fontWeight: 400 }}>{subtitle}</span></span> : title}
      label={title}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={busy}
            onClick={() => void onSubmit(name.trim(), provider, type, keys)}
          >
            <Shield className="ic ic-sm" />
            {rotateMode ? '确认轮换' : '保存'}
          </button>
        </>
      }
    >
      <div className="field">
        <span className="label">
          名称 <span className="req">*</span>
        </span>
        <input className="input" placeholder="如：OpenAI · 生产密钥" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <span className="label">厂商</span>
        <select className="select" value={provider} onChange={(e) => setProvider(e.target.value)}>
          {PROVIDER_BRANDS.map((b) => (
            <option key={b.value} value={b.value}>
              {b.label}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <span className="label">凭据类型</span>
        <select className="select" value={type} onChange={(e) => setType(e.target.value as ApiKeyFieldType)}>
          <option value="api_key">API Key</option>
          <option value="ak_sk">AK · SK</option>
        </select>
        <span className="help">大部分厂商仅需 API Key；火山方舟 / 百度千帆 / 阿里云 RAM 等为 AK·SK 双密钥</span>
      </div>
      <ModelMgmtApiKeyField idPrefix="mm-cred" type={type} editMode={!rotateMode} onChange={setKeys} />
    </ModelMgmtDialog>
  )
}

function CreateCredentialDialog({
  open,
  onClose,
  busy,
  onCreate,
}: {
  open: boolean
  onClose: () => void
  busy?: boolean
  onCreate: (body: { name: string; provider: string; credential_type: 'api_key' | 'ak_sk'; api_key?: string; access_key?: string; secret_key?: string }) => Promise<void>
}) {
  const [name, setName] = useState('')
  const [provider, setProvider] = useState('openai')
  const [type, setType] = useState<ApiKeyFieldType>('api_key')
  const [keys, setKeys] = useState<Keys>({ apiKey: '', accessKey: '', secretKey: '' })

  const submit = async () => {
    if (!name.trim()) {
      toast.error('请填写凭据名称')
      return
    }
    if (type === 'api_key' && !keys.apiKey.trim()) {
      toast.error('请填写 API Key')
      return
    }
    if (type === 'ak_sk' && (!keys.accessKey.trim() || !keys.secretKey.trim())) {
      toast.error('请填写 AccessKey ID 与 Secret Key')
      return
    }
    await onCreate({
      name: name.trim(),
      provider,
      credential_type: type,
      api_key: keys.apiKey.trim() || undefined,
      access_key: keys.accessKey.trim() || undefined,
      secret_key: keys.secretKey.trim() || undefined,
    })
    setName('')
    setKeys({ apiKey: '', accessKey: '', secretKey: '' })
  }

  return (
    <ModelMgmtDialog
      open={open}
      onClose={onClose}
      title="新建凭据"
      icon={<KeyRound className="ic-lg" style={{ color: 'var(--primary)' }} />}
      label="新建凭据"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn primary" disabled={busy} onClick={() => void submit()}>
            <Shield className="ic ic-sm" />
            创建并加密入库
          </button>
        </>
      }
    >
      <div className="field">
        <span className="label">
          名称 <span className="req">*</span>
        </span>
        <input className="input" placeholder="如：OpenAI · 生产密钥" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <span className="label">厂商</span>
        <select className="select" value={provider} onChange={(e) => setProvider(e.target.value)}>
          {PROVIDER_BRANDS.map((b) => (
            <option key={b.value} value={b.value}>
              {b.label}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <span className="label">凭据类型</span>
        <select className="select" value={type} onChange={(e) => setType(e.target.value as ApiKeyFieldType)}>
          <option value="api_key">API Key</option>
          <option value="ak_sk">AK · SK</option>
        </select>
        <span className="help">大部分厂商仅需 API Key；火山方舟 / 百度千帆 / 阿里云 RAM 等为 AK·SK 双密钥</span>
      </div>
      <ModelMgmtApiKeyField idPrefix="mm-cred-new" type={type} onChange={setKeys} />
    </ModelMgmtDialog>
  )
}

/* ================= 管理绑定弹窗 ================= */

function BindingsDialog({
  credential,
  busy,
  onClose,
  onSave,
}: {
  credential: CredentialRow
  busy?: boolean
  onClose: () => void
  onSave: (items: Array<{ config_type: 'llm' | 'embedding' | 'rerank' | 'web_search'; config_id: number; credential_id: number | null }>) => Promise<void>
}) {
  const bindingsQuery = useGetCredentialBindings(credential.id)
  const items = bindingsQuery.data?.data?.items ?? []
  const [checked, setChecked] = useState<Record<string, boolean>>({})
  const [initializedFor, setInitializedFor] = useState<number | null>(null)

  const key = (configType: string, configId: number) => `${configType}:${configId}`
  if (items.length && initializedFor !== credential.id) {
    setInitializedFor(credential.id)
    setChecked(Object.fromEntries(items.map((it) => [key(it.config_type, it.config_id), it.credential_id === credential.id])))
  }

  const CONFIG_TYPE_LABEL: Record<string, string> = {
    llm: 'LLM',
    embedding: 'Embed',
    rerank: 'Rerank',
    web_search: 'WebSearch',
  }

  return (
    <ModelMgmtDialog
      open
      onClose={onClose}
      title={`管理绑定 · ${credential.name}`}
      icon={<Link2 className="ic-lg" style={{ color: 'var(--primary)' }} />}
      label="管理绑定"
      width={560}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={busy || items.length === 0}
            onClick={() =>
              void onSave(
                items.map((it) => ({
                  config_type: it.config_type,
                  config_id: it.config_id,
                  // 勾选 → 绑到本凭据；取消勾选且原本绑在本凭据 → 解绑；绑定到其他凭据的保持不变
                  credential_id: checked[key(it.config_type, it.config_id)]
                    ? credential.id
                    : it.credential_id === credential.id
                      ? null
                      : it.credential_id,
                })),
              )
            }
          >
            <Link2 className="ic ic-sm" />
            保存绑定
          </button>
        </>
      }
    >
      <p style={{ marginBottom: 10 }}>勾选使用此凭据的模型配置，保存后绑定关系立即生效（配置侧凭据下拉同步更新）：</p>
      {items.length === 0 ? (
        <div className="muted" style={{ fontSize: 13 }}>
          暂无可绑定的配置行（先到大模型 / 嵌入 / 重排 / 网络搜索页创建配置）。
        </div>
      ) : (
        <div className="bind-list">
          {items.map((it) => (
            <label className="bind-row" key={key(it.config_type, it.config_id)}>
              <input
                type="checkbox"
                className="checkbox"
                checked={!!checked[key(it.config_type, it.config_id)]}
                onChange={(e) => setChecked((c) => ({ ...c, [key(it.config_type, it.config_id)]: e.target.checked }))}
              />
              <span className="flex1">
                {it.config_name} <span className="mono">{it.config_type}</span>
              </span>
              <span className="badge neutral">{CONFIG_TYPE_LABEL[it.config_type] ?? it.config_type}</span>
            </label>
          ))}
        </div>
      )}
    </ModelMgmtDialog>
  )
}
