/**
 * 新建/编辑 · 网络搜索配置抽屉（数据与扩展 · 扩展引擎 → 网络搜索。原型 drawer-new-search）：供应商切换 →
 * 绑定凭据（R3 显式绑定，候选按 websearch 能力 + 同厂商过滤）；公共参数
 * （地区/每次条数/语言）落 parameters dict。需鉴权供应商必须绑定凭据
 * （credential_id 显式绑定，凭据库是唯一合法密钥源），无明文/环境变量口径。
 */
import { Globe, KeyRound, PlugZap, SlidersHorizontal } from 'lucide-react'
import { FormCard, Pill } from '@/components/form-kit'
import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateWebSearchConfig,
  useUpdateWebSearchConfig,
} from '@/api/generated/model-management/model-management'
import type { WebSearchConfigView } from '@/api/generated/model'
import { ModelMgmtCredentialSelect } from '@/features/model-management/components/ModelMgmtCredentialSelect'
import { ModelMgmtDrawer } from '@/features/model-management/components/ModelMgmtOverlay'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'

interface VendorMeta {
  value: string
  label: string
  note: string
  /** 需要密钥（SearXNG 自部署无需） */
  keyRequired: boolean
  baseUrl?: string
  /** 下拉图标的厂商标识（providers.json slug；与 value 不同时指定，如 bailian→aliyun） */
  iconProvider?: string
}

const VENDORS: VendorMeta[] = [
  { value: 'tavily', label: 'Tavily', note: '专为 LLM 优化的搜索 API · 支持网页搜索与内容提取 · 免费额度 1,000 次/月', keyRequired: true },
  { value: 'bing', label: 'Bing Search', note: 'Bing Search v7 · Azure Cognitive Services · 需 Azure 订阅', keyRequired: true, baseUrl: 'https://api.bing.microsoft.com/v7.0/search' },
  { value: 'serpapi', label: 'Serper API（Google）', note: 'Google 搜索结果 API · 速度最快 · 免费额度 2,500 次', keyRequired: true },
  { value: 'brave', label: 'Brave Search', note: '独立索引 · 隐私优先 · 免费额度 2,000 次/月', keyRequired: true },
  { value: 'jina', label: 'Jina Reader', note: '网页内容提取 + 搜索 · 免费无 Key 可用（限速）', keyRequired: false },
  { value: 'zhipu', label: '智谱搜索', note: '中文搜索质量优秀 · 与智谱 LLM 共用 API Key · 国内直连', keyRequired: true },
  { value: 'bailian', label: '阿里云百炼搜索', note: '国内直连 · 与阿里云生态（DashVector / Qwen）共用 Key', keyRequired: true, iconProvider: 'aliyun' },
  { value: 'bocha', label: '博查搜索', note: '国内直连 · 中文搜索质量高 · 支持网页/新闻/百科多维搜索', keyRequired: true },
  { value: 'searxng', label: 'SearXNG（自部署）', note: '开源元搜索引擎 · 自部署 · 聚合多引擎结果 · 无 API Key 要求', keyRequired: false },
]

const REGIONS = ['全球', '北美', '欧洲', '中国大陆']

