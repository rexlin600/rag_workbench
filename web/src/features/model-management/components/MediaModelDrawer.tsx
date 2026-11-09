/**
 * 新建/编辑 · 媒体模型抽屉（模型配置 → 媒体模型 Tab）。
 * ai_media_model_configs：model_kind ∈ vision|asr，作为知识库媒体配置
 * （knowledge_base_media_configs）的直接绑定目标；API Key 经凭据库托管。
 * 厂商数据重构：厂商下拉 = 厂商管理表全量（能力声明已下线，不再按
 * vision/asr 过滤，兼容性由用户判断）；选厂商自动带出展示名与 BaseURL。
 */
import { Database, KeyRound } from 'lucide-react'
import { FormCard } from '@/components/form-kit'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateMediaModel,
  useListProviderOptions,
  useUpdateMediaModel,
} from '@/api/generated/model-management/model-management'
import type { MediaModelView } from '@/api/generated/model'
import { refreshKbOptions } from '@/lib/kbCache'
import { ModelMgmtDrawer } from '@/features/model-management/components/ModelMgmtOverlay'
import { ModelMgmtCredentialSelect } from '@/features/model-management/components/ModelMgmtCredentialSelect'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'

const KIND_OPTIONS = [
  { value: 'vision', label: '视觉理解（VLM）' },
  { value: 'asr', label: '语音识别（ASR）' },
] as const

export function MediaModelDrawer({
  open,
  onClose,
  editing,
}: {
  open: boolean
  onClose: () => void
  editing: MediaModelView | null
}) {
  const queryClient = useQueryClient()
  const create = useCreateMediaModel()
  const update = useUpdateMediaModel()
  const providerOptionsQuery = useListProviderOptions()

  const [provider, setProvider] = useState('')
  const [providerDisplay, setProviderDisplay] = useState('')
  const [modelName, setModelName] = useState('')
  const [modelDisplay, setModelDisplay] = useState('')
  const [modelKind, setModelKind] = useState<'vision' | 'asr'>('vision')
  const [baseUrl, setBaseUrl] = useState('')
  const [credentialId, setCredentialId] = useState<number | null>(null)
  const providerOptions = useMemo(() => {
    const data: unknown = providerOptionsQuery.data?.data
    const options = Array.isArray(data) ? data : []
    // 按厂商 categories 场景标签收窄（vision/asr）；未标注场景的厂商保持可见
    return options.filter(
      (option) => !(option.categories ?? []).length || (option.categories ?? []).includes(modelKind),
    )
  }, [modelKind, providerOptionsQuery.data])

  useEffect(() => {
    if (!open) return
    if (editing) {
      setProvider(editing.provider)
      setProviderDisplay(editing.provider_display_name)
      setModelName(editing.model_name)
      setModelDisplay(editing.model_display_name)
      setModelKind(editing.model_kind === 'asr' ? 'asr' : 'vision')
      setBaseUrl(editing.base_url ?? '')
      setCredentialId(editing.credential_id ?? null)
    } else {
      setProvider('')
      setProviderDisplay('')
      setModelName('')
      setModelDisplay('')
      setModelKind('vision')
      setBaseUrl('')
      setCredentialId(null)
    }
  }, [open, editing])

  const save = async () => {
    if (!provider.trim() || !modelName.trim()) {
      toast.error('请填写提供方与模型标识')
      return
    }
    const payload = {
      provider: provider.trim(),
      provider_display_name: providerDisplay.trim() || provider.trim(),
      model_name: modelName.trim(),
      model_display_name: modelDisplay.trim() || modelName.trim(),
      model_kind: modelKind,
      base_url: baseUrl.trim() || null,
      credential_id: credentialId,
      capabilities: editing?.capabilities ?? {},
      default_parameters: editing?.default_parameters ?? {},
      is_enabled: editing?.is_enabled ?? true,
    }
    try {
      if (editing) {
        await update.mutateAsync({ configId: editing.id, data: payload })
      } else {
        await create.mutateAsync({ data: payload })
      }
      await queryClient.invalidateQueries({ queryKey: ['/api/v1/media-models'] })
      // 知识库设置的视觉/ASR 模型下拉读 config-options 聚合键，一并失效
      refreshKbOptions(queryClient)
      onClose()
    } catch {
      /* 全局 onError 已 toast（409 重名/422 非法 kind 等） */
    }
  }

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      title={`${editing ? '编辑' : '新建'}媒体模型`}
      subtitle="视觉（VLM）/ 语音（ASR）模型在知识库开启图像或音频处理时绑定使用；密钥托管凭据库。"
      width="w-[min(560px,94vw)] sm:max-w-[min(560px,94vw)]"
      cards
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
            保存
          </button>
        </>
      }
    >
      <FormCard icon={Database} title="基础信息">
      <div className="form-grid c2">
        <div className="field">
          <span className="label">
            模型类别 <span className="req">*</span>
          </span>
          <select
            className="select"
            aria-label="模型类别"
            disabled={!!editing}
            value={modelKind}
            onChange={(e) => setModelKind(e.target.value as 'vision' | 'asr')}
          >
            {KIND_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <span className="label">
            提供方 <span className="req">*</span>
          </span>
          <ProviderIconSelect
            ariaLabel="媒体模型提供方"
            disabled={!!editing}
            value={provider}
            placeholder="选择厂商…"
            searchPlaceholder="搜索厂商…"
            options={providerOptions.map((option) => ({
              value: option.value,
              label: option.label || option.value,
              iconUrl: option.icon_url || null,
            }))}
            onValueChange={(value) => {
              const option = providerOptions.find((item) => item.value === value)
              setProvider(value)
              setProviderDisplay(option?.label || value)
              // 选厂商自动带出 BaseURL（厂商管理表），可被手动覆盖
              setBaseUrl(option?.base_url || '')
              setCredentialId(null)
            }}
          />
          <span className="help">
            厂商档案在「系统配置 → 厂商管理」维护；按「{modelKind === 'vision' ? '视觉' : '语音'}」场景标签收窄候选，选中后自动带出展示名与接入地址。
          </span>
        </div>
        <div className="field">
          <span className="label">提供方展示名</span>
          <input
            className="input"
            placeholder="如 阿里云百炼"
            value={providerDisplay}
            onChange={(e) => setProviderDisplay(e.target.value)}
          />
        </div>
        <div className="field">
          <span className="label">模型展示名</span>
          <input
            className="input"
            placeholder="展示名（默认同模型标识）"
            value={modelDisplay}
            onChange={(e) => setModelDisplay(e.target.value)}
          />
        </div>
      </div>
      <div className="field">
        <span className="label">
          模型标识 <span className="req">*</span>
        </span>
        <input
          className="input mono"
          placeholder={modelKind === 'vision' ? 'qwen-vl-max' : 'paraformer-v2'}
          value={modelName}
          onChange={(e) => setModelName(e.target.value)}
        />
      </div>

      </FormCard>
      <FormCard icon={KeyRound} title="接入与凭据">
      <div className="field">
        <span className="label">接入点地址（可选）</span>
        <input
          className="input mono"
          placeholder="自建/代理 OpenAI 兼容端点；选厂商后自动带出，可改"
          value={baseUrl}
          onChange={(e) => setBaseUrl(e.target.value)}
        />
      </div>
      <ModelMgmtCredentialSelect
        kind={modelKind}
        provider={provider.trim()}
        value={credentialId}
        onChange={setCredentialId}
      />
      <span className="help">API Key 不落模型配置；未绑定凭据的模型无法在知识库开启对应加工。</span>
      </FormCard>
    </ModelMgmtDrawer>
  )
}
