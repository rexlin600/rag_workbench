/**
 * 模型管理域 · 浮层原语（tokens.css 的 .mask/.drawer/.dialog 直译）。
 * 与原型一致：抽屉右侧滑出（w-lg 760px），弹窗居中；body:has() 驱动遮罩。
 */
import { X } from 'lucide-react'
import type { ReactNode } from 'react'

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
  if (!open) return null
  return (
    <>
      <div className="mask" />
      <div className={`drawer${wide ? ' w-lg' : ''}`} data-open="" role="dialog" aria-label={label ?? (typeof title === 'string' ? title : '抽屉')}>
        <div className="drawer-h">
          <div>
            {subtitle ? (
              <>
                <h3>{title}</h3>
                <div className="cell-sub">{subtitle}</div>
              </>
            ) : (
              <h3>{title}</h3>
            )}
          </div>
          <span className="spacer" />
          <button type="button" className="btn ghost icon" onClick={onClose} aria-label="关闭">
            <X className="ic" />
          </button>
        </div>
        <div className="drawer-b">{children}</div>
        {footer ? <div className="drawer-f">{footer}</div> : null}
      </div>
    </>
  )
}

export function ModelMgmtDialog({
  open,
  onClose: _onClose,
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
  if (!open) return null
  return (
    <>
      <div className="mask" />
      <div
        className="dialog"
        data-open=""
        role="dialog"
        aria-label={label ?? (typeof title === 'string' ? title : '弹窗')}
        style={width ? { width: `min(${width}px, 92vw)` } : undefined}
      >
        <div className="dialog-h">
          {icon}
          <h3>{title}</h3>
        </div>
        <div className="dialog-b">{children}</div>
        {footer ? <div className="dialog-f">{footer}</div> : null}
      </div>
    </>
  )
}
