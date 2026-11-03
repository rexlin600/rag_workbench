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
  // Nebula 全局统一：新建 / 编辑一律右滑抽屉
  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        aria-label={title}
        className="flex w-[min(640px,92vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(640px,92vw)]"
      >
        <SheetHeader className="dialog-h flex items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          {icon}
          <SheetTitle className="text-[15px]">{title}</SheetTitle>
        </SheetHeader>
        <div className="dialog-b flex-1 overflow-y-auto px-[18px] pb-1 pt-3 text-[13.5px] text-muted-foreground">{children}</div>
        {footer != null && <div className="dialog-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3.5">{footer}</div>}
      </SheetContent>
    </Sheet>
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
      {/* 不可用旧 .menu 类（display:none，仅原型 .dropdown.open 可显；Portal 下菜单永远不可见） */}
      <DropdownMenuContent align="end" className="min-w-[10rem] rounded-xl p-1.5">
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
