import { X, CircleAlert } from 'lucide-react'

interface GraphConfirmDialogProps {
  open: boolean
  title: string
  message: string
  confirmText?: string
  onConfirm: () => void
  onClose: () => void
}

/** 危险操作确认弹窗（tokens .dialog 契约直译；.mask 由页面根统一渲染）。 */
export function GraphConfirmDialog({
  open,
  title,
  message,
  confirmText = '确认删除',
  onConfirm,
  onClose,
}: GraphConfirmDialogProps) {
  if (!open) return null
  return (
    <div className="dialog" data-open="" role="dialog" aria-label={title}>
      <div className="dialog-h">
        <CircleAlert className="ic" style={{ color: 'var(--destructive)' }} aria-hidden />
        <h3 style={{ margin: 0 }}>{title}</h3>
        <span className="flex1" />
        <button className="btn ghost icon sm" onClick={onClose} title="关闭" aria-label="关闭">
          <X className="ic ic-sm" aria-hidden />
        </button>
      </div>
      <div className="dialog-b">{message}</div>
      <div className="dialog-f">
        <button className="btn" onClick={onClose}>
          取消
        </button>
        <button
          className="btn danger"
          onClick={() => {
            onConfirm()
            onClose()
          }}
        >
          {confirmText}
        </button>
      </div>
    </div>
  )
}
