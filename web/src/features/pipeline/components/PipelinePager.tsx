import { cn } from '@/lib/utils'

/** tokens.css .pager 直译：‹ 1 … p-1 p p+1 … n ›，info 为「每页 N · 共 M 个」。 */
export function PipelinePager({
  page,
  size,
  total,
  onPage,
  info,
}: {
  page: number
  size: number
  total: number
  onPage: (page: number) => void
  /** 覆盖左侧说明（缺省「每页 {size} · 共 {total} 个」）。 */
  info?: string
}) {
  const pages = Math.max(1, Math.ceil(total / size) || 1)
  const current = Math.min(Math.max(1, page), pages)

  const buttons: (number | '…')[] = []
  const window = 1
  for (let p = 1; p <= pages; p++) {
    if (p === 1 || p === pages || Math.abs(p - current) <= window) {
      buttons.push(p)
    } else if (buttons[buttons.length - 1] !== '…') {
      buttons.push('…')
    }
  }

  return (
    <nav className="pager" aria-label="分页">
      <span className="info">{info ?? `每页 ${size} · 共 ${total} 个`}</span>
      <button title="上一页" disabled={current <= 1} onClick={() => onPage(current - 1)}>
        ‹
      </button>
      {buttons.map((b, i) =>
        b === '…' ? (
          <span key={`gap-${i}`} className="gap">
            …
          </span>
        ) : (
          <button key={b} className={cn(b === current && 'on')} onClick={() => onPage(b)}>
            {b}
          </button>
        ),
      )}
      <button title="下一页" disabled={current >= pages} onClick={() => onPage(current + 1)}>
        ›
      </button>
    </nav>
  )
}
