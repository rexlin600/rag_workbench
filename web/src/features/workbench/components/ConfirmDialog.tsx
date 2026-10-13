// R2-D: 已迁移 shadcn 标准件
import { AlertTriangle } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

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

/** 危险操作确认弹窗（决策 #10：shadcn Dialog；Esc / 遮罩关闭由 Radix 接管）。 */
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = '删除',
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onCancel()}>
      <DialogContent
        showCloseButton={false}
        aria-label={title}
        onEscapeKeyDown={(e) => {
          if (busy) e.preventDefault()
        }}
        onInteractOutside={(e) => {
          if (busy) e.preventDefault()
        }}
        className="top-[14vh] left-1/2 translate-x-[-50%] translate-y-0 rounded-[10px] border border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(520px,92vw)]"
      >
        <DialogHeader className="dialog-h flex items-center gap-2.5 px-[18px] pt-3.5 pr-12">
          <AlertTriangle className="ic" style={{ color: 'var(--destructive)' }} />
          <DialogTitle className="text-[15px]">{title}</DialogTitle>
        </DialogHeader>
        <DialogDescription className="dialog-b px-[18px] pb-1 pt-3 text-[13px] text-foreground">
          {message}
        </DialogDescription>
        <div className="dialog-f flex justify-end gap-2 px-[18px] py-3.5">
          <button type="button" className="btn" onClick={onCancel} disabled={busy}>
            取消
          </button>
          <button type="button" className="btn danger" onClick={onConfirm} disabled={busy}>
            {busy ? '处理中…' : confirmLabel}
          </button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
