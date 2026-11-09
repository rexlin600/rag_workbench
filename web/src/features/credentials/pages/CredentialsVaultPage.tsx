/**
 * CredentialsVaultPage — /credentials（配置中心 · 凭据库独立页）。
 *
 * 凭据本体管理页（厂商数据重构后为扁平列表）：厂商能力声明已随内置目录同步
 * 下线，场景页签失去数据源，列表改为 厂商 / 类型 / 搜索 三个筛选 + 分页凭据列表
 * （名称 / 厂商 / 密钥掩码 / 状态），行内操作 = 测试 / 编辑 / 轮换 / 删除，
 * 工具栏「新建凭据」——凭据的基础管理全部收敛在本页列表操作区，页面不承载
 * 绑定动作、不展示绑定信息：绑定发生在使用处（模型配置 / 数据与扩展各类抽屉
 * 的「绑定凭据」选择器），凭据更新（含轮换）后所有引用方运行时自动取最新值。
 * 内置解析器等免鉴权能力无需凭据，不在本页管理范围。旧深链
 * /credentials?tab=data&scene=… 原地忽略（同页扁平化）。
 */
import '@/features/model-management/model-mgmt.css'
import { KeyRound, Link2, Pencil, Plus, PencilLine, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { RefreshButton, ToolbarSearch } from '@/components/mgmt-bits'
import {
  useCreateCredential,
  useDeleteCredential,
  useListCredentials,
  useListProviderOptions,
  useRotateCredential,
  useTestCredentialConnection,
  useUpdateCredential,
} from '@/api/generated/model-management/model-management'
import type { Credential as CredentialRow, ProviderOption } from '@/api/generated/model'
import { DEFAULT_PAGE_SIZE } from '@/lib/pagination'
import { maskedCredentialText } from '@/features/model-management/components/ModelMgmtApiKeyField'
import { ModelMgmtProviderIcon, ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { ModelMgmtPager } from '@/features/model-management/components/ModelMgmtPager'
import { CreateCredentialDrawer } from '../components/CreateCredentialDrawer'
import { ConfirmDialog, CredentialFormDialog } from '../components/CredentialFormDialog'

export function Component() {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [vendor, setVendor] = useState('all')
  const [typeFilter, setTypeFilter] = useState('all')
  const [query, setQuery] = useState('')

  const list = useListCredentials({ page, size })
  const providersQuery = useListProviderOptions()
  // Array.isArray 防御：意外响应形态按空列表处理
  const providerOptions = useMemo(() => {
    const data: unknown = providersQuery.data?.data
    return (Array.isArray(data) ? data : []) as ProviderOption[]
  }, [providersQuery.data])
  /** provider → 注册表选项（场景徽章 / 测试可测性查表用）。 */
  const optionByProvider = useMemo(() => {
    const m = new Map<string, (typeof providerOptions)[number]>()
    for (const o of providerOptions) m.set(o.value, o)
    return m
  }, [providerOptions])

  const rows = useMemo(() => (list.data?.data?.items ?? []) as CredentialRow[], [list.data])
  const total = list.data?.data?.total ?? rows.length

  const create = useCreateCredential()
  const update = useUpdateCredential()
  const del = useDeleteCredential()
  const rotate = useRotateCredential()
  const test = useTestCredentialConnection()

  /* 弹窗状态 */
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<CredentialRow | null>(null)
  const [rotating, setRotating] = useState<CredentialRow | null>(null)
  const [deleting, setDeleting] = useState<CredentialRow | null>(null)

  // 凭据变更同时失效「可绑定凭据」下拉数据（模型/向量库等绑定处的凭据选择器），
  // 否则新增/轮换后在使用方下拉里看不到最新凭据
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['/api/v1/credentials'] })
    void queryClient.invalidateQueries({ queryKey: ['/api/v1/credentials/bindable'] })
  }

  const filtered = rows.filter((r) => {
    if (vendor !== 'all' && r.provider !== vendor) return false
    if (typeFilter !== 'all' && r.credential_type !== typeFilter) return false
    if (query.trim()) {
      const q = query.trim().toLowerCase()
      const hay = [r.name, r.provider, r.endpoint ?? '', optionByProvider.get(r.provider)?.label ?? '']
        .join(' ').toLowerCase()
      if (!hay.includes(q)) return false
    }
    return true
  })

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <h1>凭据库</h1>
            <p className="sub">
              全站唯一密钥源：新增 / 编辑 / 轮换 / 测试统一在此管理；模型与数据扩展在使用处绑定凭据，
              凭据更新后引用方运行时自动取最新值。
            </p>
          </div>
        </div>
      </header>

      <main className="content">
        <div className="toolbar">
          <ToolbarSearch
            value={query}
            onChange={(v) => { setQuery(v); setPage(1) }}
            placeholder="搜索名称 / 厂商 / 接入点"
            ariaLabel="搜索凭据"
            width={260}
          />
          <div style={{ width: 315 }}>
            <ProviderIconSelect
              ariaLabel="厂商筛选"
              value={vendor}
              onValueChange={(v) => { setVendor(v); setPage(1) }}
              placeholder="全部厂商"
              searchPlaceholder="搜索厂商…"
              options={[
                { value: 'all', label: '全部厂商', iconProvider: null },
                ...providerOptions.map((o) => ({ value: o.value, label: o.label || o.value, iconUrl: o.icon_url || null })),
              ]}
            />
          </div>
          <div style={{ width: 140 }}>
            <ProviderIconSelect
              ariaLabel="类型筛选"
              value={typeFilter}
              onValueChange={(v) => { setTypeFilter(v); setPage(1) }}
              options={[
                { value: 'all', label: '全部类型', iconProvider: null },
                { value: 'api_key', label: 'API Key', iconProvider: null, noValueHint: true },
                { value: 'ak_sk', label: 'AK · SK', iconProvider: null, noValueHint: true },
                { value: 'basic', label: '账号密码', iconProvider: null, noValueHint: true },
              ]}
            />
          </div>
          <span className="flex1" />
          <RefreshButton queryKeys={['/api/v1/credentials']} />
          <button type="button" className="btn primary" onClick={() => setCreateOpen(true)}>
            <Plus className="ic ic-sm" />
            新建凭据
          </button>
        </div>

        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>名称</th>
                <th>厂商</th>
                <th>密钥</th>
                <th>状态</th>
                <th style={{ width: 240 }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => {
                const option = optionByProvider.get(r.provider)
                /* 测试按钮可测性：不可测厂商（联网搜索/本地推理/未入册标识）与
                 * 缺 Endpoint 的向量库凭据一律禁用，悬浮给出原因（后端
                 * credential_test_* 字段是唯一口径）。 */
                const testBlockedReason =
                  r.status !== 'active'
                    ? '凭据已停用 · 无法测试'
                    : !option
                      ? '厂商未入厂商管理 · 暂不支持自动连通性测试'
                      : option.credential_test_supported === false
                        ? option.credential_test_note || '该厂商暂不支持自动连通性测试'
                        : option.credential_test_requires_endpoint && !r.endpoint
                          ? '该厂商接入点为实例专属地址，请先在凭据中填写 Endpoint 后再测试'
                          : null
                return (
                  <tr key={r.id}>
                    <td className="cell-main">
                      {r.name}
                      {r.endpoint ? <div className="cell-sub mono">{r.endpoint}</div> : null}
                    </td>
                    <td>
                      <div className="row">
                        <ModelMgmtProviderIcon provider={r.provider} />
                        <span>{option?.label || r.provider}</span>
                      </div>
                    </td>
                    <td>
                      <div className="key-cell">
                        <span className="mono">{maskedCredentialText(r)}</span>
                        {r.credential_type === 'ak_sk' ? <span className="badge neutral">AK·SK</span> : null}
                      </div>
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
                    <td>
                      {/* 操作列不换行（4 项动作一行放下；溢出走表格横向滚动） */}
                      <div className="row" style={{ gap: 8, whiteSpace: 'nowrap' }}>
                        <button
                          type="button"
                          className="op-link"
                          title={testBlockedReason ?? '测试连接'}
                          disabled={!!testBlockedReason || test.isPending}
                          onClick={() =>
                            test.mutate(
                              { id: r.id },
                              {
                                onSuccess: (resp) => {
                                  const result = resp.data
                                  if (!result.ok) toast.error(`测试失败：${result.message}`)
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
                )
              })}
            </tbody>
          </table>
          {filtered.length === 0 ? (
            <div className="empty">
              <div className="e-ic">
                <KeyRound className="ic" />
              </div>
              <div className="e-t">暂无凭据</div>
              <p>
                点击右上角「新建凭据」创建密钥（提交即 AES-GCM 加密入库、写后即焚）。同厂商可建多条凭据（生产/测试隔离），使用处按厂商选择绑定。
              </p>
            </div>
          ) : null}
        </div>
        <ModelMgmtPager
          total={total}
          page={page}
          size={size}
          onPageChange={setPage}
          onSizeChange={(s) => { setSize(s); setPage(1) }}
        />
      </main>

      {/* ===== 新建凭据（右侧抽屉） ===== */}
      <CreateCredentialDrawer
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        busy={create.isPending}
        onCreate={async (body) => {
          await create.mutateAsync({ data: body })
          await invalidate()
          setCreateOpen(false)
        }}
      />

      {/* ===== 编辑凭据（仅元数据；密钥加密存储不可回显，更换走「轮换」） ===== */}
      <CredentialFormDialog
        open={!!editing}
        title="编辑凭据"
        editing={editing}
        busy={update.isPending}
        onClose={() => setEditing(null)}
        onSubmit={async (name, provider, type, endpoint, keys) => {
          if (!editing) return
          await update.mutateAsync({
            id: editing.id,
            data: {
              name,
              provider,
              credential_type: type,
              endpoint: endpoint || undefined,
              api_key: keys.apiKey || undefined,
              access_key: keys.accessKey || undefined,
              secret_key: keys.secretKey || undefined,
              username: keys.username || undefined,
              password: keys.password || undefined,
            },
          })
          await invalidate()
          setEditing(null)
        }}
      />

      {/* ===== 轮换（旧密钥归档；引用方运行时自动取最新值） ===== */}
      <CredentialFormDialog
        open={!!rotating}
        title="轮换密钥"
        subtitle={rotating ? `${rotating.name} · 旧密钥加密归档，rotated_at 刷新` : undefined}
        editing={rotating}
        rotateMode
        busy={rotate.isPending}
        onClose={() => setRotating(null)}
        onSubmit={async (_name, _provider, type, _endpoint, keys) => {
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
          await invalidate()
          setRotating(null)
        }}
      />

      <ConfirmDialog
        open={!!deleting}
        title="删除凭据"
        message={`确认删除凭据「${deleting?.name ?? ''}」？被模型配置引用的凭据无法删除（需先在使用处改绑）。`}
        busy={del.isPending}
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          if (!deleting) return
          del.mutate(
            { id: deleting.id },
            {
              onSuccess: () => {
                setDeleting(null)
                void invalidate()
              },
            },
          )
        }}
      />
    </div>
  )
}
