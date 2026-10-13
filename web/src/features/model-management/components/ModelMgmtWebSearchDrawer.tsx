/**
 * 新建/编辑 · 网络搜索配置抽屉（原型 drawer-new-search）：供应商切换 →
 * 该平台认证参数；公共参数（地区/每次条数/语言）落 parameters dict。
 * api_key 按契约存 api_key_env（环境变量名 / 凭据引用标识），明文不入库。
 */
import { KeyRound, PlugZap } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateWebSearchConfig,
  useUpdateWebSearchConfig,
} from '@/api/generated/model-management/model-management'
import type { WebSearchConfigView } from '@/api/generated/model'
import { ModelMgmtDrawer } from './ModelMgmtOverlay'

interface VendorMeta {
  value: string
  label: string
  note: string
  /** 需要密钥（SearXNG 自部署无需） */
  keyRequired: boolean
  baseUrl?: string
}

const VENDORS: VendorMeta[] = [
  { value: 'tavily', label: 'Tavily', note: '专为 LLM 优化的搜索 API · 支持网页搜索与内容提取 · 免费额度 1,000 次/月', keyRequired: true },
  { value: 'bing', label: 'Bing Search', note: 'Bing Search v7 · Azure Cognitive Services · 需 Azure 订阅', keyRequired: true, baseUrl: 'https://api.bing.microsoft.com/v7.0/search' },
  { value: 'serpapi', label: 'Serper API（Google）', note: 'Google 搜索结果 API · 速度最快 · 免费额度 2,500 次', keyRequired: true },
  { value: 'brave', label: 'Brave Search', note: '独立索引 · 隐私优先 · 免费额度 2,000 次/月', keyRequired: true },
  { value: 'jina', label: 'Jina Reader', note: '网页内容提取 + 搜索 · 免费无 Key 可用（限速）', keyRequired: false },
  { value: 'zhipu', label: '智谱搜索', note: '中文搜索质量优秀 · 与智谱 LLM 共用 API Key · 国内直连', keyRequired: true },
  { value: 'bailian', label: '阿里云百炼搜索', note: '国内直连 · 与阿里云生态（DashVector / Qwen）共用 Key', keyRequired: true },
  { value: 'bocha', label: '博查搜索', note: '国内直连 · 中文搜索质量高 · 支持网页/新闻/百科多维搜索', keyRequired: true },
  { value: 'searxng', label: 'SearXNG（自部署）', note: '开源元搜索引擎 · 自部署 · 聚合多引擎结果 · 无 API Key 要求', keyRequired: false },
]

const REGIONS = ['全球', '北美', '欧洲', '中国大陆']

export function ModelMgmtWebSearchDrawer({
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
  const [apiKeyEnv, setApiKeyEnv] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [region, setRegion] = useState('全球')
  const [count, setCount] = useState('5')
  const [language, setLanguage] = useState('auto')

  useEffect(() => {
    if (!open) return
    if (editing) {
      setName(editing.config_name)
      setVendor(editing.provider)
      setApiKeyEnv(editing.api_key_env ?? '')
      setBaseUrl(editing.base_url ?? '')
      setRegion(String(editing.parameters?.region ?? '全球'))
      setCount(String(editing.parameters?.count ?? 5))
      setLanguage(String(editing.parameters?.language ?? 'auto'))
    } else {
      setName('')
      setVendor('tavily')
      setApiKeyEnv('')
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
    if (meta.keyRequired && !apiKeyEnv.trim()) {
      toast.error('请填写 API Key（环境变量名 / 凭据引用）')
      return
    }
    const payload = {
      provider: vendor,
      provider_display_name: meta.label,
      config_name: name.trim(),
      api_key_env: apiKeyEnv.trim() || 'searxng_no_auth',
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
      title={`${editing ? '编辑' : '新建'}网络搜索配置`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={create.isPending || update.isPending}
            onClick={() => void save()}
          >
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
        <input className="input" placeholder="如：Tavily 主搜索" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <span className="label">搜索供应商</span>
        <select
          className="select"
          aria-label="搜索供应商"
          value={vendor}
          disabled={!!editing}
          onChange={(e) => {
            setVendor(e.target.value)
            const next = VENDORS.find((v) => v.value === e.target.value)
            setBaseUrl(next?.baseUrl ?? '')
          }}
        >
          {VENDORS.map((v) => (
            <option key={v.value} value={v.value}>
              {v.label}
            </option>
          ))}
        </select>
        <span className="help">切换供应商自动展示该平台所需的认证与参数{editing ? '（编辑态不可切换供应商）' : ''}</span>
      </div>

      <div className="field">
        <span className="label">
          API Key（环境变量名 / 凭据引用） {meta.keyRequired ? <span className="req">*</span> : null}
        </span>
        <div className="row">
          <input
            className="input mono flex1"
            type="password"
            placeholder={meta.keyRequired ? '如 TAVILY_API_KEY 或凭据库引用' : '自部署无需密钥，可留空'}
            value={apiKeyEnv}
            onChange={(e) => setApiKeyEnv(e.target.value)}
          />
          <Link className="btn sm ghost" to="/models/credentials" title="去凭据库管理">
            <KeyRound className="ic ic-sm" />
            凭据库
          </Link>
        </div>
        <span className="help">
          契约按 api_key_env 存储（环境变量名 / 掩码引用），明文密钥请托管在凭据库或部署环境变量中
        </span>
      </div>
      {meta.baseUrl ? (
        <div className="field">
          <span className="label">Endpoint</span>
          <input className="input mono" value={baseUrl} placeholder={meta.baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
        </div>
      ) : null}

      <hr className="divider" />
      <div className="form-grid" style={{ marginBottom: 14 }}>
        <div>
          <span className="label">地区</span>
          <select className="select" aria-label="搜索地区" value={region} onChange={(e) => setRegion(e.target.value)}>
            {REGIONS.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </div>
        <div>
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
        <div>
          <span className="label">语言</span>
          <select className="select" aria-label="结果语言" value={language} onChange={(e) => setLanguage(e.target.value)}>
            <option value="auto">自动（跟随提问）</option>
            <option value="zh">中文</option>
            <option value="en">English</option>
          </select>
        </div>
      </div>
      <div className="callout info" style={{ padding: '8px 12px', fontSize: '12.5px' }}>{meta.note}</div>
    </ModelMgmtDrawer>
  )
}
