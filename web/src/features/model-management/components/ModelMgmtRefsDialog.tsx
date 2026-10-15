/**
 * 模型被业务引用 · 禁用拦截弹窗（后端 409 conflict → detail.references）。
 * 列出全部占用位置（scene + target），提示先在业务侧替换为其他模型后再禁用。
 */
import { AlertTriangle, Unplug } from 'lucide-react'
import { ModelMgmtDialog } from './ModelMgmtOverlay'

/** 契约 ModelReferenceItem：scene=引用场景，target=所在业务对象名。 */
export interface ModelReferenceItem {
  scene: string
  target: string
}

/** 从 AxiosError 提取 409 detail.references（无则空数组）。 */
export function extractModelReferences(error: unknown): ModelReferenceItem[] {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (!detail || typeof detail !== 'object') return []
  const refs = (detail as { references?: unknown }).references
  if (!Array.isArray(refs)) return []
  return refs.filter(
    (r): r is ModelReferenceItem =>
      !!r && typeof r === 'object' && typeof (r as ModelReferenceItem).scene === 'string',
  )
}

export function ModelMgmtRefsDialog({
  open,
  onClose,
  title,
  references,
}: {
  open: boolean
  onClose: () => void
  /** 被拦截的模型/实例名 */
  title: string
  references: ModelReferenceItem[]
}) {
  return (
    <ModelMgmtDialog
      open={open}
      onClose={onClose}
      width={520}
      title={
        <span className="row" style={{ gap: 8 }}>
          <AlertTriangle className="ic" style={{ color: 'var(--warn)' }} />
          无法停用：{title} 仍被业务引用
        </span>
      }
      footer={
        <button type="button" className="btn primary" onClick={onClose}>
          知道了
        </button>
      }
    >
      <p style={{ marginBottom: 10 }}>
        该模型正在被以下 {references.length} 处业务使用，只有全部替换为其他模型后才可停用：
      </p>
      <div className="bind-list" style={{ marginBottom: 10 }}>
        {references.map((r, i) => (
          <div className="bind-row" key={`${r.scene}-${i}`} style={{ borderRadius: 6, padding: '8px 10px' }}>
            <span className="row" style={{ gap: 6 }}>
              <Unplug className="ic ic-sm" style={{ color: 'var(--muted-fg)', flex: 'none' }} />
              <span style={{ fontSize: 13 }}>{r.scene}</span>
            </span>
          </div>
        ))}
      </div>
      <p className="muted" style={{ fontSize: 12.5 }}>
        替换入口：系统配置的「任务模型」与「Agent 预设」页面。全部替换后回到本页重新停用。
      </p>
    </ModelMgmtDialog>
  )
}
