// R2-D: 已迁移 shadcn 标准件
/**
 * 模型管理域 · 分页器（原型 .pager：每页 N · 页码窗口 · 共 N 条）。
 * 决策 #10：内部换用 shadcn Pagination 标准件；外观仍对齐 tokens.css .pager 契约。
 */
import { PAGE_SIZE_OPTIONS } from '@/lib/pagination'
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

export function ModelMgmtPager({
  total,
  page,
  size = 20,
  onPageChange,
  onSizeChange,
  sizeOptions = PAGE_SIZE_OPTIONS,
}: {
  total: number
  page: number
  size?: number
  onPageChange: (page: number) => void
  /** 传入则展示每页条数选择（缺省为固定 size、不渲染选择器）。 */
  onSizeChange?: (size: number) => void
  sizeOptions?: readonly number[]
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
    <Pagination className="pager justify-end mx-0 mt-3.5 mb-0.5 w-auto flex-wrap" aria-label="分页">
      <span
        className="info mr-2.5 flex items-center gap-1 text-xs text-muted-foreground"
        title={onSizeChange ? undefined : `分页大小固定 ${size} 条`}
      >
        每页
        {onSizeChange ? (
          <Select value={String(size)} onValueChange={(v) => onSizeChange(Number(v))}>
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
        · 共 {total.toLocaleString('zh-CN')} 条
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
