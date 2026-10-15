// R2-D: 已迁移 shadcn 标准件
/** evaluation 域通用小组件：模式 pill / 状态徽章 / 分页器 / 确认弹窗 / 抽屉与弹窗外壳。
 *  决策 #10：抽屉=shadcn Sheet、弹窗=shadcn Dialog、分页=shadcn Pagination；遮罩/Esc 由 Radix 接管。 */
import { type ReactNode } from 'react'
import { CheckCircle2, Info, LoaderCircle, TriangleAlert, XCircle } from 'lucide-react'
import { cn } from '@/lib/utils'
import { PAGE_SIZE_OPTIONS } from '@/lib/pagination'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
} from '@/components/ui/pagination'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { modeLabel, statusMeta, type EvalMode } from '../lib'

/* ---------------- 检索模式 pill（色 + 圆点 + 文字） ---------------- */
const MODE_PILL_STYLE: Record<string, { bg: string; fg: string }> = {
  hybrid: { bg: 'var(--info-soft)', fg: 'var(--info)' },
  vector: { bg: 'color-mix(in oklab, var(--primary) 8%, var(--card))', fg: 'var(--primary)' },
  local: { bg: 'var(--warn-soft)', fg: 'var(--warn)' },
  global: { bg: 'color-mix(in oklab, var(--muted-fg) 9%, var(--card))', fg: 'var(--muted-fg)' },
  graph: { bg: 'var(--ok-soft)', fg: 'var(--ok)' },
  mix: { bg: 'color-mix(in oklab, var(--primary) 14%, var(--card))', fg: 'var(--primary)' },
}

export function EvalModePill({ mode }: { mode: string | null | undefined }) {
  const s = MODE_PILL_STYLE[mode ?? ''] ?? MODE_PILL_STYLE.global
  return (
    <span
      className="inline-flex items-center gap-[5px] rounded-full border border-transparent px-[9px] py-px text-[11.5px] font-semibold leading-[1.7] whitespace-nowrap"
      style={{ background: s.bg, color: s.fg }}
    >
      <span className="h-1.5 w-1.5 flex-none rounded-full" style={{ background: 'currentColor' }} />
      {modeLabel(mode)}
    </span>
  )
}

/* ---------------- 状态徽章（ok/warn/err + 图标，不只靠色） ---------------- */
export function EvalStatusBadge({ status }: { status: string | null | undefined }) {
  const meta = statusMeta(status)
  return (
    <span className={`badge ${meta.tone}`} title={meta.label}>
      {meta.spinning ? <LoaderCircle className="ic ic-sm ic-spin" /> : meta.tone === 'ok' ? <span className="dot" /> : null}
      {meta.tone === 'err' && !meta.spinning ? <XCircle className="ic ic-sm" /> : null}
      {meta.label}
    </span>
  )
}

