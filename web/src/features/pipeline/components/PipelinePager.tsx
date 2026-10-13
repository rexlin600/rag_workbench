// R2-D: 已迁移 shadcn 标准件
/** tokens.css .pager 契约（‹ 1 … p-1 p p+1 … n ›）内建在 shadcn Pagination 标准件上。 */
import { cn } from '@/lib/utils'
import {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
} from '@/components/ui/pagination'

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

  const go = (p: number) => (e: { preventDefault: () => void }) => {
    e.preventDefault()
    onPage(p)
  }
  const linkCls =
    'size-[28px] min-w-[30px] border px-2 font-mono text-[12.5px] disabled:pointer-events-none disabled:opacity-45'

  return (
    <Pagination className="pager mx-0 mt-3.5 mb-0.5 w-auto flex-wrap" aria-label="分页">
      <span className="info mr-2.5 text-xs text-muted-foreground">{info ?? `每页 ${size} · 共 ${total} 个`}</span>
      <PaginationContent>
        <PaginationItem>
          <PaginationLink
            href="#"
            aria-label="上一页"
            size="default"
            className={cn(linkCls, 'border-border bg-card hover:bg-secondary')}
            aria-disabled={current <= 1 || undefined}
            onClick={current <= 1 ? (e) => e.preventDefault() : go(current - 1)}
          >
            ‹
          </PaginationLink>
        </PaginationItem>
        {buttons.map((b, i) =>
          b === '…' ? (
            <PaginationItem key={`gap-${i}`}>
              <PaginationEllipsis className="gap size-7 text-muted-foreground" />
            </PaginationItem>
          ) : (
            <PaginationItem key={b}>
              <PaginationLink
                href="#"
                isActive={b === current}
                className={cn(
                  linkCls,
                  b === current
                    ? 'border-primary bg-primary font-semibold text-primary-fg hover:bg-primary/90'
                    : 'border-border bg-card hover:bg-secondary',
                )}
                onClick={go(b)}
              >
                {b}
              </PaginationLink>
            </PaginationItem>
          ),
        )}
        <PaginationItem>
          <PaginationLink
            href="#"
            aria-label="下一页"
            size="default"
            className={cn(linkCls, 'border-border bg-card hover:bg-secondary')}
            aria-disabled={current >= pages || undefined}
            onClick={current >= pages ? (e) => e.preventDefault() : go(current + 1)}
          >
            ›
          </PaginationLink>
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  )
}
