/**
 * CredentialsPage — /models/credentials（原型 credentials.html）。
 * 凭据库（R3 显式绑定口径）：MASTER_KEY 警示 + 掩码列表（useListCredentials）+
 * 新建（厂商下拉来自注册表 useListProviderOptions——含模型厂商与 infra 厂商，附能力声明；
 * ApiKeyField 写后即焚）/ 测试 / 轮换 / 编辑（仅元数据——密钥加密存储不可回显，
 * 更换密钥一律走「轮换」）。
 * 同厂商允许多条凭据（生产/测试等账号隔离），展示名全局唯一（重名 → 409）；
 * 配置行经 credential_id 显式绑定凭据，兼容性由厂商注册表 capabilities 决定
 * （绑定入口在各类模型配置抽屉；被引用的凭据不可删除 → 409）。
 */
import '@/features/model-management/model-mgmt.css'
import { KeyRound, Link2, Lock, Pencil, Plus, PencilLine, Shield, ShieldAlert, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { ToolbarSearch } from '@/components/mgmt-bits'
import { cn } from '@/lib/utils'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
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
import { ModelMgmtApiKeyField, maskedCredentialText, type ApiKeyFieldType } from '../components/ModelMgmtApiKeyField'
import { ModelMgmtDialog, ModelMgmtDrawer } from '../components/ModelMgmtOverlay'
import { ModelMgmtProviderCapabilityIcon, ModelMgmtProviderCapabilityPills } from '../components/ModelMgmtPills'
import { ModelMgmtProviderIcon, ProviderIconSelect } from '../components/ModelMgmtProviderIcon'
import { ModelMgmtPager } from '../components/ModelMgmtPager'
import { PROVIDER_CAPABILITIES, PROVIDER_CAPABILITY_BY_KEY } from '../lib/catalog'

type Keys = { apiKey: string; accessKey: string; secretKey: string; username: string; password: string }
const EMPTY_KEYS: Keys = { apiKey: '', accessKey: '', secretKey: '', username: '', password: '' }

/** 场景（能力）筛选由厂商能力注册表统一管理。 */
const CAPABILITY_ORDER = PROVIDER_CAPABILITIES.map((capability) => capability.key)
const capabilityLabel = (capability: string) => PROVIDER_CAPABILITY_BY_KEY.get(capability)?.label ?? capability

const SCENE_TABS: Array<{ key: string; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'llm', label: '大模型' },
  { key: 'embedding', label: '嵌入模型' },
  { key: 'rerank', label: '重排模型' },
  { key: 'vision', label: '视觉模型' },
  { key: 'asr', label: '语音识别' },
  { key: 'vector', label: '向量库' },
  { key: 'graph', label: '图数据库' },
  { key: 'storage', label: '文件存储' },
  { key: 'parsing', label: '文档解析' },
  { key: 'websearch', label: '网络搜索' },
]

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
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [activeScene, setActiveScene] = useState<string>('all')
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
  /** provider → 注册表选项（能力徽章 / 默认凭据形态查表用）。 */
  const optionByProvider = useMemo(() => {
    const m = new Map<string, (typeof providerOptions)[number]>()
    for (const o of providerOptions) m.set(o.value, o)
    return m
  }, [providerOptions])
  /** 场景筛选选项：注册表实际出现的能力（按既定中文口径排序，未知能力原样列出）。 */
  const sceneOptions = useMemo(() => {
    const seen = new Set<string>()
    for (const o of providerOptions) for (const c of o.capabilities ?? []) seen.add(c)
    const known = CAPABILITY_ORDER.filter((c) => seen.has(c))
    const extra = [...seen].filter((c) => !PROVIDER_CAPABILITY_BY_KEY.has(c)).sort()
    return [...known, ...extra]
  }, [providerOptions])

  const tabs = useMemo(() => {
    const knownKeys = new Set(SCENE_TABS.map((t) => t.key))
    const extraTabs = sceneOptions
      .filter((s) => !knownKeys.has(s))
      .map((s) => ({ key: s, label: capabilityLabel(s) }))
    return [...SCENE_TABS, ...extraTabs]
  }, [sceneOptions])

  const rows = useMemo(() => (list.data?.data?.items ?? []) as CredentialRow[], [list.data])
  const total = list.data?.data?.total ?? rows.length

  const tabCounts = useMemo(() => {
    const counts: Record<string, number> = { all: rows.length }
    for (const r of rows) {
      const caps = (optionByProvider.get(r.provider)?.capabilities ?? []) as string[]
      for (const c of caps) {
        counts[c] = (counts[c] ?? 0) + 1
      }
    }
    return counts
  }, [rows, optionByProvider])

  const availableVendors = useMemo(() => {
    if (activeScene === 'all') return providerOptions
    return providerOptions.filter((o) => (o.capabilities ?? []).includes(activeScene))
  }, [providerOptions, activeScene])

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

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['/api/v1/credentials'] })

  const filtered = rows.filter((r) => {
    if (vendor !== 'all' && r.provider !== vendor) return false
    if (typeFilter !== 'all' && r.credential_type !== typeFilter) return false
    if (activeScene !== 'all') {
      const caps = (optionByProvider.get(r.provider)?.capabilities ?? []) as string[]
      if (!caps.includes(activeScene)) return false
    }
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

        {/* 按场景分类展示多个 Tab（下划线激活态 + 实时计数徽标） */}
        <div className="toolbar" style={{ marginBottom: 'var(--sp-3)' }}>
          <div className="tabs" role="tablist" aria-label="按场景分类切换">
            {tabs.map((t) => (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={activeScene === t.key}
                className={cn('tab', activeScene === t.key && 'active')}
                onClick={() => {
                  setActiveScene(t.key)
                  setVendor('all')
                  setPage(1)
                }}
              >
                {t.label}
                <span className="cnt">{tabCounts[t.key] ?? 0}</span>
              </button>
            ))}
          </div>
        </div>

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
                ...availableVendors.map((o) => ({ value: o.value, label: o.label || o.value, iconUrl: o.icon_url || null })),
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
        </div>

        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>名称</th>
                <th>厂商</th>
                <th>能力</th>
                <th>密钥</th>
                <th>状态</th>
                <th style={{ width: 220 }}>操作</th>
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
                      ? '厂商未入注册表 · 暂不支持自动连通性测试'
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
                        {r.provider}
                      </div>
                    </td>
                    <td>
                      {/* 能力胶囊不换行（row 无 wrap），整行平铺；删去时间列后列宽充足 */}
                      <div className="row" style={{ gap: 4 }}>
                        {option ? (
                          <ModelMgmtProviderCapabilityPills capabilities={option.capabilities} />
                        ) : (
                          <span className="cell-sub">未入注册表</span>
                        )}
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
                      <div className="row wrap" style={{ gap: 8 }}>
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
              <div className="e-t">
                {activeScene !== 'all' ? `暂无「${capabilityLabel(activeScene)}」凭据` : '暂无凭据'}
              </div>
              <p>
                {activeScene !== 'all'
                  ? `当前场景暂未配置任何凭据。点击右上角「新建凭据」可直接为「${capabilityLabel(activeScene)}」创建密钥。`
                  : '点击右上角「新建凭据」创建密钥（提交即 AES-GCM 加密入库、写后即焚）。同厂商可建多条凭据（生产/测试隔离），在各模型配置中选择绑定。'}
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

      {/* ===== 新建凭据（右侧抽屉：字段较多，与模型配置类抽屉一致） ===== */}
      <CreateCredentialDrawer
        open={createOpen}
        presetScene={activeScene !== 'all' ? activeScene : undefined}
        onClose={() => setCreateOpen(false)}
        busy={create.isPending}
        onCreate={async (body) => {
          await create.mutateAsync({ data: body })
          toast.success(`凭据已创建：${body.name} · AES-GCM 加密入库（写后即焚）`)
          await invalidate()
          setCreateOpen(false)
        }}
      />

      {/* ===== 编辑凭据（回显厂商信息；密钥留空 = 不变，眼睛解码查看原值） ===== */}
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
          toast.success(`凭据已更新：${name}${keys.apiKey || keys.accessKey || keys.secretKey || keys.username || keys.password ? ' · 新密钥已加密入库' : ''}`)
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
          toast.success(`已轮换：${rotating.name} · 旧密钥归档`)
          await invalidate()
          setRotating(null)
        }}
      />

      <ConfirmDialog
        open={!!deleting}
        title="删除凭据"
        message={`确认删除凭据「${deleting?.name ?? ''}」？被模型配置引用的凭据无法删除（需先改绑）。`}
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
            },
          )
        }}
      />
    </div>
  )
}