/* ---------------- 分页器（每页 select · 共 N 条 · shadcn Pagination 页码窗口 + 省略号；底脚右下对齐） ---------------- */
export function EvalPager({
  page,
  size,
  total,
  onPage,
  onSize,
  sizeOptions = PAGE_SIZE_OPTIONS,
}: {
  page: number
  size: number
  total: number
  onPage: (p: number) => void
  /** 传入则展示每页条数选择（缺省为固定 size、不渲染选择器）。 */
  onSize?: (s: number) => void
  sizeOptions?: readonly number[]
}) {
  const pages = Math.max(1, Math.ceil(total / size))
  let visible: number[]
  if (pages <= 7) {
    visible = Array.from({ length: pages }, (_, i) => i + 1)
  } else {
    visible = [1, 2, page - 1, page, page + 1, pages]
      .filter((n) => n >= 1 && n <= pages)
      .filter((n, i, arr) => arr.indexOf(n) === i)
      .sort((a, b) => a - b)
  }
  const go = (p: number) => (e: { preventDefault: () => void }) => {
    e.preventDefault()
    onPage(p)
  }
  const linkCls =
    'size-[28px] min-w-[30px] border px-2 font-mono text-[12.5px] disabled:pointer-events-none disabled:opacity-45'
  return (
    <Pagination className="pager justify-end mx-0 mt-3.5 mb-0.5 w-auto flex-wrap" aria-label="分页">
      <span className="info mr-2.5 flex items-center gap-1 text-xs text-muted-foreground">
        每页
        {onSize ? (
          <Select value={String(size)} onValueChange={(v) => onSize(Number(v))}>
            <SelectTrigger className="h-[26px] w-[62px] px-1.5 text-xs" aria-label="每页行数">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {sizeOptions.map((s) => (
                <SelectItem key={s} value={String(s)}>
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : (
          <span className="num">{size}</span>
        )}
        · 共 <span className="num">{total}</span> 条
      </span>
      <PaginationContent>
        <PaginationItem>
          <PaginationLink
            href="#"
            aria-label="上一页"
            size="default"
            className={cn(linkCls, 'border-border bg-card hover:bg-secondary')}
            aria-disabled={page <= 1 || undefined}
            onClick={page <= 1 ? (e) => e.preventDefault() : go(page - 1)}
          >
            ‹
          </PaginationLink>
        </PaginationItem>
        {visible.map((p, i) => (
          <PaginationItem key={p} className="contents">
            {i > 0 && p - visible[i - 1] > 1 ? (
              <PaginationEllipsis className="gap size-7 text-muted-foreground" />
            ) : null}
            <PaginationLink
              href="#"
              isActive={p === page}
              className={cn(
                linkCls,
                p === page
                  ? 'border-primary bg-primary font-semibold text-primary-fg hover:bg-primary/90'
                  : 'border-border bg-card hover:bg-secondary',
              )}
              onClick={go(p)}
            >
              {p}
            </PaginationLink>
          </PaginationItem>
        ))}
        <PaginationItem>
          <PaginationLink
            href="#"
            aria-label="下一页"
            size="default"
            className={cn(linkCls, 'border-border bg-card hover:bg-secondary')}
            aria-disabled={page >= pages || undefined}
            onClick={page >= pages ? (e) => e.preventDefault() : go(page + 1)}
          >
            ›
          </PaginationLink>
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  )
}

/* ---------------- 抽屉外壳（shadcn Sheet；显隐过渡由 Radix 接管） ---------------- */
export function EvalDrawer({
  open,
  onClose,
  title,
  sub,
  icon,
  badge,
  wide,
  headerExtra,
  footer,
  children,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  sub?: ReactNode
  icon?: ReactNode
  badge?: ReactNode
  wide?: boolean
  headerExtra?: ReactNode
  footer?: ReactNode
  children: ReactNode
}) {
  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label={typeof title === 'string' ? title : '抽屉'}
        className={cn(
          'flex flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop',
          'w-[min(560px,92vw)] sm:max-w-[min(560px,92vw)]',
          wide && 'w-[min(760px,94vw)] sm:max-w-[min(760px,94vw)]',
        )}
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          {icon}
          <div className="min-w-0 flex-1">
            <SheetTitle className="truncate text-[15px] leading-snug">{title}</SheetTitle>
            {sub ? <SheetDescription className="cell-sub text-xs">{sub}</SheetDescription> : null}
          </div>
          {badge}
          {headerExtra}
        </SheetHeader>
        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">{children}</div>
        {footer ? (
          <div className="drawer-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3">{footer}</div>
        ) : null}
      </SheetContent>
    </Sheet>
  )
}

export function EvalDialog({
  open,
  onClose,
  title,
  icon,
  badge,
  wide,
  xwide,
  footer,
  children,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  icon?: ReactNode
  badge?: ReactNode
  /** 宽版（760px）：题目编辑等需要更大渲染空间的表单。 */
  wide?: boolean
  /** 超宽版（920px）：逐题详情左右分栏（正文 + 命中分块侧栏）。 */
  xwide?: boolean
  footer?: ReactNode
  children: ReactNode
}) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        showCloseButton={false}
        aria-label={typeof title === 'string' ? title : '弹窗'}
        className={cn(
          'top-[14vh] left-1/2 translate-x-[-50%] translate-y-0 rounded-[10px] border border-border bg-card p-0 text-card-foreground shadow-pop',
          // 限高 + 头/底固定、正文滚动：长内容（逐题答案/命中分块）不再溢出视口被裁切
          'max-h-[80vh] grid-rows-[auto_minmax(0,1fr)_auto]',
          xwide
            ? 'sm:max-w-[min(920px,94vw)]'
            : wide
              ? 'sm:max-w-[min(760px,94vw)]'
              : 'sm:max-w-[min(520px,92vw)]',
        )}
      >
        <DialogHeader className="dialog-h flex items-center gap-2.5 px-[18px] pt-3.5 pr-12">
          {icon}
          <DialogTitle className="text-[15px]">{title}</DialogTitle>
          {badge}
        </DialogHeader>
        <div className="dialog-b min-h-0 overflow-y-auto px-[18px] pb-1 pt-3 text-[13.5px] text-muted-foreground">{children}</div>
        {footer ? <div className="dialog-f flex justify-end gap-2 px-[18px] py-3.5">{footer}</div> : null}
      </DialogContent>
    </Dialog>
  )
}

/* ---------------- 确认弹窗（危险操作 / 重试均复用） ---------------- */
export function EvalConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  confirmText = '确认',
  danger,
  busy,
  children,
}: {
  open: boolean
  onClose: () => void
  onConfirm: () => void
  title: string
  confirmText?: string
  danger?: boolean
  busy?: boolean
  children: ReactNode
}) {
  return (
    <EvalDialog
      open={open}
      onClose={onClose}
      title={title}
      icon={
        danger ? (
          <TriangleAlert className="ic-lg" style={{ color: 'var(--warn)' }} />
        ) : (
          <Info className="ic-lg" style={{ color: 'var(--info)' }} />
        )
      }
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className={cn('btn', danger ? 'danger' : 'primary')} disabled={busy} onClick={onConfirm}>
            {busy ? <LoaderCircle className="ic ic-sm ic-spin" /> : null}
            {confirmText}
          </button>
        </>
      }
    >
      <div style={{ color: 'var(--foreground)', fontSize: 13 }}>{children}</div>
    </EvalDialog>
  )
}

/* ---------------- 空态 ---------------- */
export function EvalEmpty({ title, hint, icon }: { title: string; hint?: string; icon?: ReactNode }) {
  return (
    <div className="empty">
      <div className="e-ic">{icon ?? <Info className="ic" />}</div>
      <div className="e-t">{title}</div>
      {hint ? <p>{hint}</p> : null}
    </div>
  )
}

/* ---------------- 成功提示小图标 ---------------- */
export function EvalOkIcon({ className }: { className?: string }) {
  return <CheckCircle2 className={cn('ic', className)} />
}

export type { EvalMode }
