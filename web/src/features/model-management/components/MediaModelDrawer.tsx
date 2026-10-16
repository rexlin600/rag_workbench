/**
 * 新建/编辑 · 媒体模型抽屉（模型配置 → 媒体模型 Tab）。
 * ai_media_model_configs：model_kind ∈ vision|asr，作为知识库媒体配置
 * （knowledge_base_media_configs）的直接绑定目标；API Key 经凭据库托管。
 */
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useCreateMediaModel,
  useListProviderOptions,
  useUpdateMediaModel,
} from '@/api/generated/model-management/model-management'
import type { MediaModelView } from '@/api/generated/model'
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
  const compatibleProviders = useMemo(() => {
    const data: unknown = providerOptionsQuery.data?.data
    const options = Array.isArray(data) ? data : []
    return options.filter((option) => (option.capabilities as string[] | undefined)?.includes(modelKind))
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
      toast.success(`${editing ? '已保存' : '已创建'}：${payload.model_display_name}`)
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
      <div className="form-grid" style={{ marginBottom: 14 }}>
        <div>
          <span className="label">
            提供方 <span className="req">*</span>
          </span>
          <ProviderIconSelect
            ariaLabel="媒体模型提供方"
            disabled={!!editing}
            value={provider}
            placeholder="选择支持该媒体能力的厂商…"
            options={compatibleProviders.map((option) => ({
              value: option.value,
              label: option.label || option.value,
              iconUrl: option.icon_url || null,
            }))}
            onValueChange={(value) => {
              const option = compatibleProviders.find((item) => item.value === value)
              setProvider(value)
              setProviderDisplay(option?.label || value)
              setCredentialId(null)
            }}
          />
          <span className="help">厂商按“{modelKind === 'vision' ? '视觉理解' : '语音识别'}”能力过滤。</span>
        </div>
        <div>
          <span className="label">提供方展示名</span>
          <input
            className="input"
            placeholder="如 阿里云百炼"
            value={providerDisplay}
            onChange={(e) => setProviderDisplay(e.target.value)}
          />
        </div>
        <div>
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
        <div>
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
        <span className="label">接入点地址（可选）</span>
        <input
          className="input mono"
          placeholder="自建/代理 OpenAI 兼容端点，留空使用提供方默认"
          value={baseUrl}
          onChange={(e) => setBaseUrl(e.target.value)}
        />
      </div>
      <div className="field">
        <span className="label">绑定凭据</span>
        <ModelMgmtCredentialSelect
          kind={modelKind}
          provider={provider.trim()}
          value={credentialId}
          onChange={setCredentialId}
        />
        <p className="hint">API Key 不落模型配置；未绑定凭据的模型无法在知识库开启对应加工。</p>
      </div>
    </ModelMgmtDrawer>
  )
}