/* ================= 新建/编辑/轮换共享表单弹窗 ================= */

/** 厂商选择：注册表统一数据源（useListProviderOptions，含模型厂商 + infra 厂商 + 能力声明）。
 * 交互与模型配置抽屉的厂商下拉（CatalogPicker）同款：ProviderIconSelect 扁平列表 +
 * 弹层内搜索（选项 >10 自动出现）+ 尾部特殊项「手动输入标识」（对应 CatalogPicker 的
 * 自定义厂商项）。选中后展示能力徽章与免鉴权提示，并自动带出默认凭据形态。 */
function ProviderField({
  value,
  onChange,
  onOptionChange,
  capability,
  requireCapability = false,
}: {
  value: string
  onChange: (provider: string) => void
  /** 选中注册表项时回调（供调用方联动凭据形态等；手动输入时不触发）。 */
  onOptionChange?: (option: { default_credential_type?: string; requires_auth: boolean; capabilities: string[] }) => void
  /** 新建凭据的场景约束；不传时用于编辑，保留全量厂商。 */
  capability?: string
  /** 创建流程必须先选场景；编辑流程不受此限制。 */
  requireCapability?: boolean
}) {
  const providersQuery = useListProviderOptions()
  // Array.isArray 防御：意外响应形态按空列表处理
  const providerList = useMemo(() => {
    const data: unknown = providersQuery.data?.data
    return (Array.isArray(data) ? data : []) as ProviderOption[]
  }, [providersQuery.data])
  const MANUAL_PROVIDER = '__manual_provider__'
  const compatibleProviders = useMemo(
    () => capability
      ? providerList.filter((o) => (o.capabilities as string[]).includes(capability))
      : providerList,
    [capability, providerList],
  )
  const options = useMemo(
    () => [
      ...compatibleProviders.map((o) => ({ value: o.value, label: o.label || o.value, iconUrl: o.icon_url || null })),
      // 尾部特殊项（CatalogPicker「自定义」同款形态）：未入注册表的自部署服务
      { value: MANUAL_PROVIDER, label: '不在列表？手动输入标识', iconProvider: null, noValueHint: true },
    ],
    [compatibleProviders],
  )
  const selected = useMemo(
    () => providerList.find((o) => o.value === value) ?? null,
    [providerList, value],
  )
  const [manual, setManual] = useState(false)

  if (manual) {
    return (
      <div className="field">
        <span className="label">
          厂商标识 <span className="req">*</span>
        </span>
        <input
          className="input mono"
          placeholder="如 milvus-内网、neo4j-集群（自定义服务标识）"
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
        <span className="help">
          手动输入标识（未入注册表的自部署服务；绑定兼容性按厂商名匹配）
          {' · '}
          <button type="button" className="op-link" onClick={() => { setManual(false); onChange('') }}>
            改从列表选择
          </button>
        </span>
      </div>
    )
  }

  return (
    <div className="field">
      <span className="label">
        厂商 <span className="req">*</span>
      </span>
      <ProviderIconSelect
        ariaLabel="厂商"
        disabled={!manual && requireCapability && !capability}
        value={value}
        onValueChange={(v) => {
          // 尾部特殊项：切换为手动输入（CatalogPicker 自定义项同款处理）
          if (v === MANUAL_PROVIDER) {
            setManual(true)
            onChange('')
            return
          }
          onChange(v)
          const o = providerList.find((x) => x.value === v)
          if (o) onOptionChange?.({ default_credential_type: o.default_credential_type, requires_auth: o.requires_auth, capabilities: [...o.capabilities] })
        }}
        placeholder={capability ? '选择厂商…' : requireCapability ? '请先选择场景…' : '选择厂商…'}
        searchPlaceholder="搜索厂商（如 elasticsearch / 腾讯 / Milvus）"
        emptyHint="没有匹配的厂商，可清空搜索或选手动输入标识"
        options={
          options.some((o) => o.value === value) || !value
            ? options
            : [{ value, label: value }, ...options]
        }
      />
      <span className="help">
        {selected ? (
          <span className="row wrap" style={{ gap: 4, marginTop: 6 }}>
            <ModelMgmtProviderCapabilityPills capabilities={selected.capabilities} />
            {selected.requires_auth ? null : <span className="cell-sub">免鉴权可用（凭据可选）</span>}
          </span>
        ) : (
          capability
            ? `仅展示支持「${capabilityLabel(capability)}」的厂商；未入册服务可手动输入标识`
            : '列表来自厂商注册表（含向量库/搜索等）；支持搜索定位，未入册服务选手动输入'
        )}
      </span>
    </div>
  )
}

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
  onSubmit: (name: string, provider: string, type: ApiKeyFieldType, endpoint: string, keys: Keys) => Promise<void>
}) {
  const [name, setName] = useState('')
  const [provider, setProvider] = useState('openai')
  const [type, setType] = useState<ApiKeyFieldType>('api_key')
  const [endpoint, setEndpoint] = useState('')
  const [keys, setKeys] = useState<Keys>(EMPTY_KEYS)
  const [initializedFor, setInitializedFor] = useState<number | null>(null)

  // 打开时按编辑行回显名称/厂商/接入点等元数据；密钥不回显，更换一律走「轮换」
  if (open && editing && initializedFor !== editing.id) {
    setInitializedFor(editing.id)
    setName(editing.name)
    setProvider(editing.provider)
    setType(editing.credential_type as ApiKeyFieldType)
    setEndpoint(editing.endpoint ?? '')
    setKeys(EMPTY_KEYS)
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
            onClick={() => void onSubmit(name.trim(), provider.trim(), type, endpoint.trim(), keys)}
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
        <input className="input" placeholder="如：OpenAI · 生产密钥（全局唯一）" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      {!rotateMode ? (
        <ProviderField
          value={provider}
          onChange={setProvider}
          onOptionChange={(o) => {
            if (o.default_credential_type === 'api_key' || o.default_credential_type === 'ak_sk' || o.default_credential_type === 'basic') {
              setType(o.default_credential_type)
            }
          }}
        />
      ) : null}
      <div className="field">
        <span className="label">凭据类型</span>
        <ProviderIconSelect
          ariaLabel="凭据类型"
          value={type}
          onValueChange={(v) => setType(v as ApiKeyFieldType)}
          options={[
            { value: 'api_key', label: 'API Key', iconProvider: null, noValueHint: true },
            { value: 'ak_sk', label: 'AK · SK', iconProvider: null, noValueHint: true },
            { value: 'basic', label: '账号密码', iconProvider: null, noValueHint: true },
          ]}
        />
        <span className="help">大部分厂商仅需 API Key；火山方舟 / 阿里云 RAM 为 AK·SK；自部署服务常用账号密码</span>
      </div>
      {!rotateMode ? (
        <div className="field">
          <span className="label">接入点地址（Endpoint，可选）</span>
          <input
            className="input mono"
            placeholder="如 vrs-xxx.dashvector.cn-beijing.aliyuncs.com 或 bolt://localhost:7687"
            value={endpoint}
            onChange={(e) => setEndpoint(e.target.value)}
          />
          <span className="help">连接地址为非密钥明文存储；向量库/自部署服务常需填写</span>
        </div>
      ) : null}
      {rotateMode ? (
        <ModelMgmtApiKeyField idPrefix="mm-cred" type={type} onChange={setKeys} />
      ) : (
        <div className="field">
          <span className="help">密钥加密存储、明文不可回显；如需更换密钥请在列表中使用「轮换」。</span>
        </div>
      )}
    </ModelMgmtDialog>
  )
}

