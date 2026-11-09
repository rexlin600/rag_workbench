/**
 * 厂商管理（系统配置 → 厂商管理）—— 用户手工维护的厂商档案页。
 *
 * ai_providers 是系统内「选择厂商」的唯一数据源：模型配置/凭据/媒体模型等
 * 各下拉的厂商来自本表；选中厂商只自动带出展示名与 BaseURL，模型参数、
 * 特性等由用户在各配置页手动填写。字段刻意保持简单：标识 / 中文名 /
 * 英文名 / 展示名 / 图标（SVG 上传或外链）/ BaseURL / 官网地址 / 适用场景
 * （多选标签，仅用于各下拉按场景筛选与归类，不构成绑定规则）。
 * 列表为服务端分页查询（默认按厂商名称/展示名升序），支持关键字与场景标签过滤；
 * 列顺序：图标 / 中文名 / 英文名 / 展示名 / 标识 / 适用场景 / BaseURL / 官网 / 操作。
 * 首次进入时后端自动用内置厂商定义一次性灌入种子，之后完全由用户维护。
 */
import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Building2, Globe, Link2, Pencil, Plus, Search, Tags, Trash2, Upload } from 'lucide-react'
import { FormCard } from '@/components/form-kit'
import type { AxiosError } from 'axios'
import {
  useCreateProviderVendor,
  useDeleteProviderVendor,
  useListProviderVendors,
  useUpdateProviderVendor,
} from '@/api/generated/model-management/model-management'
import type { ProviderVendor } from '@/api/generated/model'
import { confirmDelete, RefreshButton, ToolbarSearch } from '@/components/mgmt-bits'
import { ModelMgmtDrawer } from '@/features/model-management/components/ModelMgmtOverlay'
import { ModelMgmtPager } from '@/features/model-management/components/ModelMgmtPager'
import { ModelMgmtProviderCapabilityPills } from '@/features/model-management/components/ModelMgmtPills'
import { ModelMgmtProviderIcon, ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { PROVIDER_CAPABILITIES, capabilityLabel, providerIconUrl } from '@/features/model-management/lib/catalog'
import '@/features/model-management/model-mgmt.css'

/** 图标字段 → 预览地址：SVG 源码转 data URL；其余（资产名/外链）走图标端点。 */
function iconPreviewSrc(vendor: Pick<ProviderVendor, 'provider' | 'icon'>): string {
  const icon = (vendor.icon ?? '').trim()
  if (icon.toLowerCase().includes('<svg')) {
    return `data:image/svg+xml;utf8,${encodeURIComponent(icon)}`
  }
  return providerIconUrl(vendor.provider)
}

interface DraftState {
  editing: ProviderVendor | null
}

function emptyForm() {
  return { provider: '', name_zh: '', name_en: '', display_name: '', icon: '', base_url: '', website: '', categories: [] as string[] }
}

export function Component() {
  const queryClient = useQueryClient()
  const createMutation = useCreateProviderVendor()
  const updateMutation = useUpdateProviderVendor()
  const deleteMutation = useDeleteProviderVendor()
  const [page, setPage] = useState(1)
  // 厂商档案量小（约 30 条）：默认 10 条/页（PAGE_SIZE_OPTIONS 含 10）
  const [size, setSize] = useState<number>(10)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('all')
  const [drawer, setDrawer] = useState<DraftState | null>(null)
  const [form, setForm] = useState(emptyForm)
  const fileRef = useRef<HTMLInputElement>(null)

  // 服务端分页 + 过滤（默认按厂商名称/展示名升序）
  const listQuery = useListProviderVendors({
    page,
    size,
    q: query.trim() || undefined,
    category: category === 'all' ? undefined : category,
  })
  const vendors = listQuery.data?.data?.items ?? []
  const total = listQuery.data?.data?.total ?? 0

  // 厂商变更同时失效 options 聚合键（首元素是另一个 URL 字符串，列表键匹配不到）：
  // 模型配置/媒体模型/凭据等处的厂商下拉、目录选择器随之更新
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['/api/v1/providers'] })
    void queryClient.invalidateQueries({ queryKey: ['/api/v1/models/providers/options'] })
  }

  const openCreate = () => {
    setForm(emptyForm())
    setDrawer({ editing: null })
  }
  const openEdit = (vendor: ProviderVendor) => {
    setForm({
      provider: vendor.provider,
      name_zh: vendor.name_zh ?? '',
      name_en: vendor.name_en ?? '',
      display_name: vendor.display_name,
      icon: vendor.icon ?? '',
      base_url: vendor.base_url ?? '',
      website: vendor.website ?? '',
      categories: [...(vendor.categories ?? [])],
    })
    setDrawer({ editing: vendor })
  }

  const describeError = (error: unknown): string | null => {
    const message = (error as AxiosError<{ message?: string }>)?.response?.data?.message
    return message ?? null
  }

  const submit = async () => {
    if (!form.provider.trim()) {
      toast.error('请填写厂商标识')
      return
    }
    if (!form.display_name.trim()) {
      toast.error('请填写展示名称')
      return
    }
    try {
      const categories = [...new Set(form.categories)]
      if (drawer?.editing) {
        await updateMutation.mutateAsync({
          providerId: drawer.editing.provider,
          data: {
            name_zh: form.name_zh.trim() || null,
            name_en: form.name_en.trim() || null,
            display_name: form.display_name.trim(),
            icon: form.icon.trim() || null,
            base_url: form.base_url.trim() || null,
            website: form.website.trim() || null,
            categories,
          },
        })
      } else {
        await createMutation.mutateAsync({
          data: {
            provider: form.provider.trim(),
            name_zh: form.name_zh.trim() || null,
            name_en: form.name_en.trim() || null,
            display_name: form.display_name.trim(),
            icon: form.icon.trim() || null,
            base_url: form.base_url.trim() || null,
            website: form.website.trim() || null,
            categories,
          },
        })
      }
      setDrawer(null)
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
    }
  }

  const onRemove = async (vendor: ProviderVendor) => {
    if (!confirmDelete(vendor.display_name)) return
    try {
      await deleteMutation.mutateAsync({ providerId: vendor.provider })
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
    }
  }

  const onPickIcon = async (file: File | undefined) => {
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.svg')) {
      toast.error('仅支持上传 .svg 图标文件')
      return
    }
    const text = await file.text()
    setForm((f) => ({ ...f, icon: text }))
    if (fileRef.current) fileRef.current.value = ''
  }

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <h1>厂商管理</h1>
            <p className="sub">
              系统内「选择厂商」的唯一数据源：各配置页选中厂商后自动带出展示名与 BaseURL，模型参数、特性由用户手动填写。
            </p>
          </div>
          <div className="actions">
            <button type="button" className="btn primary" onClick={openCreate}>
              <Plus className="ic ic-sm" />
              新增厂商
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <div className="toolbar" style={{ marginBottom: 'var(--sp-4)' }}>
          <ToolbarSearch
            value={query}
            onChange={(v) => { setQuery(v); setPage(1) }}
            placeholder="搜索标识 / 名称 / BaseURL"
            ariaLabel="搜索厂商"
            width={280}
          />
          <div style={{ width: 170 }}>
            <ProviderIconSelect
              ariaLabel="场景筛选"
              value={category}
              onValueChange={(v) => { setCategory(v); setPage(1) }}
              options={[
                { value: 'all', label: '全部场景', iconProvider: null },
                ...PROVIDER_CAPABILITIES.map((c) => ({ value: c.key, label: c.label, iconProvider: null })),
              ]}
            />
          </div>
          <span className="spacer" />
          <span className="muted">
            共 <b className="num">{total}</b> 个厂商
          </span>
          <RefreshButton queryKeys={['/api/v1/providers']} />
        </div>

        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th style={{ width: 44 }}>图标</th>
                <th>中文名</th>
                <th>英文名</th>
                <th>展示名</th>
                <th>标识</th>
                <th>适用场景</th>
                <th>BaseURL</th>
                <th>官网</th>
                <th style={{ width: 130 }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {vendors.map((v) => (
                <tr key={v.provider}>
                  <td>
                    <ModelMgmtProviderIcon provider={v.provider} iconUrl={iconPreviewSrc(v)} size="sm" />
                  </td>
                  <td>{v.name_zh || '—'}</td>
                  <td>{v.name_en || '—'}</td>
                  <td>{v.display_name}</td>
                  <td>
                    <div className="cell-main mono">{v.provider}</div>
                    {v.provider === 'generic' ? <div className="cell-sub">内置 · 自定义兼容接口</div> : null}
                  </td>
                  <td>
                    {(v.categories ?? []).length ? (
                      <div className="row wrap" style={{ gap: 4 }}>
                        <ModelMgmtProviderCapabilityPills capabilities={v.categories ?? []} />
                      </div>
                    ) : (
                      <span className="cell-sub">未分类</span>
                    )}
                  </td>
                  <td>
                    {v.base_url ? <span className="mono">{v.base_url}</span> : <span className="cell-sub">未配置</span>}
                  </td>
                  <td>
                    {v.website ? (
                      <a className="op-link" href={v.website} target="_blank" rel="noreferrer" title={v.website}>
                        <Globe className="ic ic-sm" />
                        官网
                      </a>
                    ) : (
                      <span className="cell-sub">—</span>
                    )}
                  </td>
                  <td>
                    <div className="row wrap" style={{ gap: 8 }}>
                      <button type="button" className="op-link" title="编辑" onClick={() => openEdit(v)}>
                        <Pencil className="ic ic-sm" />
                        <span>编辑</span>
                      </button>
                      <button
                        type="button"
                        className="op-link danger"
                        title="删除"
                        onClick={() => void onRemove(v)}
                      >
                        <Trash2 className="ic ic-sm" />
                        <span>删除</span>
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {vendors.length === 0 ? (
            <div className="empty">
              <div className="e-ic">
                <Search className="ic" />
              </div>
              <div className="e-t">{query || category !== 'all' ? '无匹配的厂商' : '暂无厂商档案'}</div>
              <p>
                {query || category !== 'all'
                  ? '可调整搜索关键字或场景筛选。'
                  : '点击右上角「新增厂商」创建；各配置页选择厂商时将自动带出这里的展示名与 BaseURL。'}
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

      <ModelMgmtDrawer
        open={!!drawer}
        onClose={() => setDrawer(null)}
        title={drawer?.editing ? `编辑厂商 · ${drawer.editing.provider}` : '新增厂商'}
        subtitle="仅维护基础档案；模型参数、能力特性在各配置页按需手动填写。"
        width="w-[min(520px,94vw)] sm:max-w-[min(520px,94vw)]"
        cards
        footer={
          <>
            <button type="button" className="btn" onClick={() => setDrawer(null)}>
              取消
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={createMutation.isPending || updateMutation.isPending}
              onClick={() => void submit()}
            >
              保存
            </button>
          </>
        }
      >
        <FormCard icon={Building2} title="基础信息">
        <div className="form-grid c2">
          <div className="field">
            <span className="label">
              厂商标识 <span className="req">*</span>
            </span>
            <input
              className="input mono"
              placeholder="小写字母数字与 _ . -（如 my-proxy）"
              value={form.provider}
              disabled={!!drawer?.editing}
              onChange={(e) => setForm((f) => ({ ...f, provider: e.target.value }))}
            />
            <span className="help">唯一键，创建后不可改；配置与凭据均引用它。</span>
          </div>
          <div className="field">
            <span className="label">
              展示名称 <span className="req">*</span>
            </span>
            <input
              className="input"
              placeholder="各下拉列表显示的名称"
              value={form.display_name}
              onChange={(e) => setForm((f) => ({ ...f, display_name: e.target.value }))}
            />
            <span className="help">中英文名称用于检索与展示备份。</span>
          </div>
          <div className="field">
            <span className="label">中文名称</span>
            <input
              className="input"
              placeholder="如 阿里云百炼"
              value={form.name_zh}
              onChange={(e) => setForm((f) => ({ ...f, name_zh: e.target.value }))}
            />
          </div>
          <div className="field">
            <span className="label">英文名称</span>
            <input
              className="input"
              placeholder="如 Alibaba Cloud DashScope"
              value={form.name_en}
              onChange={(e) => setForm((f) => ({ ...f, name_en: e.target.value }))}
            />
          </div>
        </div>

        </FormCard>
        <FormCard icon={Link2} title="接入信息">
        <div className="form-grid c2">
          <div className="field">
            <span className="label">BaseURL</span>
            <input
              className="input mono"
              placeholder="如 https://dashscope.aliyuncs.com/compatible-mode/v1"
              value={form.base_url}
              onChange={(e) => setForm((f) => ({ ...f, base_url: e.target.value }))}
            />
            <span className="help">默认 API 地址：各配置页选择该厂商后自动带出，可被手动覆盖。</span>
          </div>
          <div className="field">
            <span className="label">官网地址</span>
            <input
              className="input mono"
              placeholder="如 https://bailian.console.aliyun.com"
              value={form.website}
              onChange={(e) => setForm((f) => ({ ...f, website: e.target.value }))}
            />
            <span className="help">厂商官网 / 控制台入口，便于查找密钥与文档。</span>
          </div>
        </div>

        </FormCard>
        <FormCard icon={Tags} title="品牌与场景">
        <div className="field">
          <span className="label">图标</span>
          <div className="row" style={{ gap: 10, alignItems: 'center' }}>
            <ModelMgmtProviderIcon
              provider={form.provider || 'generic'}
              iconUrl={iconPreviewSrc({ provider: form.provider || 'generic', icon: form.icon })}
              size="md"
            />
            <button type="button" className="btn sm" onClick={() => fileRef.current?.click()}>
              <Upload className="ic ic-sm" />
              上传 SVG
            </button>
            {form.icon ? (
              <button type="button" className="btn sm ghost" onClick={() => setForm((f) => ({ ...f, icon: '' }))}>
                清除（回退内置图标）
              </button>
            ) : null}
            <input
              ref={fileRef}
              type="file"
              accept=".svg,image/svg+xml"
              style={{ display: 'none' }}
              onChange={(e) => void onPickIcon(e.target.files?.[0])}
            />
          </div>
          <span className="help">上传 .svg 文件；未上传时使用内置品牌图标，未知厂商回退通用图标。</span>
        </div>
        <div className="field">
          <span className="label">适用场景</span>
          <div className="row wrap" style={{ gap: 8 }}>
            {PROVIDER_CAPABILITIES.map((c) => {
              const on = form.categories.includes(c.key)
              return (
                <button
                  key={c.key}
                  type="button"
                  className={on ? 'chip on' : 'chip'}
                  role="checkbox"
                  aria-checked={on}
                  onClick={() =>
                    setForm((f) => ({
                      ...f,
                      categories: on ? f.categories.filter((x) => x !== c.key) : [...f.categories, c.key],
                    }))
                  }
                >
                  {capabilityLabel(c.key)} {on ? '×' : '+'}
                </button>
              )
            })}
          </div>
          <span className="help">
            多选标签：凭据建档、媒体模型等「选择厂商」下拉按场景收窄候选；仅作归类筛选，不构成绑定限制。
          </span>
        </div>
        </FormCard>
      </ModelMgmtDrawer>
    </div>
  )
}
