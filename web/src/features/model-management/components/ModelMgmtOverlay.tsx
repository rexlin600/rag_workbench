// R2-D: 已迁移 shadcn 标准件
/**
 * 模型管理域 · 浮层原语（决策 #10）。
 * 抽屉 = shadcn Sheet（右侧滑入），弹窗 = shadcn Dialog（居中）；遮罩/Esc/焦点圈由 Radix 接管。
 * 内层保留 tokens.css 契约类（.drawer-h/.drawer-b/.drawer-f/.dialog-h/…）以复用既有样式与页面级 CSS。
 */
import type { ReactNode } from 'react'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'

const SHEET_BASE =
  // `mm` 域类：Sheet 经 Radix Portal 挂在 body 下，脱离页面 `.mm` 根，
  // 必须自带域类才能命中 model-mgmt.css 的 .mm .form-grid / .snap-grid / .pill / .mm-sec 等规则
  'mm flex flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop'

/* 下拉弹层(ProviderCombobox)开着时,Escape 只关弹层:
 * Radix 在 document 捕获段处理 Escape,React 层截停够不着,只能在浮层包装上按
 * 「弹层是否在场」阻止本次关闭;弹层自身的 Escape 由组件内处理。 */
function guardEscapeWhileComboboxOpen(e: KeyboardEvent) {
  if (document.querySelector('.pcombo-pop')) e.preventDefault()
}

export function ModelMgmtDrawer({
  open,
  onClose,
  title,
  subtitle,
  wide,
  footer,
  children,
  label,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  subtitle?: ReactNode
  wide?: boolean
  footer?: ReactNode
  children: ReactNode
  label?: string
}) {
  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label={label ?? (typeof title === 'string' ? title : '抽屉')}
        onEscapeKeyDown={guardEscapeWhileComboboxOpen}
        className={`${SHEET_BASE} w-[min(640px,92vw)] sm:max-w-[min(640px,92vw)]${wide ? ' w-[min(880px,94vw)] sm:max-w-[min(880px,94vw)]' : ''}`}
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">{title}</SheetTitle>
            {subtitle ? (
              <SheetDescription className="cell-sub">{subtitle}</SheetDescription>
            ) : null}
          </div>
        </SheetHeader>
        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">{children}</div>
        {footer ? (
          <div className="drawer-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3">{footer}</div>
        ) : null}
      </SheetContent>
    </Sheet>
  )
}

export function ModelMgmtDialog({
  open,
  onClose,
  title,
  icon,
  footer,
  children,
  label,
  width,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  icon?: ReactNode
  footer?: ReactNode
  children: ReactNode
  label?: string
  width?: number
}) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        showCloseButton={false}
        aria-label={label ?? (typeof title === 'string' ? title : '弹窗')}
        style={{ translate: 'none', ...(width ? { width: `min(${width}px, 92vw)` } : {}) }}
        onEscapeKeyDown={guardEscapeWhileComboboxOpen}
        // `mm` 域类：Dialog 同样经 Radix Portal 挂在 body 下（同 SHEET_BASE 的理由）。
        // 居中用 inset-0 + mx-auto 而非 translate；且必须把 translate 钉为 none——
        // Tailwind v4 的 translate-x-0 也生成 translate:0px（非 none），依旧会成为
        // fixed 后代（下拉弹层）的包含块，致其视口定位整体偏移。
        className="mm top-[14vh] left-0 right-0 mx-auto rounded-[10px] border border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(640px,92vw)]"
      >
        <DialogHeader className="dialog-h flex items-center gap-2.5 px-[18px] pt-3.5 pr-12">
          {icon}
          <DialogTitle className="text-[15px]">{title}</DialogTitle>
        </DialogHeader>
        <div className="dialog-b px-[18px] pb-1 pt-3 text-[13.5px] text-muted-foreground">{children}</div>
        {footer ? <div className="dialog-f flex justify-end gap-2 px-[18px] py-3.5">{footer}</div> : null}
      </DialogContent>
    </Dialog>
  )
}
