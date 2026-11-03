/**
 * CredentialFormDialog / ConfirmDialog — 凭据库共享弹窗组件。
 *
 * 自 CredentialsPage 迁出（R5 凭据库独立页改造）：编辑（仅元数据——密钥加密
 * 存储不可回显，更换密钥一律走「轮换」，旧密钥归档、引用方运行时自动取最新值）
 * 与轮换（ApiKeyField 写后即焚）双模式表单 + 删除确认弹窗。
 */
import { Pencil, PencilLine, Shield, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { Credential as CredentialRow } from '@/api/generated/model'
import { ModelMgmtApiKeyField, type ApiKeyFieldType } from '@/features/model-management/components/ModelMgmtApiKeyField'
import { ModelMgmtDialog } from '@/features/model-management/components/ModelMgmtOverlay'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { EMPTY_KEYS, ProviderField, type Keys } from './ProviderField'

export function ConfirmDialog({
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

export function CredentialFormDialog({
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
          <span className="help">密钥加密存储、明文不可回显；如需更换密钥请在列表中使用「轮换」，引用方运行时自动使用最新凭据。</span>
        </div>
      )}
    </ModelMgmtDialog>
  )
}
