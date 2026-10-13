import { useEffect, useRef } from 'react'
import { AlertTriangle } from 'lucide-react'

export interface ConfirmDialogProps {
  open: boolean
  title: string
  /** 描述（支持换行） */
  message: string
  confirmLabel?: string
  busy?: boolean
  onConfirm: () => void
  onCancel: () => void
}

/** 危险操作确认弹窗（tokens .dialog/.mask 直译；Esc / 遮罩关闭）。 */
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = '删除',
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const confirmRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    confirmRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCancel()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onCancel])

  if (!open) return null
  return (
    <>
      <div className="mask" style={{ opacity: 1, pointerEvents: 'auto' }} onClick={onCancel} aria-hidden="true" />
      <div className="dialog" role="alertdialog" aria-modal="true" aria-label={title} data-open>
        <div className="dialog-h">
          <AlertTriangle className="ic" style={{ color: 'var(--destructive)' }} />
          <h3>{title}</h3>
        </div>
        <div className="dialog-b">
          <p style={{ color: 'var(--foreground)' }}>{message}</p>
        </div>
        <div className="dialog-f">
          <button type="button" className="btn" onClick={onCancel} disabled={busy}>
            取消
          </button>
          <button type="button" ref={confirmRef} className="btn danger" onClick={onConfirm} disabled={busy}>
            {busy ? '处理中…' : confirmLabel}
          </button>
        </div>
      </div>
    </>
  )
}
