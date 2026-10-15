/**
 * ApiKeyField · 凭据密钥输入（draft credential_type 枚举 api_key | ak_sk | basic）：
 * - api_key：单密钥输入 + 可选用户名（Tencent VectorDB 等「用户名 + API Key」组合）；
 * - ak_sk：AccessKey ID + Secret Key 双密钥输入；
 * - basic：用户名 + 密码（本地服务 / 图数据库等账号密码型接入）；
 * - 新建态：写后即焚（落库 AES-GCM，仅掩码回显）；
 * - 编辑态：留空 = 保持现有密钥；「眼睛」经 reveal 接口解码回显原值
 *   （解密一次后驻留输入框，再点仅在明文/密文显示间切换）。
 */
import { Eye, EyeOff, Loader2 } from 'lucide-react'
import { useState } from 'react'

export type ApiKeyFieldType = 'api_key' | 'ak_sk' | 'basic'

export type ApiKeyFieldValues = { apiKey: string; accessKey: string; secretKey: string; username: string; password: string }

function EyeToggle({
  shown,
  busy,
  label,
  onToggle,
}: {
  shown: boolean
  busy?: boolean
  label: string
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      className="btn icon sm ghost"
      aria-label={shown ? `隐藏${label}` : `显示${label}`}
      title={shown ? `隐藏${label}` : `显示${label}`}
      disabled={busy}
      onClick={onToggle}
    >
      {busy ? <Loader2 className="ic ic-sm ic-spin" /> : shown ? <EyeOff className="ic ic-sm" /> : <Eye className="ic ic-sm" />}
    </button>
  )
}

