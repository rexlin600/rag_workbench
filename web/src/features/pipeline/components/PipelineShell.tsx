// R2-D: 已迁移 shadcn 标准件
/**
 * pipeline 域 · 浮层原语（决策 #10）：
 * PipelineDrawer = shadcn Sheet · PipelineDialog = shadcn Dialog · PipelineDropdown = shadcn DropdownMenu。
 * 遮罩/Esc/焦点圈/点外关闭由 Radix 接管；内层保留 tokens.css 契约类（.drawer-h/.drawer-b/…）。
 */
import { ChevronRight, Lock } from 'lucide-react'
import {
  type ReactNode,
} from 'react'
import { cn } from '@/lib/utils'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'

const SHEET_BASE =
  'flex flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop'

export interface PipelineDrawerProps {
  open: boolean
  onClose: () => void
  title: string
  icon?: ReactNode
  /** 头部徽章（如当前知识库 / 到达态）。 */
  badges?: ReactNode
  wide?: boolean
  children: ReactNode
  footer?: ReactNode
}

export function PipelineDrawer({
  open,
  onClose,
  title,
  icon,
  badges,
  wide,
  children,
  footer,
}: PipelineDrawerProps) {
  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label={title}
        className={cn(
          SHEET_BASE,
          'w-[92vw] max-w-[560px] sm:w-[560px] sm:max-w-[560px]',
          // SheetContent 自带 sm:max-w-sm；宽设置抽屉必须在同一断点显式覆写。
          wide && 'w-[96vw] max-w-[820px] sm:w-[820px] sm:max-w-[820px]',
        )}
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          {icon}
          <div className="min-w-0 flex-1">
            <SheetTitle className="truncate text-[15px] leading-snug">{title}</SheetTitle>
          </div>
          <div className="min-w-0 shrink">{badges}</div>
        </SheetHeader>
        <div className="drawer-b min-h-0 flex-1 overflow-y-auto p-[18px]">{children}</div>
        {footer != null && (
          <div className="drawer-f mt-auto shrink-0 flex justify-end gap-2 border-t border-border px-[18px] py-3">{footer}</div>
        )}
      </SheetContent>
    </Sheet>
  )
}

export interface PipelineDialogProps {
  open: boolean
  onClose: () => void
  title: string
  icon?: ReactNode
  children: ReactNode
  footer?: ReactNode
}

export function PipelineDialog({ open, onClose, title, icon, children, footer }: PipelineDialogProps) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        showCloseButton={false}
        aria-label={title}
        className="top-[14vh] left-1/2 translate-x-[-50%] translate-y-0 rounded-[10px] border border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(520px,92vw)]"
      >
        <DialogHeader className="dialog-h flex items-center gap-2.5 px-[18px] pt-3.5 pr-12">
          {icon}
          <DialogTitle className="text-[15px]">{title}</DialogTitle>
        </DialogHeader>
        <div className="dialog-b px-[18px] pb-1 pt-3 text-[13.5px] text-muted-foreground">{children}</div>
        {footer != null && <div className="dialog-f flex justify-end gap-2 px-[18px] py-3.5">{footer}</div>}
      </DialogContent>
    </Dialog>
  )
}

export interface PipelineMenuItem {
  key: string
  label: string
  icon?: ReactNode
  danger?: boolean
  sepBefore?: boolean
  onSelect: () => void
}

/** 行内「更多操作」菜单：shadcn DropdownMenu（点外/Esc 关闭，方向键导航）。 */
export function PipelineDropdown({
  button,
  items,
  title,
}: {
  button: ReactNode
  items: PipelineMenuItem[]
  title?: string
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className="btn ghost icon sm inline-flex"
        title={title ?? '更多操作'}
        aria-haspopup="menu"
      >
        {button}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="menu min-w-[10rem]">
        {items.map((item) => (
          <div key={item.key}>
            {item.sepBefore && <DropdownMenuSeparator asChild><div className="sep" /></DropdownMenuSeparator>}
            <DropdownMenuItem
              className={cn('item cursor-pointer', item.danger && 'danger')}
              onSelect={() => item.onSelect()}
            >
              {item.icon}
              {item.label}
            </DropdownMenuItem>
          </div>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** 重跑 / 上传抽屉共用的五步折叠手风琴一步（原型 details.sec 直译）。 */
export function PipelineConfigStep({
  no,
  title,
  cnt,
  locked,
  open,
  onToggle,
  lockText,
  children,
}: {
  no: number
  title: string
  cnt?: string
  locked?: boolean
  open: boolean
  onToggle: (open: boolean) => void
  lockText?: string
  children: ReactNode
}) {
  const onSummaryClick = (e: { preventDefault: () => void }) => {
    if (locked) {
      e.preventDefault()
    }
  }
  return (
    <details
      className={cn('sec', locked && 'locked')}
      open={locked ? false : open}
      onToggle={(e) => {
        if (locked) return
        onToggle((e.target as HTMLDetailsElement).open)
      }}
    >
      <summary onClick={onSummaryClick}>
        <span className="sec-no">{no}</span>
        <span className="sec-title">{title}</span>
        <span className="cnt" title={cnt}>
          {locked ? (lockText ?? '已完成 · 参数锁定') : (cnt ?? '')}
        </span>
        <Lock className="ic-sm ic lock-ic" />
        <ChevronRight className="ic-sm ic chev" />
      </summary>
      <div className="sec-b">{children}</div>
    </details>
  )
}
