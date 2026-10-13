import { ChevronRight, Lock, X } from 'lucide-react'
import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { cn } from '@/lib/utils'

/* 原型 .drawer/.dialog/.mask/.dropdown 的 DOM 直译（tokens.css 承载样式，
 * data-open 属性驱动显隐；Esc 关闭，遮罩点击关闭）。 */

function useEscapeClose(open: boolean, onClose: () => void) {
  useEffect(() => {
    if (!open) return
    const handler = (e: globalThis.KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])
}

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
  useEscapeClose(open, onClose)
  return (
    <>
      <div className="mask" data-open={open || undefined} onClick={onClose} />
      <aside
        className={cn('drawer', wide && 'w-lg')}
        data-open={open || undefined}
        role="dialog"
        aria-label={title}
      >
        <div className="drawer-h">
          {icon}
          <h3 className="truncate">{title}</h3>
          {badges}
          <span className="spacer flex1" />
          <button className="btn ghost icon sm" onClick={onClose} aria-label="关闭">
            <X className="ic-sm ic" />
          </button>
        </div>
        <div className="drawer-b">{children}</div>
        {footer != null && <div className="drawer-f">{footer}</div>}
      </aside>
    </>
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
  useEscapeClose(open, onClose)
  return (
    <>
      <div className="mask" data-open={open || undefined} onClick={onClose} />
      <div className="dialog" data-open={open || undefined} role="dialog" aria-label={title}>
        <div className="dialog-h">
          {icon}
          <h3>{title}</h3>
        </div>
        <div className="dialog-b">{children}</div>
        {footer != null && <div className="dialog-f">{footer}</div>}
      </div>
    </>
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

/** 原型 .dropdown > button[data-dropdown] + .menu > .item 直译（点外关闭）。 */
export function PipelineDropdown({
  button,
  items,
  title,
}: {
  button: ReactNode
  items: PipelineMenuItem[]
  title?: string
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('click', onDocClick)
    return () => document.removeEventListener('click', onDocClick)
  }, [open])

  return (
    <div className={cn('dropdown', open && 'open')} ref={ref}>
      <button
        className="btn sm ghost icon"
        title={title ?? '更多操作'}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {button}
      </button>
      <div className="menu">
        {items.map((item) => (
          <div key={item.key}>
            {item.sepBefore && <div className="sep" />}
            <button
              className={cn('item', item.danger && 'danger')}
              onClick={() => {
                setOpen(false)
                item.onSelect()
              }}
            >
              {item.icon}
              {item.label}
            </button>
          </div>
        ))}
      </div>
    </div>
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
        {title}
        <span className="cnt">
          {locked ? (lockText ?? '已完成 · 参数锁定') : (cnt ?? '')}
        </span>
        <Lock className="ic-sm ic lock-ic" />
        <ChevronRight className="ic-sm ic chev" />
      </summary>
      <div className="sec-b">{children}</div>
    </details>
  )
}