export function ModelMgmtApiKeyField({
  idPrefix,
  type,
  editMode,
  onChange,
  reveal,
}: {
  idPrefix: string
  type: ApiKeyFieldType
  /** 编辑态：留空 = 不变；提供 reveal 时眼睛可解码查看原值 */
  editMode?: boolean
  onChange?: (values: ApiKeyFieldValues) => void
  /** 编辑态「眼睛」解码原值的加载器（后端 reveal 接口）；解密一次后驻留 */
  reveal?: () => Promise<Partial<Omit<ApiKeyFieldValues, never>>>
}) {
  const [values, setValues] = useState<ApiKeyFieldValues>({ apiKey: '', accessKey: '', secretKey: '', username: '', password: '' })
  const [show, setShow] = useState({ apiKey: false, accessKey: false, secretKey: false, username: false, password: false })
  const [revealed, setRevealed] = useState(false)
  const [revealing, setRevealing] = useState(false)
  const update = (patch: Partial<ApiKeyFieldValues>) => {
    const next = { ...values, ...patch }
    setValues(next)
    onChange?.(next)
  }

  /** 眼睛点击：首次显示时经 reveal 解密原值并回填；此后仅切换明文/密文显示。 */
  const toggleShow = async (field: keyof ApiKeyFieldValues, label: string) => {
    const nextShow = !show[field]
    if (nextShow && reveal && !revealed) {
      setRevealing(true)
      try {
        const plain = await reveal()
        update({
          apiKey: plain.apiKey ?? values.apiKey,
          accessKey: plain.accessKey ?? values.accessKey,
          secretKey: plain.secretKey ?? values.secretKey,
          username: plain.username ?? values.username,
          password: plain.password ?? values.password,
        })
        setRevealed(true)
      } catch {
        return // 全局 onError 已 toast；保持隐藏
      } finally {
        setRevealing(false)
      }
    }
    setShow((s) => ({ ...s, [field]: nextShow }))
    void label
  }

  if (type === 'basic') {
    return (
      <>
        <div className="field">
          <span className="label">
            用户名 {editMode ? '· 留空保持现有' : <span className="req">*</span>}
          </span>
          <div className="row" style={{ gap: 6 }}>
            <input
              id={`${idPrefix}-user`}
              className="input mono flex1"
              type={show.username ? 'text' : 'password'}
              autoComplete="off"
              placeholder={editMode ? '留空则不修改用户名；点眼睛查看原值' : '如 neo4j'}
              value={values.username}
              onChange={(e) => update({ username: e.target.value })}
            />
            <EyeToggle
              shown={show.username}
              busy={revealing}
              label="用户名"
              onToggle={() => void toggleShow('username', '用户名')}
            />
          </div>
        </div>
        <div className="field">
          <span className="label">
            密码 {editMode ? '· 留空保持现有' : <span className="req">*</span>}
          </span>
          <div className="row" style={{ gap: 6 }}>
            <input
              id={`${idPrefix}-pwd`}
              className="input mono flex1"
              type={show.password ? 'text' : 'password'}
              autoComplete="new-password"
              placeholder={editMode ? '留空则不修改密码；点眼睛查看原值' : '登录密码'}
              value={values.password}
              onChange={(e) => update({ password: e.target.value })}
            />
            <EyeToggle
              shown={show.password}
              busy={revealing}
              label="密码"
              onToggle={() => void toggleShow('password', '密码')}
            />
          </div>
          <span className="help">
            {editMode
              ? '填写任一则该字段更新并 AES-GCM 加密入库；点眼睛解码查看当前原值'
              : '保存后仅显示掩码；用户名与密码分别 AES-GCM 加密入库'}
          </span>
        </div>
      </>
    )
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
              type={show.accessKey ? 'text' : 'password'}
              autoComplete="off"
              placeholder={editMode ? '留空则不修改 AccessKey ID；点眼睛查看原值' : 'AKLT-…'}
              value={values.accessKey}
              onChange={(e) => update({ accessKey: e.target.value })}
            />
            <EyeToggle
              shown={show.accessKey}
              busy={revealing}
              label="AccessKey ID"
              onToggle={() => void toggleShow('accessKey', 'AccessKey ID')}
            />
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
              type={show.secretKey ? 'text' : 'password'}
              autoComplete="off"
              placeholder={editMode ? '留空则不修改 Secret Key；点眼睛查看原值' : '与 AccessKey 配对的 Secret'}
              value={values.secretKey}
              onChange={(e) => update({ secretKey: e.target.value })}
            />
            <EyeToggle
              shown={show.secretKey}
              busy={revealing}
              label="Secret Key"
              onToggle={() => void toggleShow('secretKey', 'Secret Key')}
            />
          </div>
          <span className="help">
            {editMode
              ? '填写任一则该字段更新并 AES-GCM 加密入库；点眼睛解码查看当前原值'
              : '保存后仅显示掩码；填写任一则该字段加密入库（AK/SK 双字段 cipher）'}
          </span>
        </div>
      </>
    )
  }

  return (
    <>
      <div className="field">
        <span className="label">
          API Key {editMode ? '· 留空保持现有密钥' : <span className="req">*</span>}
        </span>
        <div className="row" style={{ gap: 6 }}>
          <input
            id={`${idPrefix}-key`}
            className="input mono flex1"
            type={show.apiKey ? 'text' : 'password'}
            autoComplete="off"
            placeholder={editMode ? '留空则不修改密钥；点眼睛查看原值' : 'sk-…'}
            value={values.apiKey}
            onChange={(e) => update({ apiKey: e.target.value })}
          />
          <EyeToggle
            shown={show.apiKey}
            busy={revealing}
            label="密钥"
            onToggle={() => void toggleShow('apiKey', '密钥')}
          />
        </div>
        <span className="help">
          {editMode
            ? '点眼睛解码查看当前原值；填写则更新并 AES-GCM 加密入库'
            : '保存后仅显示掩码，无法再次查看完整密钥（写后即焚）。'}
        </span>
      </div>
      <div className="field">
        <span className="label">
          用户名 <span className="cell-sub">（可选）</span>
          {editMode ? ' · 留空保持现有' : ''}
        </span>
        <div className="row" style={{ gap: 6 }}>
          <input
            id={`${idPrefix}-user`}
            className="input mono flex1"
            autoComplete="off"
            placeholder="与 API Key 搭配的账号，如 Tencent VectorDB 的 username"
            value={values.username}
            onChange={(e) => update({ username: e.target.value })}
          />
        </div>
        <span className="help">仅部分服务需要（API Key + 用户名组合）；留空即纯 API Key 凭据</span>
      </div>
    </>
  )
}

/** 掩码展示：按契约 Credential 的 *_masked 字段拼装；缺失时按类型给占位。 */
export function maskedCredentialText(
  cred: {
    credential_type: string
    api_key_masked?: string | null
    access_key_masked?: string | null
    secret_key_masked?: string | null
    username_masked?: string | null
  },
): string {
  if (cred.credential_type === 'ak_sk') {
    const ak = cred.access_key_masked || 'AK***'
    const sk = cred.secret_key_masked || 'SK***'
    return `${ak} · ${sk}`
  }
  if (cred.credential_type === 'basic') {
    return `${cred.username_masked || 'user-***'} · pwd-***`
  }
  return cred.api_key_masked || 'sk-***'
}