function CreateCredentialDrawer({
  open,
  presetScene,
  onClose,
  busy,
  onCreate,
}: {
  open: boolean
  presetScene?: string
  onClose: () => void
  busy?: boolean
  onCreate: (body: {
    name: string
    provider: string
    credential_type: 'api_key' | 'ak_sk' | 'basic'
    endpoint?: string
    api_key?: string
    access_key?: string
    secret_key?: string
    username?: string
    password?: string
  }) => Promise<void>
}) {
  const isLocked = Boolean(presetScene && presetScene !== 'all')
  const [name, setName] = useState('')
  const [scene, setScene] = useState(isLocked ? (presetScene as string) : '')
  const [provider, setProvider] = useState('')
  const [type, setType] = useState<ApiKeyFieldType>('api_key')
  const [endpoint, setEndpoint] = useState('')
  const [keys, setKeys] = useState<Keys>(EMPTY_KEYS)

  useEffect(() => {
    if (open) {
      if (isLocked) {
        setScene(presetScene!)
      } else {
        setScene('')
      }
      setProvider('')
      setName('')
      setType('api_key')
      setEndpoint('')
      setKeys(EMPTY_KEYS)
    }
  }, [open, isLocked, presetScene])

  const effectiveScene = isLocked ? presetScene! : scene

  const submit = async () => {
    if (!name.trim()) {
      toast.error('请填写凭据名称')
      return
    }
    if (!effectiveScene) {
      toast.error('请先选择使用场景')
      return
    }
    if (!provider.trim()) {
      toast.error('请选择或填写厂商/服务标识')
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
    if (type === 'basic' && (!keys.username.trim() || !keys.password.trim())) {
      toast.error('请填写用户名与密码')
      return
    }
    await onCreate({
      name: name.trim(),
      provider: provider.trim(),
      credential_type: type,
      endpoint: endpoint.trim() || undefined,
      api_key: keys.apiKey.trim() || undefined,
      access_key: keys.accessKey.trim() || undefined,
      secret_key: keys.secretKey.trim() || undefined,
      username: keys.username.trim() || undefined,
      password: keys.password.trim() || undefined,
    })
    setName('')
    setScene(isLocked ? presetScene! : '')
    setProvider('')
    setType('api_key')
    setEndpoint('')
    setKeys(EMPTY_KEYS)
  }

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      title="新建凭据"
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
        <input className="input" placeholder="如：阿里云百炼_2389322（全局唯一，可按账号/用途命名）" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <span className="label">
          使用场景 <span className="req">*</span>
        </span>
        {isLocked ? (
          <div
            data-testid="locked-scene"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '7px 12px',
              borderRadius: 'var(--radius)',
              border: '1px solid var(--border)',
              background: 'var(--muted)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <ModelMgmtProviderCapabilityPills capabilities={[effectiveScene]} />
              <span style={{ fontSize: 13, fontWeight: 600 }}>{capabilityLabel(effectiveScene)}</span>
            </div>
            <span className="sub" style={{ fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <Lock className="ic ic-xs" /> 当前页签已锁定场景
            </span>
          </div>
        ) : (
          <ProviderIconSelect
            ariaLabel="使用场景"
            value={scene}
            onValueChange={(value) => {
              setScene(value)
              // 场景变更后必须重选兼容厂商，避免提交不兼容的凭据档案。
              setProvider('')
            }}
            placeholder="先选择场景…"
            options={CAPABILITY_ORDER.map((value) => ({
              value,
              label: capabilityLabel(value),
              icon: <ModelMgmtProviderCapabilityIcon capability={value} />,
              noValueHint: true,
            }))}
          />
        )}
        <span className="help">
          {isLocked
            ? `由当前「${capabilityLabel(effectiveScene)}」页签固定，场景不可换；下方厂商下拉已自动限制为该场景可用厂商。`
            : '场景决定可选厂商范围；厂商能力来自同步注册表。'}
        </span>
      </div>
      <ProviderField
        value={provider}
        onChange={setProvider}
        capability={effectiveScene || undefined}
        requireCapability={!isLocked}
        onOptionChange={(o) => {
          if (!effectiveScene && o.capabilities?.[0]) {
            setScene(o.capabilities[0])
          }
          if (o.default_credential_type === 'api_key' || o.default_credential_type === 'ak_sk' || o.default_credential_type === 'basic') {
            setType(o.default_credential_type)
          }
        }}
      />
      <div className="field">
        <span className="label">凭据类型</span>
        <ProviderIconSelect
          ariaLabel="凭据类型"
          value={type}
          onValueChange={(v) => setType(v as ApiKeyFieldType)}
          options={[
            { value: 'api_key', label: 'API Key', iconProvider: null, noValueHint: true },
            { value: 'ak_sk', label: 'AK · SK', iconProvider: null, noValueHint: true },
            { value: 'basic', label: '账号密码', iconProvider: null, noValueHint: true },
          ]}
        />
        <span className="help">大部分厂商仅需 API Key；火山方舟 / 阿里云 RAM 为 AK·SK；自部署服务常用账号密码</span>
      </div>
      <div className="field">
        <span className="label">接入点地址（Endpoint，可选）</span>
        <input
          className="input mono"
          placeholder="如 vrs-xxx.dashvector.cn-beijing.aliyuncs.com 或 bolt://localhost:7687"
          value={endpoint}
          onChange={(e) => setEndpoint(e.target.value)}
        />
        <span className="help">连接地址为非密钥明文存储；向量库/自部署服务常需填写</span>
      </div>
      <ModelMgmtApiKeyField idPrefix="mm-cred-new" type={type} onChange={setKeys} />
    </ModelMgmtDrawer>
  )
}
