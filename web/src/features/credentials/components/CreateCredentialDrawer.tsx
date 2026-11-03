/**
 * CreateCredentialDrawer — 新建凭据抽屉（凭据库域共享组件）。
 *
 * 自 CredentialsPage 抽取（R5 凭据库独立页面改造）：凭据库页与场景锁定
 * 建档共用同一入口，保持「凭据库是唯一密钥源」的单一建档路径。
 * 仅做凭据本体创建，不承载绑定动作（绑定在使用处配置抽屉完成）。
 * 提交即 AES-256-GCM 加密入库、写后即焚。
 */
import { Lock, Shield } from 'lucide-react'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import type { CredentialCreate } from '@/api/generated/model'
import { ModelMgmtApiKeyField, type ApiKeyFieldType } from '@/features/model-management/components/ModelMgmtApiKeyField'
import { ModelMgmtDrawer } from '@/features/model-management/components/ModelMgmtOverlay'
import { ModelMgmtProviderCapabilityIcon, ModelMgmtProviderCapabilityPills } from '@/features/model-management/components/ModelMgmtPills'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import { CAPABILITY_ORDER, capabilityLabel, EMPTY_KEYS, ProviderField, type Keys } from './ProviderField'

export function CreateCredentialDrawer({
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
  onCreate: (body: CredentialCreate) => Promise<void>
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
              <Lock className="ic ic-xs" /> 当前场景已锁定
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
            ? `由调用入口固定为「${capabilityLabel(effectiveScene)}」场景，场景不可换；下方厂商下拉已自动限制为该场景可用厂商。`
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
