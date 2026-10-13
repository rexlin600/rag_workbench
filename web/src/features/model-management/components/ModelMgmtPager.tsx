// R2-D: 已迁移 shadcn 标准件
/**
 * 模型管理域 · 分页器（原型 .pager：每页 20 · 页码窗口 · 共 N 条）。
 * 决策 #10：内部换用 shadcn Pagination 标准件；外观仍对齐 tokens.css .pager 契约。
 */
import {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
} from '@/components/ui/pagination'

export function ModelMgmtPager({
  total,
  page,
  size = 20,
  onPageChange,
}: {
  total: number
  page: number
  size?: number
  onPageChange: (page: number) => void
}) {
  const pageCount = Math.max(1, Math.ceil(total / size))
  const pages: Array<number | 'gap'> = []
  if (pageCount <= 7) {
    for (let i = 1; i <= pageCount; i++) pages.push(i)
  } else {
    const lo = Math.max(2, page - 1)
    const hi = Math.min(pageCount - 1, page + 1)
    pages.push(1)
    if (lo > 2) pages.push('gap')
    for (let i = lo; i <= hi; i++) pages.push(i)
    if (hi < pageCount - 1) pages.push('gap')
    pages.push(pageCount)
  }
  const go = (p: number) => (e: { preventDefault: () => void }) => {
    e.preventDefault()
    if (p !== page) onPageChange(p)
  }
  const linkCls =
    'size-[28px] min-w-[30px] border px-2 font-mono text-[12.5px] disabled:pointer-events-none disabled:opacity-45'
  return (
    <Pagination className="pager mx-0 mt-3.5 mb-0.5 w-auto flex-wrap" aria-label="分页">
      <span
        className="info mr-2.5 text-xs text-muted-foreground"
        title="分页大小固定 20 条"
      >
        每页 20 · 共 {total.toLocaleString('zh-CN')} 条
      </span>
      <PaginationContent>
        {pages.map((p, i) =>
          p === 'gap' ? (
            <PaginationItem key={`gap-${i}`}>
              <PaginationEllipsis className="gap size-7 text-muted-foreground" />
            </PaginationItem>
          ) : (
            <PaginationItem key={p}>
              <PaginationLink
                href="#"
                isActive={p === page}
                title={`第 ${p} 页 / 共 ${pageCount} 页`}
                className={
                  p === page
                    ? 'size-[28px] min-w-[30px] border border-primary bg-primary font-semibold text-primary-fg hover:bg-primary/90'
                    : 'size-[28px] min-w-[30px] border border-border bg-card font-mono text-[12.5px] hover:bg-secondary'
                }
                onClick={go(p)}
              >
                {p}
              </PaginationLink>
            </PaginationItem>
          ),
        )}
      </PaginationContent>
    </Pagination>
  )
}
