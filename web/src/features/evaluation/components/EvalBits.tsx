/** evaluation 域通用小组件：模式 pill / 状态徽章 / 分页器 / 确认弹窗 / 抽屉与弹窗外壳。
 * 交互与 tokens.css 同名类对齐（.drawer[data-open] / .dialog[data-open] / .pager …）。 */
import { useEffect, type ReactNode } from 'react'
import { CheckCircle2, Info, LoaderCircle, TriangleAlert, X, XCircle } from 'lucide-react'
import { cn } from '@/lib/utils'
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

/* ---------------- 分页器（每页 select · 共 N 条 · 窗口页码 + 省略号） ---------------- */
export function EvalPager({
  page,
  size,
  total,
  onPage,
  onSize,
  sizeOptions = [20, 50, 100],
}: {
  page: number
  size: number
  total: number
  onPage: (p: number) => void
  onSize?: (s: number) => void
  sizeOptions?: number[]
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
  return (
    <div className="pager">
      <span className="info">
        每页
        <select
          className="select"
          style={{ width: 62, height: 26, padding: '0 16px 0 6px', fontSize: 12, margin: '0 4px' }}
          aria-label="每页行数"
          value={size}
          onChange={(e) => onSize?.(Number(e.target.value))}
        >
          {sizeOptions.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        · 共 <span className="num">{total}</span> 条
      </span>
      <button type="button" title="上一页" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        ‹
      </button>
      <span className="row" style={{ gap: 4 }}>
        {visible.map((p, i) => (
          <span key={p} className="row" style={{ gap: 4 }}>
            {i > 0 && p - visible[i - 1] > 1 ? <span className="gap">…</span> : null}
            <button type="button" className={cn(p === page && 'on')} onClick={() => onPage(p)}>
              {p}
            </button>
          </span>
        ))}
      </span>
      <button type="button" title="下一页" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        ›
      </button>
    </div>
  )
}

/* ---------------- 抽屉 / 弹窗外壳（data-open 由 tokens.css 接管过渡与遮罩） ---------------- */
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
    <>
      <div className="mask" />
      <div className={cn('drawer', wide && 'w-lg')} role="dialog" aria-label={typeof title === 'string' ? title : '抽屉'} {...(open ? { 'data-open': '' } : {})}>
        <div className="drawer-h">
          {icon}
          <div className="flex1" style={{ minWidth: 0 }}>
            <h3 className="truncate">{title}</h3>
            {sub ? <div className="cell-sub" style={{ fontSize: 12 }}>{sub}</div> : null}
          </div>
          {badge}
          {headerExtra}
          <span className="spacer" />
          <button type="button" className="btn ghost icon" onClick={onClose} title="关闭">
            <X className="ic" />
          </button>
        </div>
        <div className="drawer-b">{children}</div>
        {footer ? <div className="drawer-f">{footer}</div> : null}
      </div>
    </>
  )
}

export function EvalDialog({
  open,
  onClose,
  title,
  icon,
  badge,
  footer,
  children,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  icon?: ReactNode
  badge?: ReactNode
  footer?: ReactNode
  children: ReactNode
}) {
  if (!open) return null
  return (
    <>
      <div className="mask" />
      <div
        className="dialog"
        role="dialog"
        aria-label={typeof title === 'string' ? title : '弹窗'}
        data-open=""
      >
        <div className="dialog-h">
          {icon}
          <h3 style={{ margin: 0 }}>{title}</h3>
          {badge}
          <span className="flex1" />
          <button type="button" className="btn ghost icon sm" onClick={onClose} title="关闭">
            <X className="ic ic-sm" />
          </button>
        </div>
        <div className="dialog-b">{children}</div>
        {footer ? <div className="dialog-f">{footer}</div> : null}
      </div>
    </>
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

/** 打开抽屉/弹窗时锁 body 滚动（与原型 data-open 行为一致）。 */
export function useLockBodyScroll(locked: boolean) {
  useEffect(() => {
    if (!locked) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [locked])
}

export type { EvalMode }
