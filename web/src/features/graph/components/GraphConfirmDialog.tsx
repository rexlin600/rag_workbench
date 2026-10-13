// R2-D: 已迁移 shadcn 标准件
import { CircleAlert } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

interface GraphConfirmDialogProps {
  open: boolean
  title: string
  message: string
  confirmText?: string
  onConfirm: () => void
  onClose: () => void
}

/** 危险操作确认弹窗（决策 #10：shadcn Dialog；遮罩由 Radix 接管，页面级 .mask 已移除）。 */
export function GraphConfirmDialog({
  open,
  title,
  message,
  confirmText = '确认删除',
  onConfirm,
  onClose,
}: GraphConfirmDialogProps) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        showCloseButton={false}
        aria-label={title}
        className="top-[14vh] left-1/2 translate-x-[-50%] translate-y-0 rounded-[10px] border border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(520px,92vw)]"
      >
        <DialogHeader className="dialog-h flex items-center gap-2.5 px-[18px] pt-3.5 pr-12">
          <CircleAlert className="ic" style={{ color: 'var(--destructive)' }} aria-hidden />
          <DialogTitle className="text-[15px]">{title}</DialogTitle>
        </DialogHeader>
        <DialogDescription className="dialog-b px-[18px] pb-1 pt-3 text-[13.5px] text-foreground">
          {message}
        </DialogDescription>
        <div className="dialog-f flex justify-end gap-2 px-[18px] py-3.5">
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
      </DialogContent>
    </Dialog>
  )
}