export function WebSearchDrawer({
  open,
  onClose,
  editing,
}: {
  open: boolean
  onClose: () => void
  editing: WebSearchConfigView | null
}) {
  const queryClient = useQueryClient()
  const create = useCreateWebSearchConfig()
  const update = useUpdateWebSearchConfig()

  const [name, setName] = useState('')
  const [vendor, setVendor] = useState('tavily')
  const [credentialId, setCredentialId] = useState<number | null>(null)
  const [baseUrl, setBaseUrl] = useState('')
  const [region, setRegion] = useState('全球')
  const [count, setCount] = useState('5')
  const [language, setLanguage] = useState('auto')

  useEffect(() => {
    if (!open) return
    if (editing) {
      setName(editing.config_name)
      setVendor(editing.provider)
      setCredentialId(editing.credential_id ?? null)
      setBaseUrl(editing.base_url ?? '')
      setRegion(String(editing.parameters?.region ?? '全球'))
      setCount(String(editing.parameters?.count ?? 5))
      setLanguage(String(editing.parameters?.language ?? 'auto'))
    } else {
      setName('')
      setVendor('tavily')
      setCredentialId(null)
      setBaseUrl('')
      setRegion('全球')
      setCount('5')
      setLanguage('auto')
    }
  }, [open, editing])

  const meta = VENDORS.find((v) => v.value === vendor) ?? VENDORS[0]

  const save = async () => {
    if (!name.trim()) {
      toast.error('请填写配置名称')
      return
    }
    if (meta.keyRequired && !credentialId) {
      toast.error('请绑定凭据（本供应商需要鉴权）')
      return
    }
    const payload = {
      provider: vendor,
      provider_display_name: meta.label,
      config_name: name.trim(),
      credential_id: credentialId,
      base_url: baseUrl.trim() || meta.baseUrl || null,
      parameters: { region, count: Number.parseInt(count, 10) || 5, language },
      is_enabled: editing?.is_enabled ?? true,
      description: null,
    }
    try {
      if (editing) {
        await update.mutateAsync({ id: editing.id, data: payload })
      } else {
        await create.mutateAsync({ data: payload })
      }
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/web-search/configs'] })
      onClose()
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  /* v2：实时校验 → 页脚待完善 chips */
  const errors: string[] = []
  if (!name.trim()) errors.push('请填写配置名称')
  if (meta.keyRequired && !credentialId) errors.push('请绑定凭据（本供应商需要鉴权）')

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      width="w-[min(660px,94vw)] sm:max-w-[min(660px,94vw)]"
      cards
      alerts={errors}
      title={`${editing ? '编辑' : '新建'}网络搜索配置`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={Boolean(errors.length) || create.isPending || update.isPending}
            onClick={() => void save()}
          >
            <PlugZap className="ic ic-sm" />
            测试并保存
          </button>
        </>
      }
    >
      <FormCard icon={Globe} title="基础信息">
        <div className="form-grid c2">
          <div className="field">
            <span className="label">
              配置名称 <span className="req">*</span>
            </span>
            <input className="input" placeholder="如：Tavily 主搜索" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="field">
            <span className="label">搜索供应商</span>
            <ProviderIconSelect
              ariaLabel="搜索供应商"
              disabled={!!editing}
              value={vendor}
              onValueChange={(value) => {
                setVendor(value)
                const next = VENDORS.find((v) => v.value === value)
                setBaseUrl(next?.baseUrl ?? '')
              }}
              options={VENDORS.map((v) => ({
                value: v.value,
                label: v.label,
                iconProvider: v.iconProvider,
              }))}
            />
          </div>
        </div>
      </FormCard>

      <FormCard icon={KeyRound} title="凭据与接入" meta={<Pill tone={meta.keyRequired ? 'bad' : 'good'}>{meta.keyRequired ? '需鉴权 · 绑定凭据' : '免密'}</Pill>}>
        <ModelMgmtCredentialSelect
          kind="websearch"
          provider={vendor}
          value={credentialId}
          onChange={setCredentialId}
        />
        {meta.baseUrl ? (
          <div className="field">
            <span className="label">Endpoint</span>
            <input className="input mono" value={baseUrl} placeholder={meta.baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
          </div>
        ) : null}
      </FormCard>

      <FormCard icon={SlidersHorizontal} title="抓取参数">
        <div className="form-grid c3">
          <div className="field">
            <span className="label">地区</span>
            <ProviderIconSelect
              ariaLabel="搜索地区"
              value={region}
              onValueChange={setRegion}
              options={REGIONS.map((r) => ({ value: r, label: r, iconProvider: null, noValueHint: true }))}
            />
          </div>
          <div className="field">
            <span className="label">每次条数</span>
            <input
              className="input num"
              type="number"
              min={1}
              max={10}
              value={count}
              onChange={(e) => setCount(e.target.value)}
            />
          </div>
          <div className="field">
            <span className="label">语言</span>
            <ProviderIconSelect
              ariaLabel="结果语言"
              value={language}
              onValueChange={setLanguage}
              options={[
                { value: 'auto', label: '自动（跟随提问）', iconProvider: null, noValueHint: true },
                { value: 'zh', label: '中文', iconProvider: null, noValueHint: true },
                { value: 'en', label: 'English', iconProvider: null, noValueHint: true },
              ]}
            />
          </div>
        </div>
        <div className="callout info">{meta.note}</div>
      </FormCard>
    </ModelMgmtDrawer>
  )
}
