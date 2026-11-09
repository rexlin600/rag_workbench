// R2-D: 已迁移 shadcn 标准件
/**
 * pipeline 域 · 浮层原语（决策 #10）：
 * PipelineDrawer = shadcn Sheet（新建/编辑一律右滑抽屉；PipelineDialog 为其薄包装）· PipelineDropdown = shadcn DropdownMenu。
 * 遮罩/Esc/焦点圈/点外关闭由 Radix 接管；内层保留 tokens.css 契约类（.drawer-h/.drawer-b/…）。
 */
import {
  type ReactNode,
} from 'react'
import { cn } from '@/lib/utils'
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
  /** 卡片化 body：children 为 FormCard 分节卡时开启。 */
  cards?: boolean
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
  cards,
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
          // 默认宽度走 sheet.tsx 全局层级契约（一级 45vw、叠放二级 42vw…）；
          // 宽档抽屉（880px，与全局 wide 档对齐）显式覆写（SheetContent 自带 sm:max-w-sm）。
          wide && 'w-[min(880px,94vw)] sm:max-w-[min(880px,94vw)]',
        )}
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5">
          {icon}
          <div className="min-w-0 flex-1">
            <SheetTitle className="truncate text-[15px] leading-snug">{title}</SheetTitle>
          </div>
          <div className="min-w-0 shrink">{badges}</div>
        </SheetHeader>
        <div className={cards ? 'drawer-b f-cards' : 'drawer-b min-h-0 flex-1 overflow-y-auto'}>{children}</div>
        {footer != null && <div className="drawer-f mt-auto shrink-0">{footer}</div>}
      </SheetContent>
    </Sheet>
  )
}

export interface PipelineDialogProps {
  open: boolean
  onClose: () => void
  title: string
  icon?: ReactNode
  /** 卡片化 body：children 为 FormCard 分节卡时开启。 */
  cards?: boolean
  children: ReactNode
  footer?: ReactNode
}

export function PipelineDialog({ open, onClose, title, icon, cards, children, footer }: PipelineDialogProps) {
  // Nebula 全局统一：新建 / 编辑一律右滑抽屉（薄包装复用 PipelineDrawer 壳）
  return (
    <PipelineDrawer open={open} onClose={onClose} title={title} icon={icon} cards={cards} footer={footer}>
      {children}
    </PipelineDrawer>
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
