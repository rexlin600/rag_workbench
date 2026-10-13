/**
 * ApiKeyField · 凭据密钥输入（draft credential_type 枚举 api_key | ak_sk）：
 * - api_key：单密钥输入（API Key / Token / 用户名密码型单密钥均归此类型）；
 * - ak_sk：AccessKey ID + Secret Key 双密钥输入；
 * 带「眼睛」明文切换；编辑态留空 = 保持现有密钥（写后即焚：落库 AES-GCM，仅掩码回显）。
 */
import { Eye, EyeOff } from 'lucide-react'
import { useState } from 'react'

export type ApiKeyFieldType = 'api_key' | 'ak_sk'

function EyeToggle({ targetId, label }: { targetId: string; label: string }) {
  const [show, setShow] = useState(false)
  return (
    <button
      type="button"
      className="btn icon sm ghost"
      aria-label={show ? `隐藏${label}` : `显示${label}`}
      title={show ? `隐藏${label}` : `显示${label}`}
      onClick={() => {
        const el = document.getElementById(targetId) as HTMLInputElement | null
        if (el) el.type = el.type === 'password' ? 'text' : 'password'
        setShow((v) => !v)
      }}
    >
      {show ? <EyeOff className="ic ic-sm" /> : <Eye className="ic ic-sm" />}
    </button>
  )
}

export function ModelMgmtApiKeyField({
  idPrefix,
  type,
  editMode,
  onChange,
}: {
  idPrefix: string
  type: ApiKeyFieldType
  /** 编辑态：留空 = 不变 */
  editMode?: boolean
  onChange?: (values: { apiKey: string; accessKey: string; secretKey: string }) => void
}) {
  const [values, setValues] = useState({ apiKey: '', accessKey: '', secretKey: '' })
  const update = (patch: Partial<typeof values>) => {
    const next = { ...values, ...patch }
    setValues(next)
    onChange?.(next)
  }

  if (type === 'ak_sk') {
    return (
      <>
        <div className="field">
          <span className="label">
            AccessKey ID {editMode ? '· 留空保持现有' : <span className="req">*</span>}
          </span>
          <div className="row" style={{ gap: 6 }}>
            <input
              id={`${idPrefix}-ak`}
              className="input mono flex1"
              type="password"
              autoComplete="off"
              placeholder={editMode ? '留空则不修改 AccessKey ID' : 'AKLT-…'}
              value={values.accessKey}
              onChange={(e) => update({ accessKey: e.target.value })}
            />
            <EyeToggle targetId={`${idPrefix}-ak`} label="AccessKey ID" />
          </div>
        </div>
        <div className="field">
          <span className="label">
            Secret Key {editMode ? '· 留空保持现有' : <span className="req">*</span>}
          </span>
          <div className="row" style={{ gap: 6 }}>
            <input
              id={`${idPrefix}-sk`}
              className="input mono flex1"
              type="password"
              autoComplete="off"
              placeholder={editMode ? '留空则不修改 Secret Key' : '与 AccessKey 配对的 Secret'}
              value={values.secretKey}
              onChange={(e) => update({ secretKey: e.target.value })}
            />
            <EyeToggle targetId={`${idPrefix}-sk`} label="Secret Key" />
          </div>
          <span className="help">
            填写任一则该字段轮换并 AES-GCM 加密入库（AK/SK 双字段 cipher），此后仅掩码回显
          </span>
        </div>
      </>
    )
  }

  return (
    <div className="field">
      <span className="label">
        API Key {editMode ? '· 留空保持现有密钥' : <span className="req">*</span>}
      </span>
      <div className="row" style={{ gap: 6 }}>
        <input
          id={`${idPrefix}-key`}
          className="input mono flex1"
          type="password"
          autoComplete="off"
          placeholder={editMode ? '留空则不修改密钥' : 'sk-…'}
          value={values.apiKey}
          onChange={(e) => update({ apiKey: e.target.value })}
        />
        <EyeToggle targetId={`${idPrefix}-key`} label="密钥" />
      </div>
      <span className="help">
        {editMode
          ? '填写则轮换为新密钥并 AES-GCM 加密入库，此后仅掩码回显'
          : '保存后仅显示掩码，无法再次查看完整密钥（写后即焚）。'}
      </span>
    </div>
  )
}

/** 掩码展示：按契约 Credential 的 *_masked 字段拼装；缺失时按类型给占位。 */
export function maskedCredentialText(
  cred: {
    credential_type: string
    api_key_masked?: string | null
    access_key_masked?: string | null
    secret_key_masked?: string | null
  },
): string {
  if (cred.credential_type === 'ak_sk') {
    const ak = cred.access_key_masked || 'AK***'
    const sk = cred.secret_key_masked || 'SK***'
    return `${ak} · ${sk}`
  }
  return cred.api_key_masked || 'sk-***'
}
